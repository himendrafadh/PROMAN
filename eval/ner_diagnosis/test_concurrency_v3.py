"""Concurrency robustness test for v3 (200 mixed short/long requests on 10 and 25 workers).
Verifies 100% exact match against sequential baseline.
"""
from __future__ import annotations

import concurrent.futures
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "eval/ner_diagnosis")]
ART = ROOT / "eval/ner_diagnosis/artifacts"

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

import main as api
from person_dev_experiments import read_jsonl
from test_50_long_prompts import build_50_long_prompts


def build_mixed_dataset(n: int = 200) -> list[dict]:
    # 1. Short prompts from SYNTH-DEV (50-120 chars)
    synth_prompts = read_jsonl(ART / "synthetic_person_prompts.jsonl")
    short_pool = [p["text"] for p in synth_prompts[:100]]

    # 2. Long prompts from LONG-DEV (1000-3500 chars)
    long_prompts = build_50_long_prompts(seed=42)
    long_pool = [p["text"] for p in long_prompts] * 2  # 100 long prompts

    # Interleave short and long
    mixed = []
    for i in range(100):
        mixed.append({"id": len(mixed), "type": "short", "text": short_pool[i]})
        mixed.append({"id": len(mixed), "type": "long", "text": long_pool[i]})

    print(f"Built mixed dataset of {len(mixed)} requests (100 short, 100 long).")
    return mixed


def run_single(item: dict) -> dict:
    resp = api.sanitize_prompt(api.PromptRequest(text=item["text"]))
    entities = [
        (e.entity_type, e.start, e.end, round(float(e.score), 4))
        for e in resp.extracted_entities
    ]
    return {
        "id": item["id"],
        "masked_text": resp.masked_text,
        "entities": entities,
    }


def main():
    print("=" * 70)
    print("UJI KONKURANSI v3: 200 REQUEST CAMPURAN PENDEK/PANJANG")
    print("=" * 70)

    dataset = build_mixed_dataset(200)

    # 1. Sequential baseline
    print("\n[1] Menjalankan baseline sekuensial (200 requests)...")
    t0 = time.perf_counter()
    seq_results = [run_single(item) for item in dataset]
    seq_time = time.perf_counter() - t0
    print(f"Baseline sekuensial selesai dalam {seq_time:.2f}s.")
    seq_map = {r["id"]: r for r in seq_results}

    # 2. Concurrency with 10 workers
    print("\n[2] Menjalankan konkurensi dengan 10 pekerja...")
    t0 = time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
        c10_results = list(executor.map(run_single, dataset))
    c10_time = time.perf_counter() - t0
    print(f"Konkurensi 10 pekerja selesai dalam {c10_time:.2f}s (speedup {seq_time/c10_time:.2f}x).")

    # Verify 10 workers vs sequential
    mismatches_10 = 0
    for r in c10_results:
        seq_r = seq_map[r["id"]]
        if r != seq_r:
            mismatches_10 += 1

    print(f"Hasil 10 pekerja vs sekuensial: {len(c10_results)-mismatches_10}/{len(c10_results)} identik ({mismatches_10} ketidakcocokan).")

    # 3. Concurrency with 25 workers
    print("\n[3] Menjalankan konkurensi dengan 25 pekerja...")
    t0 = time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(max_workers=25) as executor:
        c25_results = list(executor.map(run_single, dataset))
    c25_time = time.perf_counter() - t0
    print(f"Konkurensi 25 pekerja selesai dalam {c25_time:.2f}s (speedup {seq_time/c25_time:.2f}x).")

    # Verify 25 workers vs sequential
    mismatches_25 = 0
    for r in c25_results:
        seq_r = seq_map[r["id"]]
        if r != seq_r:
            mismatches_25 += 1

    print(f"Hasil 25 pekerja vs sekuensial: {len(c25_results)-mismatches_25}/{len(c25_results)} identik ({mismatches_25} ketidakcocokan).")

    # Summary
    success = (mismatches_10 == 0) and (mismatches_25 == 0)
    print("\n" + "=" * 70)
    if success:
        print("SEMUA UJI KONKURANSI v3 SUKSES: 100.00% IDENTIK DENGAN SEKUENSIAL!")
    else:
        print("Terdapat ketidakcocokan pada uji konkurensi!")
        sys.exit(1)
    print("=" * 70)

    # Save artifact
    out_file = ART / "v3_concurrency_robustness.json"
    summary = {
        "num_requests": len(dataset),
        "sequential_duration_s": seq_time,
        "concurrency_10": {
            "workers": 10,
            "duration_s": c10_time,
            "mismatches": mismatches_10,
            "match_rate": (len(dataset) - mismatches_10) / len(dataset),
        },
        "concurrency_25": {
            "workers": 25,
            "duration_s": c25_time,
            "mismatches": mismatches_25,
            "match_rate": (len(dataset) - mismatches_25) / len(dataset),
        },
    }
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    print(f"Hasil konkurensi disimpan ke: {out_file}")


if __name__ == "__main__":
    main()
