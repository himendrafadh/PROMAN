"""Compare 1000-char latency harnesses (review_segment_overlap vs measure_v4_latency) consecutively."""
from __future__ import annotations

import json
import os
from pathlib import Path
import statistics
import sys
import time
import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "eval/ner_diagnosis")]
ART = ROOT / "eval/ner_diagnosis/artifacts"

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ["INFERENCE_BACKEND"] = "onnx"

import main as api
from measure_v4_latency import build_prompt_of_length

def run_harness_comparison(n: int = 100, warmup: int = 10):
    text_1000 = build_prompt_of_length(1000)
    print(f"Target text length: {len(text_1000)} characters.")

    pipe, per_indices, org_loc_indices = api._get_hf_pipe_components()

    # =========================================================================
    # HARNESS A: review_segment_overlap style (Raw Segments + Batched Pipe Only)
    # =========================================================================
    print(f"\n[Harness A] Raw Segmentation + Pipe only (warmup={warmup}, n={n})...")
    # Warmup
    for _ in range(warmup):
        segs = api.create_overlapping_segments(text_1000, max_segment_size=500)
        _ = pipe([s[2] for s in segs], batch_size=len(segs))

    times_a = []
    for _ in range(n):
        t0 = time.perf_counter()
        segs = api.create_overlapping_segments(text_1000, max_segment_size=500)
        _ = pipe([s[2] for s in segs], batch_size=len(segs))
        times_a.append((time.perf_counter() - t0) * 1000.0)

    # =========================================================================
    # HARNESS B: measure_v4_latency style (Full sanitize_prompt End-to-End)
    # =========================================================================
    print(f"[Harness B] Full sanitize_prompt end-to-end (warmup={warmup}, n={n})...")
    req = api.PromptRequest(text=text_1000)
    # Warmup
    for _ in range(warmup):
        _ = api.sanitize_prompt(req)

    times_b = []
    for _ in range(n):
        t0 = time.perf_counter()
        resp = api.sanitize_prompt(req)
        times_b.append((time.perf_counter() - t0) * 1000.0)

    # =========================================================================
    # DETAILED STAGE-BY-STAGE BREAKDOWN
    # =========================================================================
    print(f"[Breakdown] Profiling individual pipeline stages (n={n})...")
    times_seg = []
    times_regex = []
    times_pipe = []
    times_p3 = []
    times_p2_dedup = []
    times_anonymize = []

    for _ in range(n):
        # 1. Segmentation
        t0 = time.perf_counter()
        segs = api.create_overlapping_segments(text_1000, max_segment_size=500)
        times_seg.append((time.perf_counter() - t0) * 1000.0)

        # 2. Structured regex
        t0 = time.perf_counter()
        structured_results = []
        for r in api._STRUCTURED_RECOGNIZERS:
            structured_results.extend(r.analyze(text=text_1000, entities=api.STRUCTURED_ENTITIES))
        times_regex.append((time.perf_counter() - t0) * 1000.0)

        # 3. Batched NER pipe
        api._REQUEST_STATE.active_text = text_1000
        api._REQUEST_STATE.collected_chunks = []
        api._REQUEST_STATE.cache = None
        seg_texts = [s[2] for s in segs]
        t0 = time.perf_counter()
        seg_preds = pipe(seg_texts, batch_size=len(seg_texts))
        if isinstance(seg_preds, dict):
            seg_preds = [seg_preds]
        times_pipe.append((time.perf_counter() - t0) * 1000.0)

        # Extract candidates
        candidates = list(structured_results)
        for (seg_start, seg_end, seg_txt), p_list in zip(segs, seg_preds):
            if isinstance(p_list, dict):
                p_list = [p_list]
            for ent in p_list:
                grp = ent.get("entity_group", ent.get("entity", ""))
                if grp in ("PER", "PERSON"):
                    candidates.append(
                        api.RecognizerResult(
                            entity_type="PERSON",
                            start=seg_start + ent["start"],
                            end=seg_start + ent["end"],
                            score=float(ent["score"]),
                        )
                    )

        # 4. P3 recovery
        t0 = time.perf_counter()
        collected = getattr(api._REQUEST_STATE, "collected_chunks", [])
        if api.PERSON_RECOVERY_THRESHOLD > 0.0 and len(collected) == len(segs):
            for k, (seg_start, seg_end, seg_txt) in enumerate(segs):
                chunk = collected[k]
                logits = chunk.logits[0] if chunk.logits.dim() == 3 else chunk.logits
                probs = torch.softmax(logits, dim=-1)
                per_probs = probs[:, per_indices].sum(dim=-1).tolist()
                argmax_indices = logits.argmax(dim=-1).tolist()
                token_map = {}
                for i, (tok_s, tok_e) in enumerate(chunk.offsets):
                    if tok_s == tok_e:
                        continue
                    if argmax_indices[i] in org_loc_indices:
                        token_map[(tok_s, tok_e)] = per_probs[i]
                recovered = api._spans_from_token_map(token_map, api.PERSON_RECOVERY_THRESHOLD)
                for r in recovered:
                    candidates.append(
                        api.RecognizerResult(
                            entity_type="PERSON",
                            start=seg_start + r.start,
                            end=seg_start + r.end,
                            score=r.score,
                        )
                    )
        times_p3.append((time.perf_counter() - t0) * 1000.0)

        # 5. P2 postprocessing & deduplication
        t0 = time.perf_counter()
        analysis_results = api.postprocess_person_results(
            candidates,
            text_1000,
            api.PERSON_SCORE_THRESHOLD,
            merge_adjacent=api.PERSON_MERGE_ADJACENT,
            filter_lexical_mentions=api.PERSON_FILTER_LEXICAL_MENTIONS,
        )
        analysis_results = api.deduplicate_overlapping_results(analysis_results)
        analysis_results = api._clean_analysis_results(analysis_results, text_1000)
        times_p2_dedup.append((time.perf_counter() - t0) * 1000.0)

        # 6. Presidio Anonymizer
        t0 = time.perf_counter()
        anonymized = api.anonymizer.anonymize(
            text=text_1000,
            analyzer_results=analysis_results,
            operators=api.ANONYMIZER_OPERATORS,
        )
        times_anonymize.append((time.perf_counter() - t0) * 1000.0)

    med_a = statistics.median(times_a)
    p95_a = float(np.percentile(times_a, 95))
    med_b = statistics.median(times_b)
    p95_b = float(np.percentile(times_b, 95))

    delta_med = med_b - med_a

    print("\n" + "=" * 70)
    print("HASIL PENGUKURAN BERURUTAN DALAM SATU SESI (1000 KARAKTER):")
    print("=" * 70)
    print(f"Harness A (Raw Segments + Pipe Only) : Median = {med_a:6.2f} ms | p95 = {p95_a:6.2f} ms")
    print(f"Harness B (Full sanitize_prompt E2E) : Median = {med_b:6.2f} ms | p95 = {p95_b:6.2f} ms")
    print(f"Selisih Delta (E2E Overhead)        : {delta_med:+6.2f} ms")
    print("-" * 70)
    print("Rincian Kontribusi Tahapan Tambahan pada E2E (Median):")
    print(f"  1. Segmentasi Kalimat (Overlapping) : {statistics.median(times_seg):5.2f} ms")
    print(f"  2. Regex Entitas Terstruktur (Full)  : {statistics.median(times_regex):5.2f} ms")
    print(f"  3. Batched NER ONNX Forward Pass    : {statistics.median(times_pipe):5.2f} ms")
    print(f"  4. P3 Token Recovery                : {statistics.median(times_p3):5.2f} ms")
    print(f"  5. P2 Rules, Dedup & Cleaning       : {statistics.median(times_p2_dedup):5.2f} ms")
    print(f"  6. Presidio Anonymizer Engine       : {statistics.median(times_anonymize):5.2f} ms")
    sum_stages = (
        statistics.median(times_seg)
        + statistics.median(times_regex)
        + statistics.median(times_pipe)
        + statistics.median(times_p3)
        + statistics.median(times_p2_dedup)
        + statistics.median(times_anonymize)
    )
    print(f"  Total Akumulasi Semua Tahapan       : {sum_stages:5.2f} ms")
    print("=" * 70)

    out_file = ART / "harness_1000_comparison.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump({
            "harness_a_pipe_only": {"median_ms": round(med_a, 2), "p95_ms": round(p95_a, 2)},
            "harness_b_full_e2e": {"median_ms": round(med_b, 2), "p95_ms": round(p95_b, 2)},
            "delta_ms": round(delta_med, 2),
            "stages_breakdown_ms": {
                "segmentation": round(statistics.median(times_seg), 2),
                "structured_regex": round(statistics.median(times_regex), 2),
                "batched_pipe": round(statistics.median(times_pipe), 2),
                "p3_recovery": round(statistics.median(times_p3), 2),
                "p2_dedup_clean": round(statistics.median(times_p2_dedup), 2),
                "anonymizer": round(statistics.median(times_anonymize), 2),
            }
        }, f, indent=2)
    print(f"Data disimpan ke: {out_file}")

if __name__ == "__main__":
    run_harness_comparison()
