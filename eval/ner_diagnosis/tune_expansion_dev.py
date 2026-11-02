"""Exploration and tuning script for PERSON expansion rules (Aturan A and Aturan B) on DEV sets.
Protocol:
- DEV sets ONLY: SYNTH-DEV (500) and IndoNLU DEV (417).
- STRICTLY ZERO TOUCHING of TEST sets (IndoNLU TEST, SYNTH-TEST-1, SYNTH-TEST-2, LONG-TEST).
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]
ART = ROOT / "eval/ner_diagnosis/artifacts"

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

import torch
import main as api
from person_dev_experiments import read_jsonl, selected_indonlu_dev
from person_metrics import evaluate
from person_postprocessing import (
    TITLE_WORDS,
    PRONOUN_WORDS,
    COMMON_WORDS,
    _clean_token,
    postprocess_person_results,
)

STOPWORDS_EXTRA = {
    "dan", "atau", "tetapi", "namun", "juga", "di", "ke", "dari", "pada", "dengan",
    "untuk", "yang", "dalam", "atas", "oleh", "tentang", "kepada", "karena", "jika",
    "bila", "kalau", "agar", "supaya", "hingga", "sampai", "setelah", "sebelum",
    "saat", "ketika", "sambil", "lalu", "kemudian", "bahwa", "seperti", "sebagai",
    "antara", "serta", "tanpa", "terhadap", "bagi", "menurut", "maupun", "bahkan",
    "adalah", "ialah", "merupakan", "yaitu", "yakni", "ini", "itu", "tersebut",
    "bukan", "tidak", "belum", "sudah", "telah", "sedang", "akan", "masih",
    "dapat", "bisa", "harus", "mesti", "wajib", "boleh", "mungkin", "paling",
    "sangat", "amat", "lebih", "kurang", "begitu", "hanya", "saja", "pun",
    "pula", "lagi", "pernah", "selalu", "sering", "kadang", "biasa", "ada",
}

ALL_EXCLUDED_WORDS = TITLE_WORDS | PRONOUN_WORDS | COMMON_WORDS | STOPWORDS_EXTRA


# --------------------------------------------------------------------------
# Rule A1: Expand span to complete word boundaries (letters, apostrophe, hyphens)
# --------------------------------------------------------------------------
def expand_to_word_boundary(text: str, start: int, end: int) -> tuple[int, int]:
    """Expand span [start, end] to word boundaries if cut mid-word."""
    n = len(text)
    # Expand leftwards
    while start > 0 and (text[start - 1].isalpha() or (text[start - 1] in "'-" and start > 1 and text[start - 2].isalpha())):
        start -= 1
    # Strip any leading apostrophe/hyphen
    while start < end and text[start] in "'-":
        start += 1

    # Expand rightwards
    while end < n and (text[end].isalpha() or (text[end] in "'-" and end + 1 < n and text[end + 1].isalpha())):
        end += 1
    # Strip any trailing apostrophe/hyphen
    while end > start and text[end - 1] in "'-":
        end -= 1

    return start, end


# --------------------------------------------------------------------------
# Helper to extract token-level PER probability from cached request chunks
# --------------------------------------------------------------------------
def get_span_per_prob(start: int, end: int, text: str) -> float:
    """Return max PER probability for characters overlapping [start, end]."""
    cache = getattr(api._REQUEST_STATE, "cache", None)
    pipe, per_indices, _ = api._get_hf_pipe_components()
    if not cache or not per_indices or not cache.chunks:
        return 0.0

    max_p = 0.0
    for chunk in cache.chunks:
        logits = chunk.logits[0] if chunk.logits.dim() == 3 else chunk.logits
        probs = torch.softmax(logits, dim=-1)
        per_probs = probs[:, per_indices].sum(dim=-1).tolist()
        for i, (tok_s, tok_e) in enumerate(chunk.offsets):
            if tok_s == tok_e:
                continue
            # Overlap check
            if max(start, tok_s) < min(end, tok_e):
                max_p = max(max_p, per_probs[i])
    return max_p


# --------------------------------------------------------------------------
# Rule A2: Expand to adjacent capitalized tokens if PER prob >= tau_expand
# --------------------------------------------------------------------------
def expand_adjacent_capitalized(
    text: str,
    start: int,
    end: int,
    tau_expand: float,
) -> tuple[int, int]:
    """Expand span [start, end] to adjacent capitalized tokens if PER prob >= tau_expand."""
    if tau_expand >= 1.0:
        return start, end

    # 1. Expand rightward: single space followed by capitalized word
    while True:
        m = re.match(r"^ +([A-Z][a-z\u00C0-\u024F\'-]+)", text[end:])
        if not m:
            break
        cand_word = m.group(1).rstrip(".,;:!?")
        if _clean_token(cand_word).lower() in ALL_EXCLUDED_WORDS:
            break
        cand_start = end + m.start(1)
        cand_end = cand_start + len(cand_word)
        cand_prob = get_span_per_prob(cand_start, cand_end, text)
        if cand_prob >= tau_expand:
            end = cand_end
        else:
            break

    # 2. Expand leftward: single space preceded by capitalized word (not at sentence start)
    while True:
        prefix = text[:start]
        m = re.search(r"([A-Z][a-z\u00C0-\u024F\'-]+) +$", prefix)
        if not m:
            break
        cand_word = m.group(1)
        if _clean_token(cand_word).lower() in ALL_EXCLUDED_WORDS:
            break
        cand_start = m.start(1)
        cand_end = m.end(1)
        # Check if cand_start is beginning of sentence
        pre_cand = text[:cand_start].rstrip()
        if not pre_cand or pre_cand[-1] in ".!?\n":
            # Sentence start: risky for False Positives
            break
        cand_prob = get_span_per_prob(cand_start, cand_end, text)
        if cand_prob >= tau_expand:
            start = cand_start
        else:
            break

    return start, end


# --------------------------------------------------------------------------
# Rule B: Context trigger recognizer
# --------------------------------------------------------------------------
# Context patterns preceding names:
CONTEXT_TRIGGERS = [
    re.compile(r"\b(?:nama\s+saya|atas\s+nama|a\.n\.|bernama|kepada\s+yth\.?|yth\.?)\s+", re.IGNORECASE),
    re.compile(r"\b(?:sdr\.?|sdri\.?|saudara|saudari|bapak|ibu|pak|bu|tuan|nyonya|nona)\s+", re.IGNORECASE),
    re.compile(r"\b(?:identitas(?:\s+(?:sdr\.?|sdri\.?|bapak|ibu|pak|bu))?)\s+", re.IGNORECASE),
]

def find_context_candidates(
    text: str,
    existing_spans: list[tuple[int, int]],
    tau_ctx: float,
) -> list[api.RecognizerResult]:
    """Find 1-3 capitalized tokens following a context trigger with PER prob >= tau_ctx."""
    if tau_ctx >= 0.50:
        return []

    results = []
    for pattern in CONTEXT_TRIGGERS:
        for m in pattern.finditer(text):
            trigger_end = m.end()
            # Look ahead for up to 3 capitalized words
            tail = text[trigger_end:]
            word_matches = list(re.finditer(r"\b([A-Z][a-z\u00C0-\u024F\'-]+)\b", tail))
            if not word_matches:
                continue

            # Group contiguous words separated only by single spaces
            cand_tokens = []
            expected_start = 0
            for wm in word_matches:
                if wm.start() != expected_start:
                    break
                word = wm.group(1)
                if _clean_token(word).lower() in ALL_EXCLUDED_WORDS:
                    break
                cand_tokens.append(wm)
                expected_start = wm.end() + 1
                if expected_start < len(tail) and tail[wm.end()] != " ":
                    break
                if len(cand_tokens) >= 3:
                    break

            if not cand_tokens:
                continue

            cand_start = trigger_end + cand_tokens[0].start()
            cand_end = trigger_end + cand_tokens[-1].end()

            # Check if already covered by an existing span
            if any(s <= cand_start and cand_end <= e for s, e in existing_spans):
                continue

            # Check model PER probability
            cand_prob = get_span_per_prob(cand_start, cand_end, text)
            if cand_prob >= tau_ctx:
                results.append(
                    api.RecognizerResult(
                        entity_type="PERSON",
                        start=cand_start,
                        end=cand_end,
                        score=max(cand_prob, 0.50),  # Passes threshold
                    )
                )

    return results


def run_pipeline_with_rules(
    request_text: str,
    apply_a: bool,
    apply_b: bool,
    tau_expand: float = 0.25,
    tau_ctx: float = 0.25,
) -> list[api.RecognizerResult]:
    """Run detection and apply Rule A and/or Rule B during postprocessing."""
    # Run standard analyzer & recovery
    _REQUEST_STATE = api._REQUEST_STATE
    _REQUEST_STATE.active_text = request_text
    _REQUEST_STATE.collected_chunks = []
    _REQUEST_STATE.cache = None

    try:
        with torch.inference_mode():
            raw_results = api.analyzer.analyze(
                text=request_text,
                entities=api.ENTITY_TYPES,
                language=api.LANGUAGE,
                score_threshold=0.0,
            )
            collected = getattr(_REQUEST_STATE, "collected_chunks", [])
            _REQUEST_STATE.cache = api.RequestPipelineCache(
                sentence=request_text,
                chunks=tuple(collected),
            )
            if api.PERSON_RECOVERY_THRESHOLD > 0.0:
                recovered = api._recover_org_loc_candidates(request_text, api.PERSON_RECOVERY_THRESHOLD)
                if recovered:
                    raw_results = list(raw_results) + recovered

        # Apply Rule B (Context triggers) BEFORE initial postprocessing or during
        existing_spans = [(r.start, r.end) for r in raw_results if r.entity_type == "PERSON"]
        if apply_b:
            b_results = find_context_candidates(request_text, existing_spans, tau_ctx)
            if b_results:
                raw_results = list(raw_results) + b_results

        # Initial postprocessing (threshold 0.5, merge adjacent)
        post_results = postprocess_person_results(
            raw_results,
            request_text,
            api.PERSON_SCORE_THRESHOLD,
            merge_adjacent=api.PERSON_MERGE_ADJACENT,
            filter_lexical_mentions=api.PERSON_FILTER_LEXICAL_MENTIONS,
        )

        # Apply Rule A (Word boundary & adjacent expansion)
        if apply_a:
            expanded_results = []
            for r in post_results:
                if r.entity_type == "PERSON":
                    # A1: Word boundary
                    s, e = expand_to_word_boundary(request_text, r.start, r.end)
                    # A2: Adjacent capitalized
                    s, e = expand_adjacent_capitalized(request_text, s, e, tau_expand)
                    expanded_results.append(
                        api.RecognizerResult(
                            entity_type="PERSON",
                            start=s,
                            end=e,
                            score=r.score,
                        )
                    )
                else:
                    expanded_results.append(r)
            # Re-run postprocess to handle merges and cleanup
            post_results = postprocess_person_results(
                expanded_results,
                request_text,
                api.PERSON_SCORE_THRESHOLD,
                merge_adjacent=True,
                filter_lexical_mentions=True,
            )

        clean_results = api._clean_analysis_results(post_results, request_text)
        return clean_results
    finally:
        _REQUEST_STATE.active_text = None
        _REQUEST_STATE.collected_chunks = None
        _REQUEST_STATE.cache = None


def evaluate_dev_config(apply_a: bool, apply_b: bool, tau_expand: float, tau_ctx: float, synth_prompts, indo_prompts):
    # 1. SYNTH-DEV
    synth_records = []
    for r in synth_prompts:
        results = run_pipeline_with_rules(r["text"], apply_a, apply_b, tau_expand, tau_ctx)
        preds = [
            {"entity_type": e.entity_type, "start": e.start, "end": e.end, "score": e.score, "value": r["text"][e.start:e.end]}
            for e in results if e.entity_type == "PERSON"
        ]
        synth_records.append(dict(r, pred_all=preds))

    s_metrics = evaluate(synth_records)

    # 80 Unambiguous controls check
    safe_generic_fp = sum(bool(r["pred_all"]) for r in synth_records if r.get("control_subtype") == "safe_generic")
    non_person_fp = sum(bool(r["pred_all"]) for r in synth_records if r.get("control_subtype") == "non_person_entity")
    unambig_fp = safe_generic_fp + non_person_fp

    # 2. IndoNLU DEV
    indo_records = []
    for r in indo_prompts:
        results = run_pipeline_with_rules(r["text"], apply_a, apply_b, tau_expand, tau_ctx)
        preds = [
            {"entity_type": e.entity_type, "start": e.start, "end": e.end, "score": e.score, "value": r["text"][e.start:e.end]}
            for e in results if e.entity_type == "PERSON"
        ]
        indo_records.append(dict(r, pred_all=preds))

    i_metrics = evaluate(indo_records)

    return {
        "apply_a": apply_a,
        "apply_b": apply_b,
        "tau_expand": tau_expand,
        "tau_ctx": tau_ctx,
        "synth_dev": {
            "strict_f1": s_metrics["strict"]["f1"] * 100,
            "partial_recall": s_metrics["partial"]["recall"] * 100,
            "partial_precision": s_metrics["partial"]["precision"] * 100,
            "partial_f1": s_metrics["partial"]["f1"] * 100,
            "k1_leak_rate": s_metrics["fragment_leakage"]["rate"] * 100,
            "k1_leaked_count": s_metrics["fragment_leakage"]["leaked"],
            "unambig_controls_fp": unambig_fp,
        },
        "indo_dev": {
            "strict_f1": i_metrics["strict"]["f1"] * 100,
            "partial_recall": i_metrics["partial"]["recall"] * 100,
            "partial_precision": i_metrics["partial"]["precision"] * 100,
            "partial_f1": i_metrics["partial"]["f1"] * 100,
        },
    }


def main():
    print("Loading DEV datasets...")
    synth_prompts = read_jsonl(ART / "synthetic_person_prompts.jsonl")
    indo_prompts = selected_indonlu_dev()

    # Baseline check (A=False, B=False)
    print("\nEvaluating Baseline (v6)...")
    base = evaluate_dev_config(False, False, 1.0, 1.0, synth_prompts, indo_prompts)
    print(f"Baseline SYNTH-DEV K1: {base['synth_dev']['k1_leak_rate']:.2f}% ({base['synth_dev']['k1_leaked_count']}/508)")
    print(f"Baseline Partial Recall: {base['synth_dev']['partial_recall']:.2f}%, Precision: {base['synth_dev']['partial_precision']:.2f}%")
    print(f"Baseline IndoNLU Strict F1: {base['indo_dev']['strict_f1']:.2f}%")
    print(f"Baseline Controls FP: {base['synth_dev']['unambig_controls_fp']}/80")

    # Grid search configs:
    # 1. Aturan A1 saja (tau_expand = 1.0 means only word boundary expansion)
    configs = [
        ("A_boundary_only", True, False, 1.0, 1.0),
        ("A_expand_0.35", True, False, 0.35, 1.0),
        ("A_expand_0.25", True, False, 0.25, 1.0),
        ("A_expand_0.15", True, False, 0.15, 1.0),
        ("B_ctx_0.35", False, True, 1.0, 0.35),
        ("B_ctx_0.25", False, True, 1.0, 0.25),
        ("B_ctx_0.15", False, True, 1.0, 0.15),
        ("AB_comb_0.25_0.25", True, True, 0.25, 0.25),
        ("AB_comb_0.20_0.20", True, True, 0.20, 0.20),
        ("AB_comb_0.15_0.15", True, True, 0.15, 0.15),
    ]

    results = {"baseline": base, "grid": {}}
    for name, apply_a, apply_b, tau_exp, tau_c in configs:
        print(f"\nEvaluating {name} (A={apply_a}, B={apply_b}, tau_exp={tau_exp}, tau_ctx={tau_c})...")
        res = evaluate_dev_config(apply_a, apply_b, tau_exp, tau_c, synth_prompts, indo_prompts)
        results["grid"][name] = res
        s = res["synth_dev"]
        i = res["indo_dev"]
        k1_drop = base["synth_dev"]["k1_leak_rate"] - s["k1_leak_rate"]
        prec_drop = base["synth_dev"]["partial_precision"] - s["partial_precision"]
        rec_diff = s["partial_recall"] - base["synth_dev"]["partial_recall"]
        indo_f1_diff = i["strict_f1"] - base["indo_dev"]["strict_f1"]
        print(f"  K1 Leak:    {s['k1_leak_rate']:.2f}% ({s['k1_leaked_count']}/508) [Drop: {k1_drop:+.2f} pp, Need >= 8.0]")
        print(f"  Recall P:   {s['partial_recall']:.2f}% [Diff: {rec_diff:+.2f} pp, Need >= 0.0]")
        print(f"  Prec P:     {s['partial_precision']:.2f}% [Drop: {prec_drop:.2f} pp, Need <= 1.5]")
        print(f"  Indo Strict:{i['strict_f1']:.2f}% [vs 87.18: {i['strict_f1']-87.18:+.2f} pp, Need >= -1.0]")
        print(f"  Controls FP:{s['unambig_controls_fp']}/80 [Need <= 2]")

    out_file = ART / "dev_tuning_grid_results.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    print(f"\nAll results saved to {out_file}")


if __name__ == "__main__":
    main()
