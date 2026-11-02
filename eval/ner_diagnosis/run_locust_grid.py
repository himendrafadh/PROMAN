"""Locust Grid Search for v4:
Compare combinations of (ONNX_INTRA_OP_THREADS x Semaphore):
- 8x4
- 4x4
- 8x2
- 4x2
For each combination, run 10 and 25 clients (1 minute each).
Validate masked_text against structured gold (K7).
Select winning configuration based on p95 at 25 clients without violations.

CATATAN: Skrip ini dan manipulasi env var INFERENCE_SEMAPHORE_LIMIT merupakan alat eksperimen
(experimental diagnostic tooling). File produksi `main.py` final mempertahankan
`_INFERENCE_SEMAPHORE = threading.Semaphore(4)` secara konstan tanpa modifikasi kode/logika.
"""
from __future__ import annotations

import csv
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "eval/ner_diagnosis")]
ART = ROOT / "eval/ner_diagnosis/artifacts"

PYTHON_EXE = sys.executable
LOCUST_EXE = str(Path(PYTHON_EXE).parent / "locust.exe")
LOCUSTFILE = str(ROOT / "eval/ner_diagnosis/locustfile.py")


def wait_for_server(port: int = 8000, timeout: float = 30.0) -> bool:
    t0 = time.time()
    url = f"http://127.0.0.1:{port}/docs"
    while time.time() - t0 < timeout:
        try:
            with urllib.request.urlopen(url, timeout=1.0) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            time.sleep(0.5)
    return False


