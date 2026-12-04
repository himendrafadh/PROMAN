#!/usr/bin/env python3
"""Measure 3-Run Latency Variations for K6 Backend and A5 Browser E2E.
Requirements (Tahap 9 Butir 4):
- 3 consecutive full runs under identical conditions (ONNX_INTRA_OP_THREADS=6).
- Records CPU governor, load average, and temperature (sensors).
- Reports min, median, max per metric (median and p95) across 3 runs.
- Designates the median run as official.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT)]


def get_telemetry() -> dict:
    gov = "unknown"
    try:
        gov = Path("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor").read_text().strip()
    except Exception:
        pass

    load = ["0.0", "0.0", "0.0"]
    try:
        load = Path("/proc/loadavg").read_text().strip().split()[:3]
    except Exception:
        pass

    temp = "N/A"
    try:
        res = subprocess.run(["sensors"], capture_output=True, text=True, timeout=2)
        for line in res.stdout.splitlines():
            if "Tctl:" in line or "CPUTIN:" in line:
                temp = line.strip()
                break
    except Exception:
        pass

    return {
        "cpu_governor": gov,
        "load_avg": load,
        "temperature": temp,
        "timestamp": time.time(),
    }


def run_k6_subprocess(engine: str, threads: int = 6) -> dict:
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as tmp:
        tmp_path = tmp.name

    try:
        env = os.environ.copy()
        env["ONNX_INTRA_OP_THREADS"] = str(threads)
        env["NER_ENGINE"] = engine
        env["HF_HUB_OFFLINE"] = "1"
        env["TRANSFORMERS_OFFLINE"] = "1"
        env["INFERENCE_BACKEND"] = "onnx"

        cmd = [
            sys.executable,
            str(ROOT / "scripts/measure_k6_backend.py"),
            "--engine", engine,
            "--threads", str(threads),
            "--out", tmp_path,
        ]
        res = subprocess.run(cmd, env=env, capture_output=True, text=True, cwd=str(ROOT))
        if res.returncode != 0:
            raise RuntimeError(f"K6 failed: {res.stderr}")

        with open(tmp_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        # Normalize keys: chars_100 -> 100
        out = {}
        for k, v in data.items():
            clean_k = k.replace("chars_", "")
            out[clean_k] = v
        return out
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)


def run_a5_subprocess(engine: str, threads: int = 6) -> dict:
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as tmp:
        tmp_path = tmp.name

    try:
        env = os.environ.copy()
        env["ONNX_INTRA_OP_THREADS"] = str(threads)
        env["NER_ENGINE"] = engine
        env["HF_HUB_OFFLINE"] = "1"
        env["TRANSFORMERS_OFFLINE"] = "1"
        env["INFERENCE_BACKEND"] = "onnx"

        cmd = [
            sys.executable,
            "-c",
            f"""
import sys
from pathlib import Path
ROOT = Path('{ROOT}')
sys.path[:0] = [str(ROOT)]
import scripts.measure_a5_browser_latency as a5
import json

res = a5.run_a5_for_engine('{engine}', threads={threads}, warmup=10, n=100)
with open('{tmp_path}', 'w') as f:
    json.dump(res['lengths'], f)
