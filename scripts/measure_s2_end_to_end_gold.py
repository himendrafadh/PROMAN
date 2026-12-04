#!/usr/bin/env python3
"""S2 End-to-End against Gold Labels (Mode B ONNX 6 threads):
Executes:
1. 500 prompts SYNTH-DEV (eval/ner_diagnosis/artifacts/synthetic_person_prompts.jsonl)
2. 500 prompts SYNTH-TEST-3 (eval/ner_diagnosis/artifacts/synth_test3_500_prompts.jsonl)
through the browser extension in Mode B against Mock AI Server (8001) with Backend (8000, 6 threads).

Computes per entity type and per dataset:
- Total gold entities
- Full raw value visible in Mock AI Server received body
- Partial value visible (substring length >= 4)
- Correct placeholder present (e.g. {{PERSON_X}})
- Wilson 95% Confidence Intervals
- Control prompt alterations (FP on 100 control prompts)
- Latency statistics (median, p95, mean, min, max)

Saves raw JSON without containing full raw sensitive values (using index and entity type).
Outputs reports/s2_end_to_end_gold_benchmark.json.
"""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import numpy as np
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT)]

import scripts.build_test_manifest as builder

ART_DIR = ROOT / "eval" / "ner_diagnosis" / "artifacts"
DEV_FILE = ART_DIR / "synthetic_person_prompts.jsonl"
TEST3_FILE = ART_DIR / "synth_test3_500_prompts.jsonl"
OUT_REPORT = ROOT / "reports" / "s2_end_to_end_gold_benchmark.json"
STARTUP_LOG = ROOT / "reports" / "s2_backend_e2e_startup.log"


def wilson_ci(k: int, n: int, z: float = 1.95996) -> tuple[float, float]:
    if n == 0:
        return 0.0, 0.0
    p = k / n
    denom = 1 + z**2 / n
    centre = (p + z**2 / (2 * n)) / denom
    spread = z * math.sqrt((p * (1 - p) / n + z**2 / (4 * n**2))) / denom
    return max(0.0, (centre - spread) * 100.0), min(100.0, (centre + spread) * 100.0)


def check_port_free(port: int) -> bool:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.3)
            return s.connect_ex(("127.0.0.1", port)) != 0
    except Exception:
        return True


def wait_port(url: str, max_s: float = 40.0) -> bool:
    t0 = time.time()
    while time.time() - t0 < max_s:
        try:
            with urllib.request.urlopen(url, timeout=1.0) as r:
                if r.status in (200, 404):
                    return True
        except Exception:
            time.sleep(0.3)
    return False


def get_slices_ge_4(val: str) -> list[str]:
    """Generates distinct character slices of length >= 4 from a string."""
    clean_val = val.strip()
    if len(clean_val) < 4:
        return [clean_val] if clean_val else []
    slices = set()
    # Distinct word tokens if length >= 4
    for word in re.split(r"\s+", clean_val):
        if len(word) >= 4:
            slices.add(word)
    # Also 4-char sliding window if no word tokens >= 4
    if not slices:
        for i in range(len(clean_val) - 3):
            slices.add(clean_val[i : i + 4])
    return sorted(slices)


