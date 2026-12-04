#!/usr/bin/env python3
"""S2 Official PC Benchmark:
Executes 500 prompts from SYNTH-DEV sequentially through browser extension Mode B
against Mock AI Server (8001) and Mock Chat (8080) with Backend (8000) active.
Environment: AMD Ryzen 5 3500, ONNX_INTRA_OP_THREADS=6, ONNX Runtime FP32.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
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
SYNTH_FILE = ART_DIR / "synthetic_person_prompts.jsonl"
OUT_REPORT = ROOT / "reports" / "s2_mode_b_500_pc.json"
STARTUP_LOG = ROOT / "reports" / "s2_backend_startup.log"


def check_port_free(port: int) -> bool:
    import socket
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


def main():
    assert check_port_free(8000), "Port 8000 not free before start"
    assert check_port_free(8001), "Port 8001 not free before start"
    assert check_port_free(8080), "Port 8080 not free before start"

    with open(SYNTH_FILE, "r", encoding="utf-8") as f:
        prompts_data = [json.loads(line) for line in f if line.strip()]

    prompt_lens = [len(item["text"]) for item in prompts_data]
    min_len = int(np.min(prompt_lens))
    med_len = float(np.median(prompt_lens))
    max_len = int(np.max(prompt_lens))
    mean_len = float(np.mean(prompt_lens))

    print(f"[S2] Loaded {len(prompts_data)} prompts from {SYNTH_FILE}")
    print(f"[S2] Prompt Lengths: Min={min_len}, Median={med_len}, Max={max_len}, Mean={mean_len:.1f}")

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

        # Warmup
        for _ in range(5):
            req = urllib.request.Request(
                "http://127.0.0.1:8000/sanitize",
                data=b'{"text": "Budi Santoso warm up"}',
                headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=5.0) as resp:
                resp.read()

        # Read backend startup log to verify runtime and threads
        time.sleep(1)
        startup_content = STARTUP_LOG.read_text(encoding="utf-8")
        active_runtime_line = ""
        for line in startup_content.splitlines():
            if "NER Startup:" in line:
                active_runtime_line = line.strip()
                break
        print(f"[S2] Bukti Startup Backend: {active_runtime_line}")
        assert "runtime=onnx" in active_runtime_line, f"Expected runtime=onnx, got {active_runtime_line}"
        assert "threads=6" in active_runtime_line, f"Expected threads=6, got {active_runtime_line}"

        user_data_dir = tempfile.mkdtemp(prefix="aips_s2_pc_")
        latencies_ms = []
        failed_count = 0
        results_list = []

        t_start_total = time.time()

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

            # Ensure Mode B is active
            page.evaluate(
                "() => { "
                "  window.__AIPS_ENABLED__ = true; "
                "  window.__AIPS_RESTORE__ = true; "
                "  window.postMessage({ source: 'AIPS_ISOLATED', type: 'SET_ENABLED_MODE', enabled: true }, '*'); "
                "  window.postMessage({ source: 'AIPS_ISOLATED', type: 'SET_RESTORE_MODE', restore: true }, '*'); "
                "}"
            )
            page.wait_for_timeout(200)

            print(f"[S2] Menjalankan {len(prompts_data)} prompt secara berurutan...")
            for idx, item in enumerate(prompts_data):
                prompt_text = item["text"]
                t0 = time.time()
                try:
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
                    dt_ms = (time.time() - t0) * 1000.0
                    latencies_ms.append(dt_ms)
                    if res.get("status") != 200:
                        failed_count += 1
                    results_list.append({
                        "id": item.get("id", idx),
                        "len": len(prompt_text),
                        "latency_ms": round(dt_ms, 2),
                        "status": res.get("status"),
                    })
                except Exception as e:
                    dt_ms = (time.time() - t0) * 1000.0
                    latencies_ms.append(dt_ms)
                    failed_count += 1
                    results_list.append({
                        "id": item.get("id", idx),
                        "len": len(prompt_text),
                        "latency_ms": round(dt_ms, 2),
                        "error": str(e),
                    })

                if (idx + 1) % 100 == 0:
                    med_so_far = float(np.median(latencies_ms[-100:]))
                    print(f"  [{idx + 1}/{len(prompts_data)}] 100 prompt terakhir Median: {med_so_far:.2f} ms")

            context.close()
            shutil.rmtree(user_data_dir, ignore_errors=True)

        t_total_s = time.time() - t_start_total

        arr = np.array(latencies_ms)
        report = {
            "scenario": "S2 Official PC: 500 prompts SYNTH-DEV in Mode B (IndoBERT ONNX 6 threads)",
            "dataset": "SYNTH-DEV (eval/ner_diagnosis/artifacts/synthetic_person_prompts.jsonl)",
            "total_prompts": len(prompts_data),
            "failed_prompts_count": failed_count,
            "total_time_seconds": round(t_total_s, 2),
            "median_ms": round(float(np.median(arr)), 2),
            "p95_ms": round(float(np.percentile(arr, 95)), 2),
            "p99_ms": round(float(np.percentile(arr, 99)), 2),
            "mean_ms": round(float(np.mean(arr)), 2),
            "min_ms": round(float(np.min(arr)), 2),
            "max_ms": round(float(np.max(arr)), 2),
            "prompt_length_distribution": {
                "min": min_len,
                "median": med_len,
                "max": max_len,
                "mean": round(mean_len, 2),
            },
            "runtime_proof": active_runtime_line,
            "machine_spec": "AMD Ryzen 5 3500 6-Core Processor (3.60-4.10 GHz, 6 cores, 6 threads), 16GB DDR4, Ubuntu 24.04 LTS, AC Desktop Power",
            "per_prompt_results": results_list,
        }

        with open(OUT_REPORT, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)

        print("\n" + "=" * 80)
        print("HASIL PENGUKURAN RESMI S2 PADA PC")
        print(f"Total Waktu       : {t_total_s:.2f} detik")
        print(f"Total Prompt      : {len(prompts_data)}")
        print(f"Jumlah Gagal      : {failed_count} (harus 0)")
        print(f"Panjang Prompt    : Min={min_len}, Median={med_len}, Max={max_len}, Mean={mean_len:.1f}")
        print(f"Median Latensi    : {np.median(arr):.2f} ms")
        print(f"p95 Latensi       : {np.percentile(arr, 95):.2f} ms")
        print(f"p99 Latensi       : {np.percentile(arr, 99):.2f} ms")
        print(f"Min / Max         : {np.min(arr):.2f} ms / {np.max(arr):.2f} ms")
        print(f"Bukti Runtime     : {active_runtime_line}")
        print(f"Laporan disimpan  : {OUT_REPORT}")
        print("=" * 80)

    finally:
        for p in (p_backend, p_ai, p_chat):
            p.terminate()
            try:
                p.wait(3)
            except Exception:
                p.kill()
        print("[S2] Semua server dimatikan.")


if __name__ == "__main__":
    main()
