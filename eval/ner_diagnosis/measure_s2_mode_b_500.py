"""S2 Measurement: 500 prompts SYNTH-DEV in Mode B with IndoBERT active via extension.
Reports total duration, median, p95, mean, min, max, and failed prompts count.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import numpy as np
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT)]

import scripts.build_test_manifest as builder

ART_DIR = ROOT / "eval/ner_diagnosis/artifacts"
synth_file = ART_DIR / "synthetic_person_prompts.jsonl"

with open(synth_file, "r", encoding="utf-8") as f:
    prompts_data = [json.loads(line) for line in f if line.strip()]

print(f"Loaded {len(prompts_data)} prompts from {synth_file}")

test_ext_path = str(builder.build_test_manifest().resolve())
print(f"Extension bundle: {test_ext_path}")

env_backend = dict(os.environ)
env_backend["ONNX_INTRA_OP_THREADS"] = "8"
env_backend["HF_HUB_OFFLINE"] = "1"
env_backend["TRANSFORMERS_OFFLINE"] = "1"
env_backend["NER_ENGINE"] = "indobert"

p_backend = subprocess.Popen(
    [sys.executable, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", "8000"],
    env=env_backend, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd=str(ROOT)
)
p_ai = subprocess.Popen(
    [sys.executable, "-m", "uvicorn", "tests.mock_servers:ai_app", "--host", "127.0.0.1", "--port", "8001"],
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd=str(ROOT)
)
p_chat = subprocess.Popen(
    [sys.executable, "-m", "uvicorn", "tests.mock_servers:chat_app", "--host", "127.0.0.1", "--port", "8080"],
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd=str(ROOT)
)

def wait_port(url, max_s=40.0):
    t0 = time.time()
    while time.time() - t0 < max_s:
        try:
            with urllib.request.urlopen(url, timeout=1.0) as r:
                return True
        except Exception:
            time.sleep(0.3)
    return False

try:
    assert wait_port("http://127.0.0.1:8000/docs"), "Backend failed to start"
    assert wait_port("http://127.0.0.1:8001/api/health"), "Mock AI failed to start"
    assert wait_port("http://127.0.0.1:8080/"), "Mock Chat failed to start"

    for _ in range(5):
        req = urllib.request.Request("http://127.0.0.1:8000/sanitize", data=b'{"text": "Budi Santoso warm up"}', headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=5.0) as resp:
            resp.read()

    print("Servers healthy and backend warmed up.")

    user_data_dir = tempfile.mkdtemp(prefix="aips_s2_")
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
        page.evaluate("() => { window.__AIPS_ENABLED__ = true; window.__AIPS_RESTORE__ = true; }")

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
                results_list.append({"id": item.get("id", idx), "latency_ms": round(dt_ms, 2), "status": res.get("status")})
            except Exception as e:
                dt_ms = (time.time() - t0) * 1000.0
                latencies_ms.append(dt_ms)
                failed_count += 1
                results_list.append({"id": item.get("id", idx), "latency_ms": round(dt_ms, 2), "error": str(e)})

            if (idx + 1) % 50 == 0:
                print(f"Processed {idx + 1}/500 prompts. Latest 50 med: {np.median(latencies_ms[-50:]):.1f} ms")

        context.close()

    t_total_s = time.time() - t_start_total

    arr = np.array(latencies_ms)
    report = {
        "scenario": "S2 (500 prompts SYNTH-DEV in Mode B with IndoBERT active via extension)",
        "dataset": "SYNTH-DEV (eval/ner_diagnosis/artifacts/synthetic_person_prompts.jsonl)",
        "total_prompts": len(prompts_data),
        "failed_prompts_count": failed_count,
        "total_time_seconds": round(t_total_s, 2),
        "median_ms": round(float(np.median(arr)), 2),
        "p95_ms": round(float(np.percentile(arr, 95)), 2),
        "mean_ms": round(float(np.mean(arr)), 2),
        "min_ms": round(float(np.min(arr)), 2),
        "max_ms": round(float(np.max(arr)), 2),
        "machine_spec": "ThinkPad P14s, Intel Core Ultra 7, 8 intra-op ONNX threads, Windows 11",
        "power_condition": "AC Power: Online (Tercolok Listrik), Windows High Performance Mode",
        "per_prompt_results": results_list,
    }

    out_path = ROOT / "reports/s2_mode_b_500_benchmark.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    print("\n" + "=" * 80)
    print(f"S2 BENCHMARK COMPLETED IN {t_total_s:.2f}s")
    print(f"Total Prompts : {len(prompts_data)}")
    print(f"Failed Prompts: {failed_count}")
    print(f"Median        : {np.median(arr):.2f} ms")
    print(f"p95           : {np.percentile(arr, 95):.2f} ms")
    print(f"Mean          : {np.mean(arr):.2f} ms")
    print(f"Min / Max     : {np.min(arr):.2f} ms / {np.max(arr):.2f} ms")
    print("=" * 80)

finally:
    p_backend.terminate()
    p_ai.terminate()
    p_chat.terminate()