"""
        ]
        res = subprocess.run(cmd, env=env, capture_output=True, text=True, cwd=str(ROOT))
        if res.returncode != 0:
            raise RuntimeError(f"A5 failed: {res.stderr}\nOutput: {res.stdout}")

        with open(tmp_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--k6-only", action="store_true")
    parser.add_argument("--a5-only", action="store_true")
    args = parser.parse_args()

    results = {
        "telemetry_start": get_telemetry(),
        "k6_variations": {},
        "a5_variations": {},
    }

    engines = ["indobert", "spacy"]
    lengths = ["100", "500", "1000"]

    # 1. K6 Backend 3 Runs
    if not args.a5_only:
        print("\n=======================================================")
        print("MEMULAI 3 RUN K6 BACKEND BENCHMARK (THREADS=6)")
        print("=======================================================")
        for eng in engines:
            print(f"\n--- Mengukur K6 {eng.upper()} (3 Run Penuh) ---")
            raw_runs = []
            for r_idx in range(1, 4):
                telem = get_telemetry()
                print(f"  Run {r_idx}/3 [Gov: {telem['cpu_governor']}, Load: {telem['load_avg']}, Temp: {telem['temperature']}]...")
                run_res = run_k6_subprocess(eng, threads=6)
                raw_runs.append(run_res)
                print(f"    100 chars: Median={run_res['100']['median_ms']} ms, p95={run_res['100']['p95_ms']} ms")
                print(f"    500 chars: Median={run_res['500']['median_ms']} ms, p95={run_res['500']['p95_ms']} ms")
                print(f"   1000 chars: Median={run_res['1000']['median_ms']} ms, p95={run_res['1000']['p95_ms']} ms")

            # Summarize per length
            eng_summary = {}
            for L in lengths:
                l_runs = [r[L] for r in raw_runs]
                eng_summary[L] = {
                    "raw_runs": l_runs,
                    "metrics": {
                        "median_ms": {
                            "run1": l_runs[0]["median_ms"],
                            "run2": l_runs[1]["median_ms"],
                            "run3": l_runs[2]["median_ms"],
                            "min": round(min(r["median_ms"] for r in l_runs), 2),
                            "median": round(statistics.median([r["median_ms"] for r in l_runs]), 2),
                            "max": round(max(r["median_ms"] for r in l_runs), 2),
                        },
                        "p95_ms": {
                            "run1": l_runs[0]["p95_ms"],
                            "run2": l_runs[1]["p95_ms"],
                            "run3": l_runs[2]["p95_ms"],
                            "min": round(min(r["p95_ms"] for r in l_runs), 2),
                            "median": round(statistics.median([r["p95_ms"] for r in l_runs]), 2),
                            "max": round(max(r["p95_ms"] for r in l_runs), 2),
                        },
                    }
                }
            results["k6_variations"][eng] = eng_summary

    # 2. A5 Browser E2E 3 Runs
    if not args.k6_only:
        print("\n=======================================================")
        print("MEMULAI 3 RUN A5 BROWSER E2E BENCHMARK (THREADS=6)")
        print("=======================================================")
        for eng in engines:
            print(f"\n--- Mengukur A5 Browser E2E {eng.upper()} (3 Run Penuh) ---")
            raw_runs = []
            for r_idx in range(1, 4):
                telem = get_telemetry()
                print(f"  Run {r_idx}/3 [Gov: {telem['cpu_governor']}, Load: {telem['load_avg']}, Temp: {telem['temperature']}]...")
                run_res = run_a5_subprocess(eng, threads=6)
                raw_runs.append(run_res)
                print(f"    100 chars Mode B: Median={run_res['100']['mode_b']['median_ms']} ms, Delta={run_res['100']['delta_median_b_minus_a_ms']} ms")
                print(f"    500 chars Mode B: Median={run_res['500']['mode_b']['median_ms']} ms, Delta={run_res['500']['delta_median_b_minus_a_ms']} ms")
                print(f"   1000 chars Mode B: Median={run_res['1000']['mode_b']['median_ms']} ms, Delta={run_res['1000']['delta_median_b_minus_a_ms']} ms")

            # Summarize per length
            eng_summary = {}
            for L in lengths:
                l_runs = [r[L] for r in raw_runs]
                eng_summary[L] = {
                    "raw_runs": l_runs,
                    "mode_b_median_ms": {
                        "run1": l_runs[0]["mode_b"]["median_ms"],
                        "run2": l_runs[1]["mode_b"]["median_ms"],
                        "run3": l_runs[2]["mode_b"]["median_ms"],
                        "min": round(min(r["mode_b"]["median_ms"] for r in l_runs), 2),
                        "median": round(statistics.median([r["mode_b"]["median_ms"] for r in l_runs]), 2),
                        "max": round(max(r["mode_b"]["median_ms"] for r in l_runs), 2),
                    },
                    "mode_b_p95_ms": {
                        "run1": l_runs[0]["mode_b"]["p95_ms"],
                        "run2": l_runs[1]["mode_b"]["p95_ms"],
                        "run3": l_runs[2]["mode_b"]["p95_ms"],
                        "min": round(min(r["mode_b"]["p95_ms"] for r in l_runs), 2),
                        "median": round(statistics.median([r["mode_b"]["p95_ms"] for r in l_runs]), 2),
                        "max": round(max(r["mode_b"]["p95_ms"] for r in l_runs), 2),
                    },
                    "delta_median_ms": {
                        "run1": l_runs[0]["delta_median_b_minus_a_ms"],
                        "run2": l_runs[1]["delta_median_b_minus_a_ms"],
                        "run3": l_runs[2]["delta_median_b_minus_a_ms"],
                        "min": round(min(r["delta_median_b_minus_a_ms"] for r in l_runs), 2),
                        "median": round(statistics.median([r["delta_median_b_minus_a_ms"] for r in l_runs]), 2),
                        "max": round(max(r["delta_median_b_minus_a_ms"] for r in l_runs), 2),
                    },
                }
            results["a5_variations"][eng] = eng_summary

    results["telemetry_end"] = get_telemetry()

    out_file = ROOT / "reports" / "measurement_variations_3runs.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)

    print(f"\n[Variasi Ukuran] Pengukuran 3 run selesai. Data disimpan di {out_file}")


if __name__ == "__main__":
    main()
