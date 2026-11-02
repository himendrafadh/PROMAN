"""Measure 1000-character latency for v5/v6 placeholder anonymization.
Protocol:
- n = 100, warm-up = 10.
- Length: exactly 1000 characters.
- Machine: AMD Ryzen 7 PRO 7840U.
- Backend: ONNX Runtime FP32 CPU (intra_op_threads=8).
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


def main():
    target_chars = 1000
    n = 100
    warmup = 10

    prompt_text = build_prompt_of_length(target_chars)
    req = api.PromptRequest(text=prompt_text)

    print(f"Warm-up ({warmup} iterations)...")
    for _ in range(warmup):
        _ = api.sanitize_prompt(req)

    print(f"Measuring latency ({n} iterations)...")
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

    res = {
        "target_chars": target_chars,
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

    print("\nHASIL PENGUKURAN LATENSI 1000 KARAKTER:")
    print(f"  Median : {res['median_ms']:.2f} ms (<=300 ms: {k6_med_pass})")
    print(f"  p95    : {res['p95_ms']:.2f} ms (<=500 ms: {k6_p95_pass})")
    print(f"  Mean   : {res['mean_ms']:.2f} ms")
    print(f"  Std    : {res['std_ms']:.2f} ms")
    print(f"  Min/Max: [{res['min_ms']:.2f}, {res['max_ms']:.2f}] ms")
    print(f"  K6     : {'LOLOS' if res['k6_all_pass'] else 'TIDAK LOLOS'}")

    out_file = ART / "v5_v6_1000_latency.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(res, f, indent=2)
    print(f"Disimpan ke {out_file}")


if __name__ == "__main__":
    main()
