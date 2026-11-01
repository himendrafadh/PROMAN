"""Review impact of reducing segment overlap on LONG-DEV recall and latency."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import time
import statistics
import numpy as np
import torch
import onnxruntime as ort

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "eval/ner_diagnosis")]
ART = ROOT / "eval/ner_diagnosis/artifacts"
ONNX_PATH = ART / "onnx_models/bert_ner_fp32.onnx"

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

import main as api
from prompt_segmentation import split_sentences_preserving_spans, deduplicate_overlapping_results
from person_postprocessing import postprocess_person_results
from person_metrics import evaluate
from test_50_long_prompts import build_50_long_prompts
from presidio_analyzer import RecognizerResult

# Setup ONNX in pipeline
from test_onnx_pipeline_integration import setup_onnx_pipeline
setup_onnx_pipeline(intra_op_threads=8)

def create_segments_no_overlap(text: str, max_segment_size: int = 500):
    sentences = split_sentences_preserving_spans(text)
    if not sentences or len(sentences) == 1 or len(text) <= max_segment_size:
        return [(0, len(text), text)]
    segments = []
    i = 0
    n = len(sentences)
    while i < n:
        seg_start = sentences[i][0]
        seg_end = sentences[i][1]
        j = i
        while j + 1 < n:
            next_end = sentences[j + 1][1]
            if (next_end - seg_start) <= max_segment_size:
                seg_end = next_end
                j += 1
            else:
                break
        segments.append((seg_start, seg_end, text[seg_start:seg_end]))
        i = j + 1
    return segments


def run_eval_with_segmenter(dataset: list[dict], seg_func) -> dict:
    pipe, per_indices, org_loc_indices = api._get_hf_pipe_components()
    records = []
    total_segments = 0

    for item in dataset:
        text = item["text"]
        api._REQUEST_STATE.active_text = text
        api._REQUEST_STATE.collected_chunks = []
        api._REQUEST_STATE.cache = None

        segments = seg_func(text, max_segment_size=500)
        total_segments += len(segments)

        if len(segments) <= 1:
            resp = api.sanitize_prompt(api.PromptRequest(text=text))
            pred_all = [
                {"entity_type": e.entity_type, "start": e.start, "end": e.end, "score": e.score, "value": text[e.start:e.end]}
                for e in resp.extracted_entities if e.entity_type == "PERSON"
            ]
        else:
            # Structured
            structured = []
            for r in api._STRUCTURED_RECOGNIZERS:
                structured.extend(r.analyze(text=text, entities=api.STRUCTURED_ENTITIES))

            # Batched NER
            seg_texts = [s[2] for s in segments]
            with torch.inference_mode():
                seg_preds = pipe(seg_texts, batch_size=len(seg_texts))
                if isinstance(seg_preds, dict):
                    seg_preds = [seg_preds]

            candidates = list(structured)
            for (s_start, s_end, s_txt), p_list in zip(segments, seg_preds):
                if isinstance(p_list, dict):
                    p_list = [p_list]
                for ent in p_list:
                    grp = ent.get("entity_group", ent.get("entity", ""))
                    if grp in ("PER", "PERSON"):
                        candidates.append(
                            RecognizerResult(
                                entity_type="PERSON",
                                start=s_start + ent["start"],
                                end=s_start + ent["end"],
                                score=float(ent["score"]),
                            )
                        )

            # P3 recovery
            collected = getattr(api._REQUEST_STATE, "collected_chunks", [])
            if api.PERSON_RECOVERY_THRESHOLD > 0.0 and len(collected) == len(segments):
                for k, (s_start, s_end, s_txt) in enumerate(segments):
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
                            RecognizerResult(
                                entity_type="PERSON",
                                start=s_start + r.start,
                                end=s_start + r.end,
                                score=r.score,
                            )
                        )

            results = postprocess_person_results(
                candidates, text, api.PERSON_SCORE_THRESHOLD,
                merge_adjacent=api.PERSON_MERGE_ADJACENT,
                filter_lexical_mentions=api.PERSON_FILTER_LEXICAL_MENTIONS,
            )
            results = deduplicate_overlapping_results(results)
            results = api._clean_analysis_results(results, text)

            pred_all = [
                {"entity_type": e.entity_type, "start": e.start, "end": e.end, "score": e.score, "value": text[e.start:e.end]}
                for e in results if e.entity_type == "PERSON"
            ]

        records.append({
            "id": item["id"],
            "text": text,
            "gold_person": item["entities"],
            "pred_all": pred_all,
        })

    m = evaluate(records)
    return {
        "metrics": m,
        "total_segments": total_segments,
        "avg_segments": total_segments / len(dataset),
    }


def measure_latencies_for_seg(seg_func, lengths=[1000, 2000, 3500], n=50):
    from measure_v3_latency import build_prompt_of_length
    res = {}
    pipe, per_indices, org_loc_indices = api._get_hf_pipe_components()

    for l in lengths:
        p_txt = build_prompt_of_length(l)
        # Warm-up
        for _ in range(5):
            segs = seg_func(p_txt, max_segment_size=500)
            _ = pipe([s[2] for s in segs], batch_size=len(segs))

        times = []
        for _ in range(n):
            t0 = time.perf_counter()
            segs = seg_func(p_txt, max_segment_size=500)
            _ = pipe([s[2] for s in segs], batch_size=len(segs))
            times.append((time.perf_counter() - t0) * 1000.0)

        res[l] = {
            "median": statistics.median(times),
            "p95": float(np.percentile(times, 95)),
            "num_segments": len(seg_func(p_txt, max_segment_size=500)),
        }
    return res


def main():
    print("=" * 70)
    print("TINJAUAN TUMPANG TINDIH SEGMEN: 1-SENTENCE OVERLAP VS NO OVERLAP")
    print("=" * 70)

    dataset_dev = build_50_long_prompts(seed=42)

    # 1. 1-Sentence Overlap (Current Baseline v3)
    print("\nEvaluating 1-Sentence Overlap on LONG-DEV...")
    res_1sent = run_eval_with_segmenter(dataset_dev, api.create_overlapping_segments)
    lat_1sent = measure_latencies_for_seg(api.create_overlapping_segments)

    # 2. No Overlap (0 sentence overlap)
    print("\nEvaluating No Overlap (0 sentence overlap) on LONG-DEV...")
    res_no = run_eval_with_segmenter(dataset_dev, create_segments_no_overlap)
    lat_no = measure_latencies_for_seg(create_segments_no_overlap)

    print("\n" + "=" * 70)
    print("HASIL PERBANDINGAN TUMPANG TINDIH:")
    print("=" * 70)
    print(f"{'Metrik':<30} | {'1-Sentence Overlap':<20} | {'No Overlap (0 overlap)':<22}")
    print("-" * 76)
    print(f"{'Total Segmen (50 prompt)':<30} | {res_1sent['total_segments']:<20} | {res_no['total_segments']:<22}")
    print(f"{'Rata-rata Segmen/Prompt':<30} | {res_1sent['avg_segments']:<20.2f} | {res_no['avg_segments']:<22.2f}")
    
    m1 = res_1sent["metrics"]
    m0 = res_no["metrics"]
    print(f"{'Partial Recall':<30} | {m1['partial']['recall']*100:<20.2f}% | {m0['partial']['recall']*100:<22.2f}%")
    print(f"{'Strict Recall':<30} | {m1['strict']['recall']*100:<20.2f}% | {m0['strict']['recall']*100:<22.2f}%")
    print(f"{'Partial Precision':<30} | {m1['partial']['precision']*100:<20.2f}% | {m0['partial']['precision']*100:<22.2f}%")
    print(f"{'Partial F1':<30} | {m1['partial']['f1']*100:<20.2f}% | {m0['partial']['f1']*100:<22.2f}%")
    print(f"{'Kebocoran Fragmen':<30} | {m1['fragment_leakage']['leaked']}/{m1['fragment_leakage']['total']} ({m1['fragment_leakage']['rate']*100:.2f}%)   | {m0['fragment_leakage']['leaked']}/{m0['fragment_leakage']['total']} ({m0['fragment_leakage']['rate']*100:.2f}%)")

    print("\nPerbandingan Latensi Forward Pass (ms):")
    print(f"{'Panjang':<15} | {'1-Sent Median':<14} | {'1-Sent p95':<12} | {'No-Over Median':<15} | {'No-Over p95':<12}")
    print("-" * 72)
    for l in [1000, 2000, 3500]:
        r1 = lat_1sent[l]
        r0 = lat_no[l]
        print(f"{l} chars".ljust(15) + f" | {r1['median']:<14.2f} | {r1['p95']:<12.2f} | {r0['median']:<15.2f} | {r0['p95']:<12.2f}")

    # Save to artifact
    out_file = ART / "segment_overlap_review.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump({
            "1_sentence_overlap": {"eval": res_1sent, "latency": lat_1sent},
            "no_overlap": {"eval": res_no, "latency": lat_no},
        }, f, indent=2)
    print(f"\nHasil perbandingan tumpang tindih disimpan ke: {out_file}")

if __name__ == "__main__":
    main()
