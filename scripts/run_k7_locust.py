"""K7 Locust Concurrency Runner for AI Privacy Shield.
Re-runs Locust K7 benchmark with exact previous parameters:
- 10 users and 25 users
- 60 seconds duration each, spawn rate 10 users/sec
- Headless Locust hitting http://127.0.0.1:8000/sanitize
- Reports: throughput (req/s), median response time (ms), p95 (ms), failure rate (%)
- Validates clean server shutdown and port cleanup
"""
from __future__ import annotations

import argparse
import csv
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "eval/ner_diagnosis")]
ART = ROOT / "eval/ner_diagnosis/artifacts"

LOCUSTFILE = ROOT / "eval/ner_diagnosis/locustfile.py"
PYTHON_BIN = sys.executable
LOCUST_BIN = str(Path(PYTHON_BIN).parent / "locust")


def check_port_free(port: int = 8000) -> bool:
    try:
        import socket
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.5)
            res = s.connect_ex(("127.0.0.1", port))
            return res != 0
    except Exception:
        return True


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


def run_benchmark_for_users(users: int, duration_s: int, out_prefix: Path) -> dict:
    cmd = [
        LOCUST_BIN,
        "-f", str(LOCUSTFILE),
        "--host", "http://127.0.0.1:8000",
        "-u", str(users),
        "-r", "10",
        "--run-time", f"{duration_s}s",
        "--headless",
        "--csv", str(out_prefix),
    ]
    print(f"\n---> Running Locust for {users} users, duration {duration_s}s...")
    t0 = time.perf_counter()
    proc = subprocess.run(cmd, capture_output=True, text=True)
    elapsed = time.perf_counter() - t0
    print(f"     Locust finished in {elapsed:.1f}s (exit code: {proc.returncode})")

    stats_csv = Path(f"{out_prefix}_stats.csv")
    metrics = {
        "users": users,
        "duration_s": duration_s,
        "requests": 0,
        "failures": 0,
        "failure_rate_pct": 0.0,
        "requests_per_sec": 0.0,
        "median_ms": 0.0,
        "p95_ms": 0.0,
        "p99_ms": 0.0,
        "avg_ms": 0.0,
        "min_ms": 0.0,
        "max_ms": 0.0,
    }

    if stats_csv.exists():
        with open(stats_csv, encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                if row.get("Name") == "/sanitize" or row.get("Type") == "POST":
                    req_count = int(row.get("Request Count", 0))
                    fail_count = int(row.get("Failure Count", 0))
                    med_ms = float(row.get("Median Response Time", 0.0))
                    p95_ms = float(row.get("95%", 0.0))
                    p99_ms = float(row.get("99%", 0.0))
                    avg_ms = float(row.get("Average Response Time", 0.0))
                    min_ms = float(row.get("Min Response Time", 0.0))
                    max_ms = float(row.get("Max Response Time", 0.0))
                    rps = float(row.get("Requests/s", 0.0))
                    fail_rate = (fail_count / req_count * 100.0) if req_count > 0 else 0.0

                    metrics.update({
                        "requests": req_count,
                        "failures": fail_count,
                        "failure_rate_pct": round(fail_rate, 4),
                        "requests_per_sec": round(rps, 2),
                        "median_ms": round(med_ms, 2),
                        "p95_ms": round(p95_ms, 2),
                        "p99_ms": round(p99_ms, 2),
                        "avg_ms": round(avg_ms, 2),
                        "min_ms": round(min_ms, 2),
                        "max_ms": round(max_ms, 2),
                    })
                    break

    # Read validation stats if present
    val_json = ART / "locust_k7_response_validation.json"
    if val_json.exists():
        try:
            with open(val_json, encoding="utf-8") as f:
                val = json.load(f)
            metrics["structured_pii_violations"] = val.get("structured_pii_violations", 0)
            metrics["clean_responses"] = val.get("clean_responses", 0)
        except Exception:
            pass

    return metrics


def main():
    parser = argparse.ArgumentParser(description="Run Locust K7 benchmark")
    parser.add_argument("--threads", type=int, default=6)
    parser.add_argument("--semaphore", type=int, default=4)
    parser.add_argument("--duration", type=int, default=60)
    parser.add_argument("--out", type=str, default="")
    args = parser.parse_args()

    assert check_port_free(8000), "Port 8000 is not free before running server!"

    env = os.environ.copy()
    env["ONNX_INTRA_OP_THREADS"] = str(args.threads)
    env["INFERENCE_SEMAPHORE_LIMIT"] = str(args.semaphore)
    env["INFERENCE_BACKEND"] = "onnx"
    env["NER_ENGINE"] = "indobert"

    server_cmd = [
        PYTHON_BIN,
        "-m", "uvicorn",
        "main:app",
        "--host", "127.0.0.1",
        "--port", "8000",
        "--log-level", "warning",
    ]

    print(f"Starting server with ONNX_INTRA_OP_THREADS={args.threads}, Semaphore={args.semaphore}...")
    server_proc = subprocess.Popen(server_cmd, cwd=str(ROOT), env=env)

    try:
        if not wait_for_server(8000, timeout=30.0):
            raise RuntimeError("Server failed to start within 30s")
        print("Server is ready and listening on port 8000.")

        res_10u = run_benchmark_for_users(10, args.duration, ROOT / "reports" / f"locust_k7_{args.threads}thd_10u")
        print(f"10 Users Results: RPS={res_10u['requests_per_sec']}, Median={res_10u['median_ms']}ms, p95={res_10u['p95_ms']}ms, FailRate={res_10u['failure_rate_pct']}%")

        res_25u = run_benchmark_for_users(25, args.duration, ROOT / "reports" / f"locust_k7_{args.threads}thd_25u")
        print(f"25 Users Results: RPS={res_25u['requests_per_sec']}, Median={res_25u['median_ms']}ms, p95={res_25u['p95_ms']}ms, FailRate={res_25u['failure_rate_pct']}%")

        final_res = {
            "threads": args.threads,
            "semaphore": args.semaphore,
            "10_users": res_10u,
            "25_users": res_25u,
        }

        if args.out:
            with open(args.out, "w", encoding="utf-8") as f:
                json.dump(final_res, f, indent=2)
            print(f"Saved results to {args.out}")

    finally:
        print("Shutting down uvicorn server...")
        server_proc.terminate()
        try:
            server_proc.wait(timeout=5.0)
        except subprocess.TimeoutExpired:
            server_proc.kill()
            server_proc.wait(timeout=2.0)
        time.sleep(1.0)
        assert check_port_free(8000), "Port 8000 is not free after server shutdown!"
        print("Port 8000 is clean.")


if __name__ == "__main__":
    main()
