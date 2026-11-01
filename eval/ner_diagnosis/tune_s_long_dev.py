"""Experiment script to tune S in {150, 300, 500} on LONG-DEV (50 prompts, seed=42).
Compares:
- Jalur Baru v2
- Jalur Lama (potong 500)
- v3 with S=150
- v3 with S=300
- v3 with S=500
Measures partial/strict recall, precision, fragment leakage, and execution latency.
Strictly zero use of TEST sets.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path
from typing import List, Tuple, Dict, Any

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "eval/ner_diagnosis")]
ART = ROOT / "eval/ner_diagnosis/artifacts"

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

import torch
import main as api
from presidio_analyzer import RecognizerResult
from person_postprocessing import postprocess_person_results
from person_metrics import evaluate
from test_50_long_prompts import build_50_long_prompts, evaluate_new_pipeline, evaluate_old_chunked_pipeline


def split_sentences_preserving_spans(text: str) -> List[Tuple[int, int, str]]:
    """Split text into sentences preserving exact character offsets."""
    if not text:
        return []
    
    # Split on newlines or sentence terminators followed by whitespace
    pattern = re.compile(r'(\n+|[.!?]+\s+)')
    sentences = []
    curr_start = 0
    
    for m in pattern.finditer(text):
        end = m.end()
        s_text = text[curr_start:end]
        if s_text:
            sentences.append((curr_start, end, s_text))
        curr_start = end
        
    if curr_start < len(text):
        s_text = text[curr_start:]
        if s_text:
            sentences.append((curr_start, len(text), s_text))
            
    if not sentences:
        sentences.append((0, len(text), text))
    return sentences


def create_overlapping_segments(text: str, max_segment_size: int) -> List[Tuple[int, int, str]]:
    """Group sentences into segments <= max_segment_size with 1-sentence overlap."""
    sentences = split_sentences_preserving_spans(text)
    if not sentences:
        return [(0, len(text), text)]
    
    if len(sentences) == 1 or len(text) <= max_segment_size:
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
                
        seg_text = text[seg_start:seg_end]
        segments.append((seg_start, seg_end, seg_text))
        
        # Stop if this segment reaches the end of the text
        if j == n - 1 or seg_end >= len(text):
            break
            
        # Overlap by 1 sentence: next segment starts at sentence j if j > i
        if j > i:
            i = j
        else:
            i = j + 1
            
    return segments


def run_ner_on_segments(
    text: str,
    segments: List[Tuple[int, int, str]],
    pipe,
    per_indices,
    org_loc_indices,
    recovery_threshold: float = 0.14
) -> List[RecognizerResult]:
    """Run NER on all segments in a batch, recover P3 ORG/LOC tokens, and map offsets back."""
    if not segments:
        return []
        
    seg_texts = [s[2] for s in segments]
    
    # 1. Run HF pipeline token classification on segments in batch
    pipe_results = pipe(seg_texts, batch_size=len(seg_texts))
    if len(segments) == 1 and isinstance(pipe_results, dict):
        pipe_results = [pipe_results]
        
    candidates = []
    
    for (seg_start, seg_end, seg_txt), seg_preds in zip(segments, pipe_results):
        for ent in seg_preds:
            ent_group = ent.get("entity_group", ent.get("entity", ""))
            if ent_group in ("PER", "PERSON"):
                start_in_orig = seg_start + ent["start"]
                end_in_orig = seg_start + ent["end"]
                score = float(ent["score"])
                candidates.append(
                    RecognizerResult(
                        entity_type="PERSON",
                        start=start_in_orig,
                        end=end_in_orig,
                        score=score,
                    )
                )
                
    # 2. P3: Recover ORG/LOC tokens that have high PER probability
    if recovery_threshold > 0.0 and recovery_threshold < 1.0:
        inputs = pipe.tokenizer(
            seg_texts,
            return_offsets_mapping=True,
            return_tensors="pt",
            truncation=True,
            max_length=512,
            padding=True,
        )
        with torch.no_grad():
            outputs = pipe.model(
                input_ids=inputs["input_ids"],
                attention_mask=inputs["attention_mask"],
            )
            logits_batch = outputs.logits
            probs_batch = torch.softmax(logits_batch, dim=-1)
            per_probs_batch = probs_batch[:, :, per_indices].sum(dim=-1)
            argmax_batch = logits_batch.argmax(dim=-1)
            
        for k, (seg_start, seg_end, seg_txt) in enumerate(segments):
            offsets_k = inputs["offset_mapping"][k].tolist()
            per_p_k = per_probs_batch[k].tolist()
            argmax_k = argmax_batch[k].tolist()
            
            token_map = {}
            for i, (tok_s, tok_e) in enumerate(offsets_k):
                if tok_s == tok_e:
                    continue
                if argmax_k[i] in org_loc_indices:
                    token_map[(tok_s, tok_e)] = per_p_k[i]
                    
            recovered_spans = api._spans_from_token_map(token_map, recovery_threshold)
            for r in recovered_spans:
                candidates.append(
                    RecognizerResult(
                        entity_type="PERSON",
                        start=seg_start + r.start,
                        end=seg_start + r.end,
                        score=r.score,
                    )
                )
                
    return candidates


def deduplicate_overlapping_results(results: List[RecognizerResult]) -> List[RecognizerResult]:
    """Deduplicate overlapping entity spans, keeping the one with higher score / longer span."""
    if not results:
        return []
        
    sorted_res = sorted(results, key=lambda r: (r.start, -(r.end - r.start), -r.score))
    dedup = []
    
    for r in sorted_res:
        if not dedup:
            dedup.append(r)
            continue
            
        prev = dedup[-1]
        # Exact match
        if r.start == prev.start and r.end == prev.end:
            if r.score > prev.score:
                dedup[-1] = r
            continue
            
        # Overlapping span
        if r.start < prev.end:
            # If same entity type, merge or take the wider/higher score
            if r.score > prev.score:
                new_start = min(prev.start, r.start)
                new_end = max(prev.end, r.end)
                dedup[-1] = RecognizerResult(
                    entity_type=r.entity_type,
                    start=new_start,
                    end=new_end,
                    score=r.score,
                )
            else:
                new_start = min(prev.start, r.start)
                new_end = max(prev.end, r.end)
                dedup[-1] = RecognizerResult(
                    entity_type=prev.entity_type,
                    start=new_start,
                    end=new_end,
                    score=prev.score,
                )
        else:
            dedup.append(r)
            
    return dedup


def sanitize_v3(
    text: str,
    max_segment_size: int,
    long_threshold: int = 500,
) -> api.PromptResponse:
    """v3 sanitization: fast path for short prompts, segmented NER for long prompts."""
    # 1. Short prompt path (parity preservation)
    if len(text) <= long_threshold:
        return api.sanitize_prompt(api.PromptRequest(text=text))
        
    # 2. Long prompt path
    pipe, per_indices, org_loc_indices = api._get_hf_pipe_components()
    
    with api._INFERENCE_SEMAPHORE, torch.inference_mode():
        # A. Structured regex recognizers on FULL TEXT
        # Entities: NIK, PHONE, NPWP, ADDRESS, EMAIL
        structured_results = api.analyzer.analyze(
            text=text,
            entities=["ID_NIK", "ID_PHONE", "ID_NPWP", "ID_ADDRESS", "EMAIL_ADDRESS"],
            language=api.LANGUAGE,
            score_threshold=0.0,
        )
        
        # B. Segmented NER on overlapping sentences
        segments = create_overlapping_segments(text, max_segment_size=max_segment_size)
        ner_candidates = run_ner_on_segments(
            text,
            segments,
            pipe,
            per_indices,
            org_loc_indices,
            recovery_threshold=api.PERSON_RECOVERY_THRESHOLD,
        )
        
        # C. Merge structured + NER candidates and deduplicate
        all_candidates = list(structured_results) + ner_candidates
        
    # D. Apply P2/P3 rules and filtering
    analysis_results = postprocess_person_results(
        all_candidates,
        text,
        api.PERSON_SCORE_THRESHOLD,
        merge_adjacent=api.PERSON_MERGE_ADJACENT,
        filter_lexical_mentions=api.PERSON_FILTER_LEXICAL_MENTIONS,
    )
    analysis_results = deduplicate_overlapping_results(analysis_results)
    analysis_results = api._clean_analysis_results(analysis_results, text)
    
    # E. Anonymize
    anonymized_result = api.anonymizer.anonymize(
        text=text,
        analyzer_results=analysis_results,
        operators=api.ANONYMIZER_OPERATORS,
    )
    
    extracted_entities = [
        api.DetectedEntity(
            entity_type=result.entity_type,
            entity_value=text[result.start : result.end],
            start=result.start,
            end=result.end,
            score=round(float(result.score), 4),
        )
        for result in sorted(analysis_results, key=lambda r: (r.start, r.end))
    ]
    
    return api.PromptResponse(
        original_text=text,
        masked_text=anonymized_result.text,
        extracted_entities=extracted_entities,
    )


def evaluate_v3_on_long_dev(dataset: list[dict], max_segment_size: int) -> tuple[dict, float]:
    """Evaluate v3 on LONG-DEV with given S."""
    start_time = time.perf_counter()
    records = []
    
    for item in dataset:
        resp = sanitize_v3(item["text"], max_segment_size=max_segment_size)
        pred_all = [
            {
                "entity_type": e.entity_type,
                "start": e.start,
                "end": e.end,
                "score": e.score,
                "value": item["text"][e.start : e.end],
            }
            for e in resp.extracted_entities
            if e.entity_type == "PERSON"
        ]
        records.append({
            "id": item["id"],
            "text": item["text"],
            "gold_person": item["entities"],
            "pred_all": pred_all,
            "masked_text": resp.masked_text,
        })
        
    elapsed = time.perf_counter() - start_time
    metrics = evaluate(records)
    return metrics, elapsed


def main():
    print("=" * 70)
    print("TUNING S IN {150, 300, 500} ON LONG-DEV (50 PROMPTS, SEED=42)")
    print("=" * 70)
    
    dataset = build_50_long_prompts(seed=42)
    total_gold = sum(len(p["entities"]) for p in dataset)
    print(f"Loaded {len(dataset)} prompts from LONG-DEV ({total_gold} gold PERSON entities).")
    
    results = {}
    
    # 1. Evaluate baseline v2
    print("\n[1] Evaluating Jalur Baru v2 (Single Request, Unchunked)...")
    _, m_v2 = evaluate_new_pipeline(dataset)
    results["v2"] = m_v2
    
    # 2. Evaluate Jalur Lama (potong 500)
    print("\n[2] Evaluating Jalur Lama (Potong 500 Chars)...")
    _, m_old = evaluate_old_chunked_pipeline(dataset)
    results["old_500"] = m_old
    
    # 3. Evaluate v3 with S in {150, 300, 500}
    for S in [150, 300, 500]:
        print(f"\n[3] Evaluating v3 with S={S}...")
        m_s, elapsed = evaluate_v3_on_long_dev(dataset, max_segment_size=S)
        results[f"v3_S{S}"] = m_s
        print(f"  S={S} completed in {elapsed:.2f}s (avg {elapsed/len(dataset)*1000:.1f} ms/prompt)")
        print(f"  Partial Recall: {m_s['partial']['recall']*100:.2f}%")
        print(f"  Strict Recall:  {m_s['strict']['recall']*100:.2f}%")
        print(f"  Partial F1:     {m_s['partial']['f1']*100:.2f}%")
        print(f"  Fragment Leak:  {m_s['fragment_leakage']['leaked']} / {m_s['fragment_leakage']['total']}")
        
    # Summary Table
    print("\n" + "=" * 80)
    print("KOMPARASI EVALUASI LONG-DEV: v2 vs JALUR LAMA vs v3 (S=150, 300, 500)")
    print("=" * 80)
    header = f"{'Konfigurasi':<15} | {'Partial R':<10} | {'Strict R':<10} | {'Partial P':<10} | {'Partial F1':<10} | {'Kebocoran':<12}"
    print(header)
    print("-" * len(header))
    
    for key, name in [
        ("v2", "Jalur v2"),
        ("old_500", "Jalur Lama (500)"),
        ("v3_S150", "v3 (S=150)"),
        ("v3_S300", "v3 (S=300)"),
        ("v3_S500", "v3 (S=500)"),
    ]:
        m = results[key]
        pr = m["partial"]["recall"] * 100
        sr = m["strict"]["recall"] * 100
        pp = m["partial"]["precision"] * 100
        pf = m["partial"]["f1"] * 100
        leak = f"{m['fragment_leakage']['leaked']} / {m['fragment_leakage']['total']}"
        print(f"{name:<15} | {pr:8.2f}%  | {sr:8.2f}%  | {pp:8.2f}%  | {pf:8.2f}%  | {leak:<12}")
        
    # Save results to artifact
    out_path = ART / "long_dev_tuning_s_results.json"
    serializable = {}
    for k, v in results.items():
        serializable[k] = {
            "partial_recall": v["partial"]["recall"],
            "strict_recall": v["strict"]["recall"],
            "partial_precision": v["partial"]["precision"],
            "strict_precision": v["strict"]["precision"],
            "partial_f1": v["partial"]["f1"],
            "strict_f1": v["strict"]["f1"],
            "fragment_leakage": v["fragment_leakage"],
        }
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(serializable, f, indent=2)
    print(f"\nHasil tuning S disimpan ke: {out_path}")


if __name__ == "__main__":
    main()
