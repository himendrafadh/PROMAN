"""Fast vectorized/cached tuning script for PERSON expansion rules on DEV sets.
Protocol:
- Extracts BERT token PER probability maps and raw analysis results ONCE for DEV sets.
- Sweeps parameter grid (tau_expand, tau_ctx, Rule A, Rule B) in pure Python in seconds.
- DEV sets ONLY: SYNTH-DEV (500) and IndoNLU DEV (417).
- STRICTLY ZERO ACCESS TO TEST SETS.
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


def lookup_span_per_prob(start: int, end: int, token_per_map: list[tuple[int, int, float]]) -> float:
    """Return max PER probability among tokens overlapping [start, end]."""
    max_p = 0.0
    for tok_s, tok_e, p in token_per_map:
        if max(start, tok_s) < min(end, tok_e):
            if p > max_p:
                max_p = p
    return max_p


# --------------------------------------------------------------------------
# Rule A2: Expand to adjacent capitalized tokens if PER prob >= tau_expand
# --------------------------------------------------------------------------
def expand_adjacent_capitalized(
    text: str,
    start: int,
    end: int,
    tau_expand: float,
    token_per_map: list[tuple[int, int, float]],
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
        cand_prob = lookup_span_per_prob(cand_start, cand_end, token_per_map)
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
        pre_cand = text[:cand_start].rstrip()
        if not pre_cand or pre_cand[-1] in ".!?\n":
            break
        cand_prob = lookup_span_per_prob(cand_start, cand_end, token_per_map)
        if cand_prob >= tau_expand:
            start = cand_start
        else:
            break

    return start, end


# --------------------------------------------------------------------------
# Rule B: Context trigger recognizer
# --------------------------------------------------------------------------
CONTEXT_TRIGGERS = [
    re.compile(r"\b(?:nama\s+saya|atas\s+nama|a\.n\.|bernama|kepada\s+yth\.?|yth\.?)\s+", re.IGNORECASE),
    re.compile(r"\b(?:sdr\.?|sdri\.?|saudara|saudari|bapak|ibu|pak|bu|tuan|nyonya|nona)\s+", re.IGNORECASE),
    re.compile(r"\b(?:identitas(?:\s+(?:sdr\.?|sdri\.?|bapak|ibu|pak|bu))?)\s+", re.IGNORECASE),
]

def find_context_candidates(
    text: str,
    existing_spans: list[tuple[int, int]],
    tau_ctx: float,
    token_per_map: list[tuple[int, int, float]],
) -> list[api.RecognizerResult]:
    """Find 1-3 capitalized tokens following a context trigger with PER prob >= tau_ctx."""
    if tau_ctx >= 0.50:
        return []

    results = []
    for pattern in CONTEXT_TRIGGERS:
        for m in pattern.finditer(text):
            trigger_end = m.end()
            tail = text[trigger_end:]
            word_matches = list(re.finditer(r"\b([A-Z][a-z\u00C0-\u024F\'-]+)\b", tail))
            if not word_matches:
                continue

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

            if any(s <= cand_start and cand_end <= e for s, e in existing_spans):
                continue

            cand_prob = lookup_span_per_prob(cand_start, cand_end, token_per_map)
            if cand_prob >= tau_ctx:
                results.append(
                    api.RecognizerResult(
                        entity_type="PERSON",
                        start=cand_start,
                        end=cand_end,
                        score=max(cand_prob, 0.50),
                    )
                )

    return results


# --------------------------------------------------------------------------
# Pre-extraction: Extract forward pass and tokens ONCE
# --------------------------------------------------------------------------
def extract_prompt_features(prompts: list[dict], name: str) -> list[dict]:
    print(f"Extracting features for {name} ({len(prompts)} prompts)...")
    pipe, per_indices, org_loc_indices = api._get_hf_pipe_components()
    features = []

    for idx, r in enumerate(prompts):
        text = r["text"]
        api._REQUEST_STATE.active_text = text
        api._REQUEST_STATE.collected_chunks = []
        api._REQUEST_STATE.cache = None

        with torch.inference_mode():
            raw_results = api.analyzer.analyze(
                text=text,
                entities=api.ENTITY_TYPES,
                language=api.LANGUAGE,
                score_threshold=0.0,
            )
            collected = getattr(api._REQUEST_STATE, "collected_chunks", [])
            api._REQUEST_STATE.cache = api.RequestPipelineCache(
                sentence=text,
                chunks=tuple(collected),
            )
            recovered = []
            if api.PERSON_RECOVERY_THRESHOLD > 0.0:
                recovered = api._recover_org_loc_candidates(text, api.PERSON_RECOVERY_THRESHOLD)

            # Build token PER prob map from chunks
            token_per_map = []
            for chunk in collected:
                logits = chunk.logits[0] if chunk.logits.dim() == 3 else chunk.logits
                probs = torch.softmax(logits, dim=-1)
                per_probs = probs[:, per_indices].sum(dim=-1).tolist()
                for i, (tok_s, tok_e) in enumerate(chunk.offsets):
                    if tok_s < tok_e:
                        token_per_map.append((tok_s, tok_e, per_probs[i]))

        features.append({
            "record": r,
            "raw_results": raw_results,
            "recovered": recovered,
            "token_per_map": token_per_map,
        })
        if (idx + 1) % 100 == 0:
            print(f"  {idx + 1}/{len(prompts)} prompts processed.")

    api._REQUEST_STATE.active_text = None
    api._REQUEST_STATE.collected_chunks = None
    api._REQUEST_STATE.cache = None
    return features


def simulate_postprocessing(
    feat: dict,
    apply_a: bool,
    apply_b: bool,
    tau_expand: float,
    tau_ctx: float,
) -> list[api.RecognizerResult]:
    text = feat["record"]["text"]
    raw = list(feat["raw_results"]) + list(feat["recovered"])
    token_per_map = feat["token_per_map"]

    existing_spans = [(r.start, r.end) for r in raw if r.entity_type == "PERSON"]
    if apply_b:
        b_res = find_context_candidates(text, existing_spans, tau_ctx, token_per_map)
        if b_res:
            raw.extend(b_res)

    post_results = postprocess_person_results(
        raw,
        text,
        api.PERSON_SCORE_THRESHOLD,
        merge_adjacent=api.PERSON_MERGE_ADJACENT,
        filter_lexical_mentions=api.PERSON_FILTER_LEXICAL_MENTIONS,
    )

    if apply_a:
        expanded = []
        for r in post_results:
            if r.entity_type == "PERSON":
                s, e = expand_to_word_boundary(text, r.start, r.end)
                s, e = expand_adjacent_capitalized(text, s, e, tau_expand, token_per_map)
                expanded.append(api.RecognizerResult("PERSON", s, e, r.score))
            else:
                expanded.append(r)
        post_results = postprocess_person_results(
            expanded,
            text,
            api.PERSON_SCORE_THRESHOLD,
            merge_adjacent=True,
            filter_lexical_mentions=True,
        )

    clean_results = api._clean_analysis_results(post_results, text)
    return clean_results


def evaluate_simulation(
    synth_features: list[dict],
    indo_features: list[dict],
    apply_a: bool,
    apply_b: bool,
    tau_expand: float,
    tau_ctx: float,
) -> dict:
    # SYNTH-DEV
    s_records = []
    for feat in synth_features:
        r = feat["record"]
        res = simulate_postprocessing(feat, apply_a, apply_b, tau_expand, tau_ctx)
        preds = [
            {"entity_type": e.entity_type, "start": e.start, "end": e.end, "score": e.score, "value": r["text"][e.start:e.end]}
            for e in res if e.entity_type == "PERSON"
        ]
        s_records.append(dict(r, pred_all=preds))

    s_metrics = evaluate(s_records)
    safe_generic_fp = sum(bool(r["pred_all"]) for r in s_records if r.get("control_subtype") == "safe_generic")
    non_person_fp = sum(bool(r["pred_all"]) for r in s_records if r.get("control_subtype") == "non_person_entity")
    unambig_fp = safe_generic_fp + non_person_fp

    # IndoNLU DEV
    i_records = []
    for feat in indo_features:
        r = feat["record"]
        res = simulate_postprocessing(feat, apply_a, apply_b, tau_expand, tau_ctx)
        preds = [
            {"entity_type": e.entity_type, "start": e.start, "end": e.end, "score": e.score, "value": r["text"][e.start:e.end]}
            for e in res if e.entity_type == "PERSON"
        ]
        i_records.append(dict(r, pred_all=preds))

    i_metrics = evaluate(i_records)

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
    synth_prompts = read_jsonl(ART / "synthetic_person_prompts.jsonl")
    indo_prompts = selected_indonlu_dev()

    t0 = time.perf_counter()
    synth_features = extract_prompt_features(synth_prompts, "SYNTH-DEV")
    indo_features = extract_prompt_features(indo_prompts, "IndoNLU DEV")
    print(f"\nFeature extraction completed in {time.perf_counter() - t0:.1f}s.")

    # 1. Baseline
    base = evaluate_simulation(synth_features, indo_features, False, False, 1.0, 1.0)
    print("\n" + "=" * 80)
    print("BASELINE (v6):")
    print(f"  SYNTH-DEV K1 Leak: {base['synth_dev']['k1_leak_rate']:.2f}% ({base['synth_dev']['k1_leaked_count']}/508)")
    print(f"  Partial Recall:    {base['synth_dev']['partial_recall']:.2f}%, Partial Precision: {base['synth_dev']['partial_precision']:.2f}%")
    print(f"  IndoNLU Strict F1: {base['indo_dev']['strict_f1']:.2f}%")
    print(f"  Unambig Controls:  {base['synth_dev']['unambig_controls_fp']}/80")
    print("=" * 80)

    # 2. Grid search
    grid_configs = [
        # (name, apply_a, apply_b, tau_expand, tau_ctx)
        ("A_boundary_only", True, False, 1.0, 1.0),
        ("A_expand_0.40", True, False, 0.40, 1.0),
        ("A_expand_0.30", True, False, 0.30, 1.0),
        ("A_expand_0.25", True, False, 0.25, 1.0),
        ("A_expand_0.20", True, False, 0.20, 1.0),
        ("A_expand_0.15", True, False, 0.15, 1.0),
        ("A_expand_0.10", True, False, 0.10, 1.0),
        ("B_ctx_0.40", False, True, 1.0, 0.40),
        ("B_ctx_0.30", False, True, 1.0, 0.30),
        ("B_ctx_0.25", False, True, 1.0, 0.25),
        ("B_ctx_0.20", False, True, 1.0, 0.20),
        ("B_ctx_0.15", False, True, 1.0, 0.15),
        ("B_ctx_0.10", False, True, 1.0, 0.10),
        # Combinations
        ("AB_comb_0.25_0.25", True, True, 0.25, 0.25),
        ("AB_comb_0.20_0.20", True, True, 0.20, 0.20),
        ("AB_comb_0.15_0.20", True, True, 0.15, 0.20),
        ("AB_comb_0.15_0.15", True, True, 0.15, 0.15),
        ("AB_comb_0.10_0.15", True, True, 0.10, 0.15),
        ("AB_comb_0.10_0.10", True, True, 0.10, 0.10),
        ("AB_comb_0.05_0.10", True, True, 0.05, 0.10),
        ("AB_comb_0.05_0.05", True, True, 0.05, 0.05),
    ]

    results = {"baseline": base, "grid": {}}
    print(f"\n{'Config':<20} | {'K1 Leak (%)':<12} | {'K1 Drop':<10} | {'Rec P (%)':<10} | {'Prec P (%)':<10} | {'Prec Drop':<10} | {'Indo Strict':<12} | {'Ctrl FP'}")
    print("-" * 105)

    for name, apply_a, apply_b, tau_exp, tau_c in grid_configs:
        res = evaluate_simulation(synth_features, indo_features, apply_a, apply_b, tau_exp, tau_c)
        results["grid"][name] = res
        s = res["synth_dev"]
        i = res["indo_dev"]
        k1_drop = base["synth_dev"]["k1_leak_rate"] - s["k1_leak_rate"]
        prec_drop = base["synth_dev"]["partial_precision"] - s["partial_precision"]
        rec_diff = s["partial_recall"] - base["synth_dev"]["partial_recall"]

        # Criteria flags
        k1_pass = k1_drop >= 8.0
        rec_pass = rec_diff >= -0.001
        prec_pass = prec_drop <= 1.5001
        indo_pass = i["strict_f1"] >= (87.18 - 1.0)
        ctrl_pass = s["unambig_controls_fp"] <= 2
        all_pass = k1_pass and rec_pass and prec_pass and indo_pass and ctrl_pass

        status = "PASS" if all_pass else "FAIL"
        print(f"{name:<20} | {s['k1_leak_rate']:<6.2f} ({s['k1_leaked_count']:>3}/508) | {k1_drop:>+6.2f} pp  | {s['partial_recall']:<6.2f}%    | {s['partial_precision']:<6.2f}%    | {prec_drop:>+6.2f} pp  | {i['strict_f1']:<6.2f}%     | {s['unambig_controls_fp']}/80 -> {status}")

    out_file = ART / "dev_tuning_grid_results.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    print(f"\nAll grid tuning results saved to {out_file}")


if __name__ == "__main__":
    main()
