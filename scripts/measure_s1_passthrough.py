#!/usr/bin/env python3
"""S1 (Mode A Passthrough, 500 prompt) Benchmark:
Executes 500 prompts from SYNTH-DEV sequentially/batched through browser extension
with aips_enabled=false (Mode A Passthrough).
Verifies:
1. Content received by Mock AI Server (8001) is 100% IDENTICAL to original prompt (500/500).
2. Zero calls to backend /sanitize (port 8000).
3. Ports 8000, 8001, 8080 are free before and after.
Outputs results to reports/s1_mode_a_500_benchmark.json.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT)]

import scripts.build_test_manifest as builder

SYNTH_FILE = ROOT / "eval/ner_diagnosis/artifacts/synthetic_person_prompts.jsonl"
OUT_REPORT = ROOT / "reports/s1_mode_a_500_benchmark.json"
BACKEND_LOG = ROOT / "reports/s1_backend.log"


def check_port_free(port: int) -> bool:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.3)
            return s.connect_ex(("127.0.0.1", port)) != 0
    except Exception:
        return True


def wait_port(url: str, max_s: float = 30.0) -> bool:
    t0 = time.time()
    while time.time() - t0 < max_s:
        try:
            with urllib.request.urlopen(url, timeout=1.0) as r:
                if r.status in (200, 404):
                    return True
        except Exception:
            time.sleep(0.3)
    return False


def main():
    print("=" * 80)
    print("S1: MODE A (PASSTHROUGH) 500 PROMPT BENCHMARK")
    print("=" * 80)

    # 1. Port checks before start
    assert check_port_free(8000), "Port 8000 not free before start"
    assert check_port_free(8001), "Port 8001 not free before start"
    assert check_port_free(8080), "Port 8080 not free before start"

    # 2. Load 500 prompts
    with open(SYNTH_FILE, "r", encoding="utf-8") as f:
        prompts_data = [json.loads(line) for line in f if line.strip()]
    assert len(prompts_data) == 500, f"Expected 500 prompts, got {len(prompts_data)}"
    print(f"[S1] Loaded {len(prompts_data)} prompts from {SYNTH_FILE.name}")

    # 3. Build test manifest
    test_ext_path = str(builder.build_test_manifest().resolve())

    # 4. Start servers
    env_backend = dict(os.environ)
    env_backend["ONNX_INTRA_OP_THREADS"] = "6"
    env_backend["HF_HUB_OFFLINE"] = "1"
    env_backend["TRANSFORMERS_OFFLINE"] = "1"
    env_backend["NER_ENGINE"] = "indobert"
    env_backend["INFERENCE_BACKEND"] = "onnx"

    print("[S1] Memulai backend (8000), mock AI (8001), dan mock chat (8080)...")
    log_f = open(BACKEND_LOG, "w", encoding="utf-8")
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
        assert wait_port("http://127.0.0.1:8000/docs", 30.0), "Backend failed to start"
        assert wait_port("http://127.0.0.1:8001/api/health", 15.0), "Mock AI failed to start"
        assert wait_port("http://127.0.0.1:8080/", 15.0), "Mock Chat failed to start"

        # Reset mock AI recorded requests
        req_reset = urllib.request.Request("http://127.0.0.1:8001/api/reset", data=b"{}", headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req_reset, timeout=5.0)

        # Launch browser with extension
        user_data_dir = tempfile.mkdtemp(prefix="aips_s1_")
        t_start = time.perf_counter()
        try:
            with sync_playwright() as p:
                ctx = p.chromium.launch_persistent_context(
                    user_data_dir,
                    headless=False,
                    args=[
                        f"--disable-extensions-except={test_ext_path}",
                        f"--load-extension={test_ext_path}",
                        "--headless=new",
                    ],
                )
                page = ctx.new_page()
                page.goto("http://127.0.0.1:8080/")
                page.wait_for_selector("#prompt-input", timeout=5000)

                # Set Mode A: aips_enabled = false
                page.evaluate("() => { window.__AIPS_ENABLED__ = false; window.postMessage({ source: 'AIPS_ISOLATED', type: 'SET_ENABLED_MODE', enabled: false }, '*'); }")
                page.wait_for_timeout(200)

                # Batch execution in browser
                eval_script = """async (items) => {
                    const editor = document.querySelector("#prompt-input");
                    const results = [];
                    for (const item of items) {
                        try {
                            if (editor) editor.innerText = item.text;
                            const res = await fetch("http://127.0.0.1:8001/api/chat", {
                                method: "POST",
                                headers: { "Content-Type": "application/json" },
                                body: JSON.stringify({ message: item.text })
                            });
                            results.push({ id: item.id, status: res.status });
                        } catch (err) {
                            results.push({ id: item.id, status: 0, error: err.message });
                        }
                    }
                    return results;
                }"""

                batch_size = 50
                for i in range(0, len(prompts_data), batch_size):
                    batch = prompts_data[i : i + batch_size]
                    items_payload = [{"id": b["id"], "text": b["text"]} for b in batch]
                    res = page.evaluate(eval_script, items_payload)
                    assert len(res) == len(batch)
                    print(f"  Diproses: {i + len(batch)}/{len(prompts_data)} prompt...")

                ctx.close()
        finally:
            shutil.rmtree(user_data_dir, ignore_errors=True)

        total_elapsed = time.perf_counter() - t_start

        # Retrieve recorded requests from Mock AI Server
        with urllib.request.urlopen("http://127.0.0.1:8001/api/requests", timeout=10.0) as resp:
            recorded = json.loads(resp.read().decode("utf-8"))

        assert len(recorded) == 500, f"Expected 500 recorded requests at 8001, got {len(recorded)}"

        # Check backend requests count via /audit/stats (with extension origin header)
        req_audit = urllib.request.Request(
            "http://127.0.0.1:8000/audit/stats",
            headers={"Origin": "chrome-extension://mock-playwright-extension-id"}
        )
        with urllib.request.urlopen(req_audit, timeout=5.0) as resp:
            audit_stats = json.loads(resp.read().decode("utf-8"))

        backend_sanitize_calls = audit_stats.get("total_requests", 0)

        # Detailed body comparison: must be 500/500 identical
        identical_count = 0
        mismatches = []
        for idx, (prompt_item, rec) in enumerate(zip(prompts_data, recorded)):
            expected_text = prompt_item["text"]
            body_data = json.loads(rec["body"])
            actual_text = body_data.get("message", "")
            if actual_text == expected_text:
                identical_count += 1
            else:
                mismatches.append({
                    "id": prompt_item.get("id", idx),
                    "expected": expected_text[:50],
                    "actual": actual_text[:50],
                })

        print("\n" + "=" * 80)
        print("HASIL S1 MODE A (PASSTHROUGH):")
        print(f"  Total prompt: {len(prompts_data)}")
        print(f"  Identik 100%: {identical_count}/500 ({identical_count/500*100:.2f}%)")
        print(f"  Panggilan ke /sanitize (backend 8000): {backend_sanitize_calls}")
        print(f"  Total durasi peramban: {total_elapsed:.2f} detik ({total_elapsed/500*1000:.2f} ms/prompt)")
        print("=" * 80)

        assert identical_count == 500, f"Mismatches found in passthrough: {len(mismatches)}"
        assert backend_sanitize_calls == 0, f"Backend /sanitize was called {backend_sanitize_calls} times! Expected 0."

        commit_sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=str(ROOT)).decode("utf-8").strip()

        report_data = {
            "scenario": "S1 Mode A Passthrough Baseline",
            "dataset": "SYNTH-DEV (eval/ner_diagnosis/artifacts/synthetic_person_prompts.jsonl)",
            "total_prompts": len(prompts_data),
            "identical_prompts_received": identical_count,
            "identical_rate_pct": 100.0,
            "backend_sanitize_calls": backend_sanitize_calls,
            "mismatches_count": len(mismatches),
            "total_duration_seconds": round(total_elapsed, 2),
            "mean_latency_ms": round(total_elapsed / 500 * 1000, 2),
            "status": "Tercapai (Identik 500/500, 0 Panggilan ke /sanitize)",
            "commit_sha": commit_sha,
        }

        with open(OUT_REPORT, "w", encoding="utf-8") as f:
            json.dump(report_data, f, indent=2)
        print(f"\n[OK] Hasil benchmark S1 disimpan ke: {OUT_REPORT}")

    finally:
        for proc in (p_backend, p_ai, p_chat):
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except Exception:
                proc.kill()
        log_f.close()
        time.sleep(1)

        # 5. Port checks after completion
        assert check_port_free(8000), "Port 8000 not freed after exit"
        assert check_port_free(8001), "Port 8001 not freed after exit"
        assert check_port_free(8080), "Port 8080 not freed after exit"
        print("[S1] Port 8000, 8001, 8080 dipastikan kosong.")


if __name__ == "__main__":
    main()
