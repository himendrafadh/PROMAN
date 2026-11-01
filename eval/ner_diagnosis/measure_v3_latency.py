"""Remeasure v3 latency across lengths: 100, 500, 1000, 2000, 3500 characters.
Protocol:
- n = 100 per length, warm-up = 10.
- Report median, p95, mean, std, min/max.
- Generate ASCII/bin histogram to detect bimodality.
- Explicitly report p95 as measured.
"""
from __future__ import annotations

import json
import math
import os
import statistics
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "eval/ner_diagnosis")]
ART = ROOT / "eval/ner_diagnosis/artifacts"

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

import numpy as np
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


def compute_histogram(values: list[float], num_bins: int = 10) -> dict:
    min_v = min(values)
    max_v = max(values)
    if min_v == max_v:
        return {"bins": [f"{min_v:.1f}"], "counts": [len(values)], "is_bimodal": False}
        
    bin_width = (max_v - min_v) / num_bins
    counts = [0] * num_bins
    bin_edges = [min_v + i * bin_width for i in range(num_bins + 1)]
    
    for v in values:
        idx = min(int((v - min_v) / bin_width), num_bins - 1)
        counts[idx] += 1
        
    # Check for bimodality: count local peaks with dip in between
    peaks = []
    for i in range(len(counts)):
        is_left_lower = (i == 0) or (counts[i] >= counts[i-1])
        is_right_lower = (i == len(counts) - 1) or (counts[i] >= counts[i+1])
        if is_left_lower and is_right_lower and counts[i] > (len(values) * 0.05):
            peaks.append(i)
            
    is_bimodal = len(peaks) >= 2
    
    bin_labels = [f"[{bin_edges[i]:.1f} - {bin_edges[i+1]:.1f} ms]" for i in range(num_bins)]
    return {
        "bin_labels": bin_labels,
        "counts": counts,
        "is_bimodal": is_bimodal,
        "peak_bins": peaks,
    }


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
    hist = compute_histogram(latencies_ms, num_bins=10)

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
        "histogram": hist,
    }


def main():
    print("=" * 70)
    print("PENGUKURAN ULANG LATENSI /sanitize v3 (n=100, warm-up 10)")
    print("=" * 70)

    lengths = [100, 500, 1000, 2000, 3500]
    results = {}

    for length in lengths:
        print(f"\nMengukur latensi untuk {length} karakter...")
        res = measure_length(length, n=100, warmup=10)
        results[f"chars_{length}"] = res
        print(f"  Median: {res['median_ms']:.2f} ms")
        print(f"  p95:    {res['p95_ms']:.2f} ms")
        print(f"  Mean:   {res['mean_ms']:.2f} ms (std: {res['std_ms']:.2f} ms)")
        print(f"  Min/Max: [{res['min_ms']:.2f}, {res['max_ms']:.2f}] ms")
        print(f"  Bimodal: {res['histogram']['is_bimodal']}")
        print("  Distribusi Histogram:")
        for label, count in zip(res["histogram"]["bin_labels"], res["histogram"]["counts"]):
            bar = "#" * int(count / 2)
            print(f"    {label:<22} | {count:3d} {bar}")

    print("\n" + "=" * 70)
    print("RINGKASAN LATENSI v3:")
    print("=" * 70)
    print(f"{'Panjang':<15} | {'Median (ms)':<12} | {'p95 (ms)':<10} | {'Mean (ms)':<10} | {'Std (ms)':<10} | {'Min/Max (ms)':<18}")
    print("-" * 80)
    for length in lengths:
        r = results[f"chars_{length}"]
        print(f"{length} karakter".ljust(15) + f" | {r['median_ms']:<12.2f} | {r['p95_ms']:<10.2f} | {r['mean_ms']:<10.2f} | {r['std_ms']:<10.2f} | [{r['min_ms']:.1f}, {r['max_ms']:.1f}]")

    out_file = ART / "v3_latency_results.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    print(f"\nHasil pengukuran latensi v3 disimpan ke: {out_file}")


if __name__ == "__main__":
    main()
