"""Benchmark script for Butir 4 (S2 Latency Audit).
Measures 100 sequential requests to /sanitize with IndoBERT ONNX NER active:
- 10 warm-up requests
- 100 sequential requests for prompt length 100 characters
- 100 sequential requests for prompt length 500 characters
- 100 sequential requests for prompt length 1000 characters
Reports median and p95 latencies and outputs reports/s2_benchmark_report.json.
"""
from __future__ import annotations

import json
import os
import sys
import time
import subprocess
import urllib.request
import numpy as np
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT)]


def make_prompt(target_len: int, seed_prefix: str) -> str:
    """Constructs realistic Indonesian prompt with PII of exact target length."""
    base = (
        f"{seed_prefix} Selamat pagi, tolong verifikasi data nasabah Bapak Ahmad Fauzi "
        f"dengan NIK 3171012345678901 dan nomor HP 081234567890 serta email ahmad.fauzi@example.com "
        f"yang bertempat tinggal di Jalan Sudirman No. 45 Jakarta Pusat. Mohon informasikan status verifikasi "
        f"dan dokumen pendukung yang masih kurang agar segera dilengkapi oleh pihak operasional cabang. "
    )
    if len(base) >= target_len:
        return base[:target_len]
    padding_unit = " Harap segera konfirmasi kelengkapan berkas nasabah tersebut ke sistem pusat."
    while len(base) < target_len:
        base += padding_unit
    return base[:target_len]


def wait_for_server(url: str, timeout_sec: float = 30.0) -> bool:
    start = time.time()
    while time.time() - start < timeout_sec:
        try:
            with urllib.request.urlopen(url, timeout=1.0) as resp:
                if resp.status in (200, 404):
                    return True
        except Exception:
            time.sleep(0.5)
    return False


def measure_latencies(url: str, texts: list[str], warmup_count: int = 10) -> list[float]:
    """Sends requests sequentially via urllib HTTP to endpoint and measures wall-clock latencies in ms."""
    headers = {"Content-Type": "application/json"}

    # Warm-up phase
    print(f"  Warm-up ({warmup_count} requests)...")
    for i in range(warmup_count):
        payload = json.dumps({"text": texts[0]}).encode("utf-8")
        req = urllib.request.Request(url, data=payload, headers=headers)
        with urllib.request.urlopen(req, timeout=30.0) as resp:
            resp.read()

    # Measurement phase
    print(f"  Measuring {len(texts)} sequential requests...")
    latencies = []
    for idx, text in enumerate(texts):
        payload = json.dumps({"text": text}).encode("utf-8")
        req = urllib.request.Request(url, data=payload, headers=headers)
        t0 = time.perf_counter()
        with urllib.request.urlopen(req, timeout=30.0) as resp:
            resp.read()
        t1 = time.perf_counter()
        latencies.append((t1 - t0) * 1000.0)

    return latencies


def main():
    print("=" * 80)
    print("BUTIR 4: S2 LATENCY BENCHMARK (/sanitize, IndoBERT ONNX Active)")
    print("=" * 80)

    url = "http://127.0.0.1:8000/sanitize"
    docs_url = "http://127.0.0.1:8000/docs"
    server_proc = None

    # Check if server already running
    if not wait_for_server(docs_url, timeout_sec=1.5):
        print("Starting Backend server on port 8000 with IndoBERT ONNX...")
        env = dict(os.environ)
        env["ONNX_INTRA_OP_THREADS"] = "6"
        env["HF_HUB_OFFLINE"] = "1"
        env["TRANSFORMERS_OFFLINE"] = "1"
        server_proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", "8000"],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            cwd=str(ROOT),
        )
        assert wait_for_server(docs_url, timeout_sec=45.0), "Backend failed to start on port 8000"
        print("Backend server started successfully.")
    else:
        print("Backend server is already running on port 8000.")

    try:
        lengths = [100, 500, 1000]
        n_requests = 100
        warmup_n = 10

        results = {}

        for length in lengths:
            print(f"\n--- Testing Prompt Length: {length} characters ---")
            prompt_sample = make_prompt(length, "REF_A")
            assert len(prompt_sample) == length, f"Prompt length mismatch: {len(prompt_sample)} vs {length}"
            prompts = [make_prompt(length, f"REQ_{i:03d}") for i in range(n_requests)]

            lats = measure_latencies(url, prompts, warmup_count=warmup_n)

            median_lat = float(np.median(lats))
            p95_lat = float(np.percentile(lats, 95))
            mean_lat = float(np.mean(lats))
            min_lat = float(np.min(lats))
            max_lat = float(np.max(lats))

            print(f"  Result ({length} chars): Median = {median_lat:.2f} ms | p95 = {p95_lat:.2f} ms | Mean = {mean_lat:.2f} ms [Min: {min_lat:.2f}, Max: {max_lat:.2f}]")

            results[str(length)] = {
                "target_char_length": length,
                "requests_count": n_requests,
                "warmup_count": warmup_n,
                "median_ms": round(median_lat, 2),
                "p95_ms": round(p95_lat, 2),
                "mean_ms": round(mean_lat, 2),
                "min_ms": round(min_lat, 2),
                "max_ms": round(max_lat, 2),
                "raw_latencies_ms": [round(x, 2) for x in lats],
            }

        out_file = ROOT / "reports" / "s2_benchmark_report.json"
        with open(out_file, "w", encoding="utf-8") as f:
            json.dump(results, f, indent=2)

        print("\n" + "=" * 80)
        print(f"BENCHMARK COMPLETED. Saved to {out_file}")
        print("=" * 80)

    finally:
        if server_proc:
            print("Shutting down benchmark server...")
            server_proc.terminate()
            try:
                server_proc.wait(timeout=5)
            except Exception:
                server_proc.kill()


if __name__ == "__main__":
    main()
