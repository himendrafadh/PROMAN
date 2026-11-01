"""Measure single-client end-to-end latency for /sanitize v2.
Measures 100, 500, and 1000 character prompts with n=100 iterations and 10 warm-up runs.
Calculates median, p95, mean, std, min, and max.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import time
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "eval/ner_diagnosis")]
ART = ROOT / "eval/ner_diagnosis/artifacts"

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

import main as api
from person_dev_experiments import read_jsonl


def prepare_texts() -> dict[int, str]:
    raw_prompts = read_jsonl(ART / "synthetic_person_prompts.jsonl")
    combined = " ".join(p["text"] for p in raw_prompts[:30])

    texts = {}
    for length in [100, 500, 1000]:
        t = combined[:length]
        if len(t) < length:
            t = t.ljust(length, " ")
        texts[length] = t
        assert len(texts[length]) == length, f"Expected length {length}, got {len(texts[length])}"
    return texts


def measure():
    texts = prepare_texts()
    results = {}

    print("=" * 70)
    print("PENGUKURAN ULANG LATENSI /sanitize v2 (Satu Klien, n=100, Warm-up=10)")
    print("=" * 70)

    for length in [100, 500, 1000]:
        prompt_text = texts[length]
        req = api.PromptRequest(text=prompt_text)

        # 1. Warm-up (10 runs)
        for _ in range(10):
            api.sanitize_prompt(req)

        # 2. Timed runs (n=100)
        times = []
        for _ in range(100):
            t0 = time.perf_counter()
            api.sanitize_prompt(req)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            times.append(elapsed_ms)

        med = float(np.median(times))
        p95 = float(np.percentile(times, 95))
        mean = float(np.mean(times))
        std = float(np.std(times))
        min_val = float(np.min(times))
        max_val = float(np.max(times))

        results[length] = {
            "median": med,
            "p95": p95,
            "mean": mean,
            "std": std,
            "min": min_val,
            "max": max_val,
            "n": 100,
            "warmup": 10,
        }

        print(f"\n[Panjang {length} Karakter]")
        print(f"  Median: {med:.2f} ms")
        print(f"  p95:    {p95:.2f} ms")
        print(f"  Mean:   {mean:.2f} ms")
        print(f"  Std:    {std:.2f} ms")
        print(f"  [Min, Max]: [{min_val:.2f}, {max_val:.2f}] ms")

    out_file = ART / "v2_latency_results.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    print(f"\nHasil pengukuran disimpan ke: {out_file}")


if __name__ == "__main__":
    measure()
