"""Measure v4 ONNX latency across lengths: 100, 500, 1000, 2000, 3500 characters.
Protocol:
- n = 100 per length, warm-up = 10.
- Machine: AMD Ryzen 7 PRO 7840U (8 cores / 16 threads, AC plugged in).
- Report median, p95, mean, std, min/max.
- Report K6 target status: median <= 300 ms AND p95 <= 500 ms.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import statistics
import sys
import time
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "eval/ner_diagnosis")]
ART = ROOT / "eval/ner_diagnosis/artifacts"

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ["INFERENCE_BACKEND"] = "onnx"

import main as api


def build_prompt_of_length(target_chars: int) -> str:
    """Construct realistic Indonesian prompt with names and sentences to EXACT target length."""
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


def measure_length(target_chars: int, n: int = 100, warmup: int = 10) -> dict:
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
    mean = statistics.mean(latencies_ms)
    std = statistics.stdev(latencies_ms)
    min_val = min(latencies_ms)
    max_val = max(latencies_ms)

    k6_med_pass = med <= 300.0
    k6_p95_pass = p95 <= 500.0

    return {
        "target_chars": target_chars,
        "actual_chars": len(prompt_text),
        "n": n,
        "warmup": warmup,
        "median_ms": round(med, 2),
        "p95_ms": round(p95, 2),
        "mean_ms": round(mean, 2),
        "std_ms": round(std, 2),
        "min_ms": round(min_val, 2),
        "max_ms": round(max_val, 2),
        "k6_median_pass": k6_med_pass,
        "k6_p95_pass": k6_p95_pass,
        "k6_all_pass": k6_med_pass and k6_p95_pass,
    }


def main():
    print("=" * 70)
    print("PENGUKURAN LATENSI /sanitize v4 (ONNX Runtime FP32 CPU)")
    print("Spesifikasi: AMD Ryzen 7 PRO 7840U (8C/16T), intra_op_threads=8")
    print("Protokol: n = 100, warm-up = 10 iterasi per panjang teks")
    print("=" * 70)

    lengths = [100, 500, 1000, 2000, 3500]
    results = {}

    for length in lengths:
        print(f"\nMengukur latensi untuk {length} karakter...")
        res = measure_length(length, n=100, warmup=10)
        results[f"chars_{length}"] = res
        status = "LOLOS" if res["k6_all_pass"] else "TIDAK MEMENUHI"
        print(f"  Median: {res['median_ms']:.2f} ms (<=300 ms: {res['k6_median_pass']})")
        print(f"  p95:    {res['p95_ms']:.2f} ms (<=500 ms: {res['k6_p95_pass']})")
        print(f"  Mean:   {res['mean_ms']:.2f} ms (std: {res['std_ms']:.2f} ms)")
        print(f"  Min/Max: [{res['min_ms']:.2f}, {res['max_ms']:.2f}] ms")
        print(f"  Target K6: {status}")

    print("\n" + "=" * 80)
    print("RINGKASAN LATENSI v4 (ONNX Runtime FP32):")
    print("=" * 80)
    print(f"{'Panjang':<15} | {'Median (ms)':<12} | {'p95 (ms)':<10} | {'Mean (ms)':<10} | {'Std (ms)':<10} | {'Min/Max (ms)':<18} | {'K6 Status'}")
    print("-" * 92)
    for length in lengths:
        r = results[f"chars_{length}"]
        k6_str = "LOLOS" if r["k6_all_pass"] else ("p95 Lolos" if r["k6_p95_pass"] else "Tidak Lolos")
        print(f"{length} karakter".ljust(15) + f" | {r['median_ms']:<12.2f} | {r['p95_ms']:<10.2f} | {r['mean_ms']:<10.2f} | {r['std_ms']:<10.2f} | [{r['min_ms']:.1f}, {r['max_ms']:.1f}]".ljust(21) + f" | {k6_str}")

    out_file = ART / "v4_latency_results.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    print(f"\nHasil pengukuran latensi v4 disimpan ke: {out_file}")


if __name__ == "__main__":
    main()
