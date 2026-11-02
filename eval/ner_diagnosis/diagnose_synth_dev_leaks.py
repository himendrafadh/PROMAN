"""Diagnose the 129 leaked PERSON entities on SYNTH-DEV under v6 configuration.
Categories:
(a) nama tidak terdeteksi sama sekali, 1 token
(b) span terpotong di tengah kata (awalan/akhiran, mis. 'Pala[PERSON]')
(c) span menyisakan token tetangga (nama 2-3 token terdeteksi sebagian)
(d) lainnya
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]
ART = ROOT / "eval/ner_diagnosis/artifacts"

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

import main as api
from person_dev_experiments import read_jsonl
from person_metrics import _WORD_PUNCT, _union, evaluate

def diagnose_synth_dev():
    synth_prompts = read_jsonl(ART / "synthetic_person_prompts.jsonl")
    print(f"Loaded {len(synth_prompts)} prompts from SYNTH-DEV.")

    # 1. Run live v6 sanitize_prompt to get exact predictions and masked_text
    records = []
    for i, r in enumerate(synth_prompts):
        resp = api.sanitize_prompt(api.PromptRequest(text=r["text"]))
        preds = [
            {
                "entity_type": e.entity_type,
                "start": e.start,
                "end": e.end,
                "score": e.score,
                "value": r["text"][e.start : e.end],
            }
            for e in resp.extracted_entities
            if e.entity_type == "PERSON"
        ]
        records.append({
            "id": r.get("id", i),
            "text": r["text"],
            "gold_person": r.get("gold_person", []),
            "pred_all": preds,
            "masked_text": resp.masked_text,
            "category": r.get("category", ""),
            "control": r.get("control", False),
            "control_subtype": r.get("control_subtype", ""),
        })

    metrics = evaluate(records)
    print("\nSYNTH-DEV Baseline Metrics:")
    print(f"  Strict Recall:    {metrics['strict']['recall']*100:.2f}%")
    print(f"  Strict Precision: {metrics['strict']['precision']*100:.2f}%")
    print(f"  Strict F1:        {metrics['strict']['f1']*100:.2f}%")
    print(f"  Partial Recall:   {metrics['partial']['recall']*100:.2f}%")
    print(f"  Partial Precision:{metrics['partial']['precision']*100:.2f}%")
    print(f"  Partial F1:       {metrics['partial']['f1']*100:.2f}%")
    print(f"  Fragment Leakage: {metrics['fragment_leakage']['leaked']}/{metrics['fragment_leakage']['total']} ({metrics['fragment_leakage']['rate']*100:.2f}%)")

    # 2. Detailed inspection of each leaked entity
    cat_a = []  # nama tidak terdeteksi sama sekali, 1 token
    cat_b = []  # span terpotong di tengah kata (awalan/akhiran)
    cat_c = []  # span menyisakan token tetangga (nama 2-3 token terdeteksi sebagian)
    cat_d = []  # lainnya

    total_gold = 0
    total_leaked = 0

    for rec in records:
        text = rec["text"]
        preds = rec["pred_all"]
        coverage = _union(preds)
        gold_list = rec["gold_person"]

        for g in gold_list:
            total_gold += 1
            g_start = g["start"]
            g_end = g["end"]
            g_val = g.get("value", text[g_start:g_end])

            # Find lexical tokens with >=3 letters in gold
            tokens = []
            for token_match in _WORD_PUNCT.finditer(text[g_start:g_end]):
                if sum(c.isalpha() for c in token_match.group()) >= 3:
                    t_start = g_start + token_match.start()
                    t_end = g_start + token_match.end()
                    tokens.append((token_match.group(), t_start, t_end))

            if not tokens:
                continue

            # Check if leaked under canonical definition
            is_leaked = False
            for tok_str, t_start, t_end in tokens:
                if not any(left <= t_start and t_end <= right for left, right in coverage):
                    is_leaked = True
                    break

            if not is_leaked:
                continue

            total_leaked += 1

            # Determine which tokens are fully covered, partially covered, or fully uncovered
            # Check overlap between gold span [g_start, g_end] and predictions
            overlapping_preds = [
                p for p in preds if max(p["start"], g_start) < min(p["end"], g_end)
            ]

            num_tokens = len(tokens)

            # Check if any prediction cuts in the middle of a word/token:
            # (i.e. partial token coverage where some character of a word is in pred and some outside)
            mid_word_cut = False
            for tok_str, t_start, t_end in tokens:
                for p in preds:
                    # overlapping with token but not covering it completely
                    if max(p["start"], t_start) < min(p["end"], t_end):
                        if not (p["start"] <= t_start and t_end <= p["end"]):
                            mid_word_cut = True
                            break
                if mid_word_cut:
                    break

            # Classification logic:
            if not overlapping_preds:
                # No overlap with gold span at all
                if num_tokens == 1:
                    cat_a.append({
                        "rec_id": rec["id"],
                        "gold": g_val,
                        "span": (g_start, g_end),
                        "text": text[max(0, g_start-15):min(len(text), g_end+15)],
                        "tokens": [t[0] for t in tokens],
                    })
                else:
                    # Multi-token name completely missed
                    cat_d.append({
                        "rec_id": rec["id"],
                        "gold": g_val,
                        "span": (g_start, g_end),
                        "reason": f"Multi-token ({num_tokens} tokens) completely missed",
                        "text": text[max(0, g_start-15):min(len(text), g_end+15)],
                        "tokens": [t[0] for t in tokens],
                    })
            elif mid_word_cut:
                # Span cuts inside word boundaries
                cat_b.append({
                    "rec_id": rec["id"],
                    "gold": g_val,
                    "span": (g_start, g_end),
                    "overlapping_preds": [(p["start"], p["end"], text[p["start"]:p["end"]]) for p in overlapping_preds],
                    "text": text[max(0, g_start-15):min(len(text), g_end+15)],
                    "tokens": [t[0] for t in tokens],
                })
            else:
                # Overlap exists, does not cut mid-word, so some whole tokens covered and neighbor token(s) missed
                if num_tokens >= 2:
                    cat_c.append({
                        "rec_id": rec["id"],
                        "gold": g_val,
                        "span": (g_start, g_end),
                        "overlapping_preds": [(p["start"], p["end"], text[p["start"]:p["end"]]) for p in overlapping_preds],
                        "text": text[max(0, g_start-15):min(len(text), g_end+15)],
                        "tokens": [t[0] for t in tokens],
                    })
                else:
                    cat_d.append({
                        "rec_id": rec["id"],
                        "gold": g_val,
                        "span": (g_start, g_end),
                        "reason": "1-token overlapping but leaked without mid-word cut?",
                        "text": text[max(0, g_start-15):min(len(text), g_end+15)],
                    })

    print(f"\nTotal Leaked Entities: {total_leaked} (out of {total_gold} gold)")
    print(f"  (a) 1-token nama tidak terdeteksi sama sekali : {len(cat_a)}")
    print(f"  (b) Span terpotong di tengah kata (awalan/akhiran): {len(cat_b)}")
    print(f"  (c) Span menyisakan token tetangga (2-3 token)   : {len(cat_c)}")
    print(f"  (d) Lainnya                                       : {len(cat_d)}")
    print(f"  Total Categorized: {len(cat_a) + len(cat_b) + len(cat_c) + len(cat_d)}")

    # Save diagnosis json
    diag_res = {
        "total_gold": total_gold,
        "total_leaked": total_leaked,
        "categories": {
            "a_1token_completely_missed": {
                "count": len(cat_a),
                "examples": cat_a[:5],
            },
            "b_mid_word_cut": {
                "count": len(cat_b),
                "examples": cat_b[:5],
            },
            "c_neighbor_token_missed": {
                "count": len(cat_c),
                "examples": cat_c[:5],
            },
            "d_other": {
                "count": len(cat_d),
                "examples": cat_d[:5],
            },
        },
    }
    out_path = ART / "synth_dev_leak_diagnosis.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(diag_res, f, indent=2, ensure_ascii=False)
    print(f"\nSaved diagnosis to {out_path}")

if __name__ == "__main__":
    diagnose_synth_dev()