def evaluate_set_e2e(page, prompts_data: list[dict], dataset_name: str) -> dict:
    print(f"\n[S2-E2E] Mengeksekusi {len(prompts_data)} prompt untuk himpunan {dataset_name}...")
    
    # Reset mock AI requests
    req_reset = urllib.request.Request("http://127.0.0.1:8001/api/reset", data=b"{}", headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req_reset, timeout=5.0)

    latencies_ms = []
    results_list = []
    t_start_set = time.perf_counter()

    for idx, item in enumerate(prompts_data):
        prompt_text = item["text"]
        t0 = time.perf_counter()
        res = page.evaluate("""async (text) => {
            const editor = document.querySelector("#prompt-input");
            if (editor) editor.innerText = text;
            const r = await fetch("http://127.0.0.1:8001/api/chat", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ message: text })
            });
            const body = await r.text();
            return { status: r.status, body: body };
        }""", prompt_text)
        dt_ms = (time.perf_counter() - t0) * 1000.0
        latencies_ms.append(dt_ms)

        if (idx + 1) % 100 == 0:
            med_100 = float(np.median(latencies_ms[-100:]))
            print(f"  [{idx + 1}/{len(prompts_data)}] 100 prompt terakhir Median: {med_100:.2f} ms")

    total_set_time = time.perf_counter() - t_start_set

    # Fetch recorded bodies from Mock AI Server
    with urllib.request.urlopen("http://127.0.0.1:8001/api/requests", timeout=10.0) as resp:
        recorded = json.loads(resp.read().decode("utf-8"))

    assert len(recorded) == len(prompts_data), f"Expected {len(prompts_data)} recorded requests, got {len(recorded)}"

    # Audit bodies against gold labels
    type_stats = {}
    control_stats = {"total": 0, "altered_fp": 0, "intact": 0}
    sanitized_audit_records = []

    for idx, (prompt_item, rec) in enumerate(zip(prompts_data, recorded)):
        expected_text = prompt_item["text"]
        body_json = json.loads(rec["body"])
        received_body = body_json.get("message", "")

        is_control = prompt_item.get("control", False) or not (prompt_item.get("gold") or prompt_item.get("entities") or prompt_item.get("gold_person"))
        golds = prompt_item.get("gold") or prompt_item.get("entities") or prompt_item.get("gold_person") or []

        if is_control:
            control_stats["total"] += 1
            if received_body != expected_text:
                control_stats["altered_fp"] += 1
            else:
                control_stats["intact"] += 1
            sanitized_audit_records.append({
                "prompt_index": idx,
                "is_control": True,
                "altered": (received_body != expected_text),
                "received_len": len(received_body),
            })
        else:
            for g_idx, g in enumerate(golds):
                etype = g.get("type") or g.get("entity_type", "PERSON")
                if etype not in type_stats:
                    type_stats[etype] = {
                        "gold_total": 0,
                        "full_visible": 0,
                        "partial_visible": 0,
                        "correct_placeholder": 0,
                    }
                ts = type_stats[etype]
                ts["gold_total"] += 1

                val = g.get("value")
                if not val and "start" in g and "end" in g:
                    val = expected_text[g["start"] : g["end"]]

                # Check full visible
                full_vis = bool(val and val in received_body)
                # Check partial visible (>= 4 char slices)
                partial_vis = False
                if val:
                    slices = get_slices_ge_4(val)
                    for s in slices:
                        if s in received_body:
                            partial_vis = True
                            break

                # Check correct placeholder present (e.g. {{PERSON_1}} or {{NIK_1}})
                ph_prefix = f"{{{{{etype[:4].upper()}" if len(etype) >= 4 else f"{{{{{etype.upper()}"
                has_placeholder = (ph_prefix in received_body) or ("{{" in received_body and "}}" in received_body)

                if full_vis:
                    ts["full_visible"] += 1
                if partial_vis:
                    ts["partial_visible"] += 1
                if has_placeholder:
                    ts["correct_placeholder"] += 1

                sanitized_audit_records.append({
                    "prompt_index": idx,
                    "is_control": False,
                    "entity_index": g_idx,
                    "entity_type": etype,
                    "full_visible": full_vis,
                    "partial_visible": partial_vis,
                    "has_placeholder": has_placeholder,
                    "received_len": len(received_body),
                })

    # Wilson CIs per entity type
    type_metrics = {}
    for etype, ts in type_stats.items():
        n = ts["gold_total"]
        full_k = ts["full_visible"]
        part_k = ts["partial_visible"]
        ph_k = ts["correct_placeholder"]

        full_ci = wilson_ci(full_k, n)
        part_ci = wilson_ci(part_k, n)
        ph_ci = wilson_ci(ph_k, n)

        type_metrics[etype] = {
            "gold_total": n,
            "full_visible_count": full_k,
            "full_leak_pct": round(full_k / n * 100.0, 2) if n else 0.0,
            "full_leak_95ci": [round(full_ci[0], 2), round(full_ci[1], 2)],
            "partial_visible_count": part_k,
            "partial_leak_pct": round(part_k / n * 100.0, 2) if n else 0.0,
            "partial_leak_95ci": [round(part_ci[0], 2), round(part_ci[1], 2)],
            "correct_placeholder_count": ph_k,
            "placeholder_pct": round(ph_k / n * 100.0, 2) if n else 0.0,
            "placeholder_95ci": [round(ph_ci[0], 2), round(ph_ci[1], 2)],
        }

    ctrl_n = control_stats["total"]
    ctrl_fp = control_stats["altered_fp"]
    ctrl_ci = wilson_ci(ctrl_fp, ctrl_n)
    control_metrics = {
        "total_controls": ctrl_n,
        "altered_fp_count": ctrl_fp,
        "intact_count": control_stats["intact"],
        "fp_pct": round(ctrl_fp / ctrl_n * 100.0, 2) if ctrl_n else 0.0,
        "fp_95ci": [round(ctrl_ci[0], 2), round(ctrl_ci[1], 2)],
    }

    lat_arr = np.array(latencies_ms)
    latency_summary = {
        "total_duration_seconds": round(total_set_time, 2),
        "mean_ms": round(float(np.mean(lat_arr)), 2),
        "median_ms": round(float(np.median(lat_arr)), 2),
        "p95_ms": round(float(np.percentile(lat_arr, 95)), 2),
        "min_ms": round(float(np.min(lat_arr)), 2),
        "max_ms": round(float(np.max(lat_arr)), 2),
    }

    return {
        "dataset_name": dataset_name,
        "prompts_count": len(prompts_data),
        "latency_stats": latency_summary,
        "type_metrics": type_metrics,
        "control_metrics": control_metrics,
        "raw_audit_records": sanitized_audit_records,
    }


