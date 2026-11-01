"""Concurrency robustness test for /sanitize pipeline:
Requirements:
1. Send >=1000 concurrent requests (10 and 25 threads) with different texts from SYNTH-DEV and IndoNLU DEV.
2. Include identical texts sent concurrently to test collision / race-condition immunity.
3. Every concurrent response must be 100% IDENTICAL to sequential baseline (entities, offsets, scores, masked_text).
4. Repeat 3 times.
5. Sweep torch.set_num_threads (1, 2, 4) with 10 and 25 concurrency to select the optimal setting for median/p95 and K7.
"""
from __future__ import annotations

import concurrent.futures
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

import torch
import main as api
from person_dev_experiments import read_jsonl, selected_indonlu_dev


def build_dataset() -> list[dict]:
    synth_prompts = read_jsonl(ART / "synthetic_person_prompts.jsonl")
    indo_records = selected_indonlu_dev()
    
    texts = [r["text"] for r in synth_prompts] + [r["text"] for r in indo_records]
    print(f"Loaded {len(synth_prompts)} SYNTH-DEV and {len(indo_records)} IndoNLU DEV prompts ({len(texts)} unique).")

    # Add 100 duplicated texts interspersed to explicitly test identical texts concurrent access
    dup_pool = texts[:20]  # 20 distinct texts repeated 5 times = 100 duplicates
    extended = list(texts)
    for _ in range(5):
        extended.extend(dup_pool)

    print(f"Total requests in dataset: {len(extended)} (includes {len(dup_pool)*5} identical concurrent samples).")
    return [{"id": i, "text": t} for i, t in enumerate(extended)]


def run_sequential(dataset: list[dict]) -> list[dict]:
    print("\nRunning sequential baseline for all requests...")
    results = []
    t0 = time.perf_counter()
    for item in dataset:
        resp = api.sanitize_prompt(api.PromptRequest(text=item["text"]))
        entities = [
            (e.entity_type, e.start, e.end, round(float(e.score), 4))
            for e in resp.extracted_entities
        ]
        results.append({
            "id": item["id"],
            "masked_text": resp.masked_text,
            "entities": entities,
        })
    elapsed = time.perf_counter() - t0
    print(f"Sequential baseline complete: {len(results)} requests in {elapsed:.2f}s ({elapsed/len(results)*1000:.2f} ms/req)")
    return results


def run_concurrent(dataset: list[dict], num_workers: int) -> tuple[list[dict], list[float]]:
    latencies = []
    results = [None] * len(dataset)

    def worker(item):
        t0 = time.perf_counter()
        resp = api.sanitize_prompt(api.PromptRequest(text=item["text"]))
        lat = (time.perf_counter() - t0) * 1000.0
        entities = [
            (e.entity_type, e.start, e.end, round(float(e.score), 4))
            for e in resp.extracted_entities
        ]
        return item["id"], {
            "id": item["id"],
            "masked_text": resp.masked_text,
            "entities": entities,
        }, lat

    t_start = time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(max_workers=num_workers) as executor:
        futures = [executor.submit(worker, item) for item in dataset]
        for f in concurrent.futures.as_completed(futures):
            item_id, res, lat = f.result()
            results[item_id] = res
            latencies.append(lat)
    total_time = time.perf_counter() - t_start

    print(f"Concurrency {num_workers}: {len(dataset)} requests in {total_time:.2f}s. "
          f"Median: {np.median(latencies):.2f} ms, p95: {np.percentile(latencies, 95):.2f} ms, "
          f"Throughput: {len(dataset)/total_time:.2f} req/s")
    return results, latencies


def verify_equivalence(baseline: list[dict], concurrent_results: list[dict]):
    mismatches = 0
    for b, c in zip(baseline, concurrent_results):
        if b["masked_text"] != c["masked_text"] or b["entities"] != c["entities"]:
            mismatches += 1
            if mismatches <= 5:
                print(f"MISMATCH at ID {b['id']}:")
                print(f"  Baseline entities:   {b['entities']}")
                print(f"  Concurrent entities: {c['entities']}")
    if mismatches > 0:
        raise AssertionError(f"Concurrency test FAILED: {mismatches}/{len(baseline)} mismatches detected!")
    print(f"VERIFIED: 100.00% parity ({len(baseline)}/{len(baseline)} identical). Zero race conditions.")


def main():
    dataset = build_dataset()
    baseline = run_sequential(dataset)

    # 1. Thread sweep on subset of 200 requests to find optimal torch threads for 10 and 25 workers
    sweep_subset = dataset[:200]
    sweep_baseline = baseline[:200]
    print("\n" + "=" * 70)
    print("SWEEPING TORCH THREADS (1, 2, 4) AT CONCURRENCY 10 AND 25")
    print("=" * 70)

    sweep_results = {}
    for threads in [1, 2, 4]:
        torch.set_num_threads(threads)
        sweep_results[threads] = {}
        for c in [10, 25]:
            print(f"\n[Sweep] torch_threads={threads}, concurrency={c}...")
            c_res, lats = run_concurrent(sweep_subset, num_workers=c)
            verify_equivalence(sweep_baseline, c_res)
            sweep_results[threads][c] = {
                "median": float(np.median(lats)),
                "p95": float(np.percentile(lats, 95)),
            }

    print("\n--- Thread Sweep Summary ---")
    for threads, c_dict in sweep_results.items():
        for c, metrics in c_dict.items():
            print(f"Threads={threads}, Concurrency={c:2d} -> Median: {metrics['median']:.2f} ms, p95: {metrics['p95']:.2f} ms")

    # Select best thread setting based on 25 concurrency p95
    best_threads = min(sweep_results.keys(), key=lambda t: sweep_results[t][25]["p95"])
    print(f"\nSelected optimal torch_threads = {best_threads} (lowest p95 under load)")
    torch.set_num_threads(best_threads)

    # 2. Full Concurrency Test (>=1000 requests, 10 and 25 threads, repeated 3 times)
    print("\n" + "=" * 70)
    print(f"FULL CONCURRENCY ROBUSTNESS TEST ({len(dataset)} REQUESTS, 3 REPETITIONS)")
    print("=" * 70)

    full_metrics = {}
    for c in [10, 25]:
        full_metrics[c] = []
        for rep in range(1, 4):
            print(f"\n>>> Running Concurrency {c} - Repetition {rep}/3 (torch_threads={best_threads})...")
            c_res, lats = run_concurrent(dataset, num_workers=c)
            verify_equivalence(baseline, c_res)
            full_metrics[c].append({
                "rep": rep,
                "median": float(np.median(lats)),
                "p95": float(np.percentile(lats, 95)),
                "min": float(np.min(lats)),
                "max": float(np.max(lats)),
            })

    # Save summary artifact
    out_path = ART / "concurrency_test_results.json"
    summary_data = {
        "dataset_size": len(dataset),
        "optimal_torch_threads": best_threads,
        "sweep_results": sweep_results,
        "full_metrics": full_metrics,
    }
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(summary_data, f, indent=2)
    print(f"\nSaved concurrency test results to: {out_path}")


if __name__ == "__main__":
    main()
