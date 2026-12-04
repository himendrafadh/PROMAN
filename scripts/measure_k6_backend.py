"""Measure K6 backend latency per engine and thread configuration.
Protocol:
- Warm-up: 10 sequential requests
- Measurement: 100 sequential requests
- Lengths: 100, 500, 1000 characters (synthetic)
- Engines: IndoBERT ONNX, spaCy
- Threads: default (8), 6
Metrics reported: median, p95, p99, min, max (mean, std).
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "eval/ner_diagnosis")]

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ["INFERENCE_BACKEND"] = "onnx"


def build_prompt_of_length(target_chars: int) -> str:
    base_sentences = [
        "Halo, nama saya Budi Santoso dan saya bertugas di Jakarta. ",
        "Dokumen verifikasi anggaran telah ditinjau oleh Siti Rahmawati kemarin. ",
        "Kami merencanakan koordinasi sistem privasi bersama Hendra Gunawan minggu ini. ",
        "Seluruh proses audit harus mematuhi kepatuhan standar operasional prosedur. ",
        "Pertemuan teknis dengan Joko Widodo dijadwalkan pada hari Jumat mendatang. ",
        "Laporan akhir akan diserahkan kepada Megawati Soekarnoputri untuk persetujuan. ",
    ]
    text = ""
    idx = 0
    while len(text) < target_chars:
        text += base_sentences[idx % len(base_sentences)]
        idx += 1
    trimmed = text[:target_chars]
    if len(trimmed) > 0 and trimmed[-1] != ".":
        trimmed = trimmed[:-1] + "."
    assert len(trimmed) == target_chars, f"Expected {target_chars}, got {len(trimmed)}"
    return trimmed


def run_benchmark(engine: str, threads: int, target_chars: int, warmup: int = 10, n: int = 100) -> dict:
    import main as api

    prompt_text = build_prompt_of_length(target_chars)
    req = api.PromptRequest(text=prompt_text)

    # Warm-up
    for _ in range(warmup):
        _ = api.sanitize_prompt(req)

    latencies_ms = []
    for _ in range(n):
        t0 = time.perf_counter()
        resp = api.sanitize_prompt(req)
        elapsed = (time.perf_counter() - t0) * 1000.0
        latencies_ms.append(elapsed)

    med = statistics.median(latencies_ms)
    p95 = float(np.percentile(latencies_ms, 95))
    p99 = float(np.percentile(latencies_ms, 99))
    mean = statistics.mean(latencies_ms)
    std = statistics.stdev(latencies_ms)
    min_val = min(latencies_ms)
    max_val = max(latencies_ms)

    return {
        "engine": engine,
        "threads": threads,
        "target_chars": target_chars,
        "warmup": warmup,
        "n": n,
        "median_ms": round(med, 2),
        "p95_ms": round(p95, 2),
        "p99_ms": round(p99, 2),
        "mean_ms": round(mean, 2),
        "std_ms": round(std, 2),
        "min_ms": round(min_val, 2),
        "max_ms": round(max_val, 2),
        "k6_median_pass": med <= 300.0,
        "k6_p95_pass": p95 <= 500.0,
        "k6_all_pass": (med <= 300.0) and (p95 <= 500.0),
    }


def main():
    parser = argparse.ArgumentParser(description="K6 Latency Measurement")
    parser.add_argument("--engine", choices=["indobert", "spacy"], default="indobert")
    parser.add_argument("--threads", type=int, default=8)
    parser.add_argument("--out", type=str, default="")
    args = parser.parse_args()

    os.environ["NER_ENGINE"] = args.engine
    os.environ["ONNX_INTRA_OP_THREADS"] = str(args.threads)

    results = {}
    print(f"=== Starting K6 Benchmark: Engine={args.engine}, Threads={args.threads} ===")
    for length in [100, 500, 1000]:
        print(f"Measuring length={length} chars...")
        try:
            res = run_benchmark(args.engine, args.threads, length, warmup=10, n=100)
            results[f"chars_{length}"] = res
            print(f"  Length {length}: Median={res['median_ms']}ms, p95={res['p95_ms']}ms, p99={res['p99_ms']}ms, Min={res['min_ms']}ms, Max={res['max_ms']}ms, K6={res['k6_all_pass']}")
        except Exception as exc:
            err_msg = f"{type(exc).__name__}: {exc}"
            print(f"  Length {length}: ERROR - {err_msg}")
            results[f"chars_{length}"] = {
                "engine": args.engine,
                "threads": args.threads,
                "target_chars": length,
                "error": err_msg,
                "status": "FAILED",
            }

    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(results, f, indent=2)
        print(f"Saved results to {args.out}")


if __name__ == "__main__":
    main()