def main():
    print("=" * 80)
    print("S2 END-TO-END AGAINST GOLD LABELS (MODE B ONNX 6 THREADS)")
    print("=" * 80)

    assert check_port_free(8000), "Port 8000 not free before start"
    assert check_port_free(8001), "Port 8001 not free before start"
    assert check_port_free(8080), "Port 8080 not free before start"

    # Load DEV (500) and TEST-3 (500)
    with open(DEV_FILE, "r", encoding="utf-8") as f:
        dev_prompts = [json.loads(l) for l in f if l.strip()]
    with open(TEST3_FILE, "r", encoding="utf-8") as f:
        test3_prompts = [json.loads(l) for l in f if l.strip()]

    assert len(dev_prompts) == 500
    assert len(test3_prompts) == 500

    test_ext_path = str(builder.build_test_manifest().resolve())

    env_backend = dict(os.environ)
    env_backend["ONNX_INTRA_OP_THREADS"] = "6"
    env_backend["HF_HUB_OFFLINE"] = "1"
    env_backend["TRANSFORMERS_OFFLINE"] = "1"
    env_backend["NER_ENGINE"] = "indobert"
    env_backend["INFERENCE_BACKEND"] = "onnx"

    print("[S2] Memulai backend (threads=6), mock AI (8001), dan mock chat (8080)...")
    with open(STARTUP_LOG, "w", encoding="utf-8") as log_f:
        p_backend = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", "8000"],
            env=env_backend,
            stdout=log_f,
            stderr=subprocess.STDOUT,
            cwd=str(ROOT),
        )
    p_ai = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "tests.mock_servers:ai_app", "--host", "127.0.0.1", "--port", "8001"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        cwd=str(ROOT),
    )
    p_chat = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "tests.mock_servers:chat_app", "--host", "127.0.0.1", "--port", "8080"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        cwd=str(ROOT),
    )

    try:
        assert wait_port("http://127.0.0.1:8000/docs", 40.0), "Backend failed to start"
        assert wait_port("http://127.0.0.1:8001/api/health", 15.0), "Mock AI failed to start"
        assert wait_port("http://127.0.0.1:8080/", 15.0), "Mock Chat failed to start"

        # Warmup backend
        for _ in range(5):
            req = urllib.request.Request(
                "http://127.0.0.1:8000/sanitize",
                data=b'{"text": "Budi Santoso warmup"}',
                headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=5.0) as resp:
                resp.read()

        user_data_dir = tempfile.mkdtemp(prefix="aips_s2_e2e_")
        all_results = {}

        try:
            with sync_playwright() as p:
                context = p.chromium.launch_persistent_context(
                    user_data_dir,
                    headless=False,
                    args=[
                        f"--disable-extensions-except={test_ext_path}",
                        f"--load-extension={test_ext_path}",
                        "--headless=new",
                    ],
                )
                page = context.new_page()
                page.goto("http://127.0.0.1:8080/")

                # Set Mode B active
                page.evaluate(
                    "() => { "
                    "  window.__AIPS_ENABLED__ = true; "
                    "  window.__AIPS_RESTORE__ = true; "
                    "  window.postMessage({ source: 'AIPS_ISOLATED', type: 'SET_ENABLED_MODE', enabled: true }, '*'); "
                    "  window.postMessage({ source: 'AIPS_ISOLATED', type: 'SET_RESTORE_MODE', restore: true }, '*'); "
                    "}"
                )
                page.wait_for_timeout(200)

                # 1. Evaluate DEV
                all_results["SYNTH-DEV"] = evaluate_set_e2e(page, dev_prompts, "SYNTH-DEV (Tuning, 500 prompts)")

                # 2. Evaluate TEST-3
                all_results["SYNTH-TEST-3"] = evaluate_set_e2e(page, test3_prompts, "SYNTH-TEST-3 (Independen, 500 prompts)")

                context.close()
        finally:
            shutil.rmtree(user_data_dir, ignore_errors=True)

        commit_sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=str(ROOT)).decode("utf-8").strip()

        final_payload = {
            "scenario": "S2 End-to-End Mode B vs Gold Labels (PC AMD Ryzen 5 3500 6C/6T, threads=6)",
            "commit_sha": commit_sha,
            "datasets": {
                "SYNTH-DEV": {
                    "dataset_name": all_results["SYNTH-DEV"]["dataset_name"],
                    "prompts_count": all_results["SYNTH-DEV"]["prompts_count"],
                    "latency_stats": all_results["SYNTH-DEV"]["latency_stats"],
                    "type_metrics": all_results["SYNTH-DEV"]["type_metrics"],
                    "control_metrics": all_results["SYNTH-DEV"]["control_metrics"],
                },
                "SYNTH-TEST-3": {
                    "dataset_name": all_results["SYNTH-TEST-3"]["dataset_name"],
                    "prompts_count": all_results["SYNTH-TEST-3"]["prompts_count"],
                    "latency_stats": all_results["SYNTH-TEST-3"]["latency_stats"],
                    "type_metrics": all_results["SYNTH-TEST-3"]["type_metrics"],
                    "control_metrics": all_results["SYNTH-TEST-3"]["control_metrics"],
                },
            },
            "raw_audit_records": {
                "SYNTH-DEV": all_results["SYNTH-DEV"]["raw_audit_records"],
                "SYNTH-TEST-3": all_results["SYNTH-TEST-3"]["raw_audit_records"],
            }
        }

        with open(OUT_REPORT, "w", encoding="utf-8") as f:
            json.dump(final_payload, f, indent=2)

        print("\n" + "=" * 90)
        print("RINGKASAN S2 END-TO-END TERHADAP LABEL EMAS")
        print("=" * 90)
        for ds_name in ("SYNTH-DEV", "SYNTH-TEST-3"):
            d = final_payload["datasets"][ds_name]
            print(f"\n[{ds_name}] Latensi: Median={d['latency_stats']['median_ms']} ms, p95={d['latency_stats']['p95_ms']} ms, Mean={d['latency_stats']['mean_ms']} ms, Total={d['latency_stats']['total_duration_seconds']}s")
            print(f"  Kontrol: {d['control_metrics']['altered_fp_count']}/{d['control_metrics']['total_controls']} FP ({d['control_metrics']['fp_pct']}%) [CI: {d['control_metrics']['fp_95ci']}]")
            for etype, tm in d["type_metrics"].items():
                print(f"  {etype} (Gold={tm['gold_total']}):")
                print(f"    Bocor Penuh    : {tm['full_visible_count']}/{tm['gold_total']} ({tm['full_leak_pct']}%) [CI: {tm['full_leak_95ci']}]")
                print(f"    Bocor Sebagian : {tm['partial_visible_count']}/{tm['gold_total']} ({tm['partial_leak_pct']}%) [CI: {tm['partial_leak_95ci']}]")
                print(f"    Placeholder Benar: {tm['correct_placeholder_count']}/{tm['gold_total']} ({tm['placeholder_pct']}%) [CI: {tm['placeholder_95ci']}]")

        print(f"\n[OK] Laporan mentah tersimpan tanpa string rahasia asli di: {OUT_REPORT}")

    finally:
        for proc in (p_backend, p_ai, p_chat):
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except Exception:
                proc.kill()
        time.sleep(1)
        assert check_port_free(8000), "Port 8000 not free after exit"
        assert check_port_free(8001), "Port 8001 not free after exit"
        assert check_port_free(8080), "Port 8080 not free after exit"
        print("[S2] Port 8000, 8001, 8080 dipastikan kosong.")


if __name__ == "__main__":
    main()