def run_single_benchmark(tag: str, users: int, duration_s: int = 60) -> dict:
    csv_prefix = str(ART / f"locust_grid_{tag}_{users}u")
    cmd = [
        LOCUST_EXE,
        "-f", LOCUSTFILE,
        "--host", "http://127.0.0.1:8000",
        "-u", str(users),
        "-r", "10",
        "--run-time", f"{duration_s}s",
        "--headless",
        "--csv", csv_prefix,
    ]
    print(f"\n---> Running Locust: {tag} with {users} users for {duration_s}s...")
    t0 = time.perf_counter()
    res = subprocess.run(cmd, capture_output=True, text=True)
    elapsed = time.perf_counter() - t0
    print(f"     Locust finished in {elapsed:.1f}s (exit code: {res.returncode})")

    # Read CSV stats
    stats_csv = Path(f"{csv_prefix}_stats.csv")
    req_count = 0
    fail_count = 0
    med_ms = 0.0
    p95_ms = 0.0
    avg_ms = 0.0
    rps = 0.0

    if stats_csv.exists():
        with open(stats_csv, encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                if row.get("Name") == "/sanitize" or row.get("Type") == "POST":
                    req_count = int(row.get("Request Count", 0))
                    fail_count = int(row.get("Failure Count", 0))
                    med_ms = float(row.get("Median Response Time", 0.0))
                    p95_ms = float(row.get("95%", 0.0))
                    avg_ms = float(row.get("Average Response Time", 0.0))
                    rps = float(row.get("Requests/s", 0.0))

    # Read validation stats
    val_json = ART / "locust_k7_response_validation.json"
    val_stats = {}
    if val_json.exists():
        try:
            with open(val_json, encoding="utf-8") as f:
                val_stats = json.load(f)
        except Exception:
            val_stats = {}

    struct_violations = val_stats.get("structured_pii_violations", 0)
    clean_responses = val_stats.get("clean_responses", 0)

    fail_rate = (fail_count / req_count * 100.0) if req_count > 0 else 0.0

    return {
        "tag": tag,
        "users": users,
        "duration_s": duration_s,
        "requests": req_count,
        "failures": fail_count,
        "failure_rate_pct": round(fail_rate, 2),
        "requests_per_sec": round(rps, 2),
        "median_ms": round(med_ms, 2),
        "p95_ms": round(p95_ms, 2),
        "avg_ms": round(avg_ms, 2),
        "structured_pii_violations": struct_violations,
        "clean_responses": clean_responses,
    }


def main():
    print("=" * 80)
    print("LOCUST GRID SEARCH: ONNX_INTRA_OP_THREADS x Semaphore")
    print("Kombinasi yang diuji: 8x4, 4x4, 8x2, 4x2 pada 10 dan 25 klien (durasi 1 menit)")
    print("=" * 80)

    configs = [
        {"tag": "8x4", "threads": 8, "semaphore": 4},
        {"tag": "4x4", "threads": 4, "semaphore": 4},
        {"tag": "8x2", "threads": 8, "semaphore": 2},
        {"tag": "4x2", "threads": 4, "semaphore": 2},
    ]

    grid_results = {}

    for cfg in configs:
        tag = cfg["tag"]
        threads = cfg["threads"]
        sem = cfg["semaphore"]
        print(f"\n=======================================================")
        print(f"PENGUJIAN KONFIGURASI: {tag} (Threads={threads}, Semaphore={sem})")
        print(f"=======================================================")

        # Launch Uvicorn with specific env vars
        env = os.environ.copy()
        env["ONNX_INTRA_OP_THREADS"] = str(threads)
        env["INFERENCE_SEMAPHORE_LIMIT"] = str(sem)
        env["INFERENCE_BACKEND"] = "onnx"

        server_cmd = [
            PYTHON_EXE,
            "-m", "uvicorn",
            "main:app",
            "--host", "127.0.0.1",
            "--port", "8000",
            "--log-level", "warning",
        ]
        server_proc = subprocess.Popen(server_cmd, env=env)
        print("Waiting for Uvicorn server to start...")
        if not wait_for_server(port=8000, timeout=30.0):
            print("ERROR: Uvicorn server failed to start!")
            server_proc.kill()
            continue

        print("Uvicorn server is ready. Beginning Locust benchmarks...")
        grid_results[tag] = {}

        # 1. Test 10 users
        r_10 = run_single_benchmark(tag, users=10, duration_s=60)
        grid_results[tag]["10u"] = r_10
        print(f"  --> 10 Klien: Med={r_10['median_ms']} ms | p95={r_10['p95_ms']} ms | Fails={r_10['failures']} | StructViol={r_10['structured_pii_violations']}")

        # 2. Test 25 users
        r_25 = run_single_benchmark(tag, users=25, duration_s=60)
        grid_results[tag]["25u"] = r_25
        print(f"  --> 25 Klien: Med={r_25['median_ms']} ms | p95={r_25['p95_ms']} ms | Fails={r_25['failures']} | StructViol={r_25['structured_pii_violations']}")

        # Shut down Uvicorn cleanly
        print("Stopping Uvicorn server...")
        server_proc.terminate()
        try:
            server_proc.wait(timeout=10.0)
        except subprocess.TimeoutExpired:
            server_proc.kill()
            server_proc.wait()
        print(f"Server stopped for {tag}.")
        time.sleep(2.0)

    # Summary table
    print("\n" + "=" * 80)
    print("RINGKASAN HASIL GRID SEARCH LOCUST (v4 ONNX):")
    print("=" * 80)
    header = f"{'Config':<8} | {'Users':<6} | {'Reqs':<6} | {'Fail (%)':<9} | {'Median (ms)':<12} | {'p95 (ms)':<10} | {'RPS':<7} | {'Struct Viol'}"
    print(header)
    print("-" * len(header))

    valid_candidates = []

    for cfg in configs:
        tag = cfg["tag"]
        if tag not in grid_results:
            continue
        for u in ["10u", "25u"]:
            r = grid_results[tag][u]
            row = (
                f"{tag:<8} | {r['users']:<6} | {r['requests']:<6} | {r['failure_rate_pct']:<9.2f} | "
                f"{r['median_ms']:<12.1f} | {r['p95_ms']:<10.1f} | {r['requests_per_sec']:<7.1f} | {r['structured_pii_violations']}"
            )
            print(row)
        
        # Consider 25u performance for decision
        r25 = grid_results[tag].get("25u")
        if r25 and r25["structured_pii_violations"] == 0 and r25["failure_rate_pct"] == 0.0:
            valid_candidates.append((tag, r25["p95_ms"], r25["median_ms"]))

    # Selection
    valid_candidates.sort(key=lambda x: x[1])  # sort by p95 at 25 clients
    best_config, best_p95, best_med = valid_candidates[0]

    print("\n" + "=" * 80)
    print(f"KONFIGURASI TERPILIH (Berdasarkan p95 terendah pada 25 klien tanpa pelanggaran):")
    print(f"--> {best_config} (p95 = {best_p95:.1f} ms, Median = {best_med:.1f} ms, Pelanggaran = 0)")
    print("=" * 80)

    out_file = ART / "locust_grid_results.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump({
            "grid_results": grid_results,
            "best_config": {
                "tag": best_config,
                "p95_ms_25u": best_p95,
                "median_ms_25u": best_med,
            }
        }, f, indent=2)
    print(f"\nHasil lengkap grid search disimpan ke: {out_file}")


if __name__ == "__main__":
    main()
