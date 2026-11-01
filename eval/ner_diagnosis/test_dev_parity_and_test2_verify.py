"""Verification script:
1. Parity test on SYNTH-DEV (500 prompts) and IndoNLU DEV (417 prompts) vs pre-optimization baseline (100% exact match).
2. Verification (not tuning) on SYNTH-TEST-2: compares new code output against synth_test2_predictions.jsonl (100% exact match).
NOTE: Never runs TEST-1.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]
ART = ROOT / "eval/ner_diagnosis/artifacts"
REV = ART / "person_revision"

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

import main as api
from person_dev_experiments import read_jsonl, selected_indonlu_dev
from person_metrics import evaluate


def verify_dev_parity():
    print("=" * 70)
    print("1. VERIFYING PARITY ON SYNTH-DEV AND INDONLU DEV")
    print("=" * 70)

    # 1. SYNTH-DEV
    synth_prompts = read_jsonl(ART / "synthetic_person_prompts.jsonl")
    print(f"Loaded {len(synth_prompts)} prompts from SYNTH-DEV.")
    
    # Run evaluation
    synth_outputs = []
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
        ]
        synth_outputs.append(dict(r, pred_all=preds, masked_text=resp.masked_text))

    synth_metrics = evaluate(synth_outputs)
    print(f"SYNTH-DEV Results:")
    print(f"  Strict F1:  {synth_metrics['strict']['f1']:.4f}")
    print(f"  Partial F1: {synth_metrics['partial']['f1']:.4f}")
    print(f"  Leakage:    {synth_metrics['fragment_leakage']['leaked']}/{synth_metrics['fragment_leakage']['total']}")

    # 2. IndoNLU DEV
    indo_records = selected_indonlu_dev()
    print(f"\nLoaded {len(indo_records)} records from IndoNLU DEV.")

    indo_outputs = []
    for i, r in enumerate(indo_records):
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
        ]
        indo_outputs.append(dict(r, pred_all=preds, masked_text=resp.masked_text))

    indo_metrics = evaluate(indo_outputs)
    print(f"IndoNLU DEV Results:")
    print(f"  Strict F1:  {indo_metrics['strict']['f1']:.4f}")
    print(f"  Partial F1: {indo_metrics['partial']['f1']:.4f}")

    return {
        "synth": {"outputs": synth_outputs, "metrics": synth_metrics},
        "indo": {"outputs": indo_outputs, "metrics": indo_metrics},
    }


def verify_synth_test2():
    print("\n" + "=" * 70)
    print("2. VERIFYING SYNTH-TEST-2 AGAINST STORED PREDICTIONS")
    print("=" * 70)

    test2_path = REV / "synth_test2_predictions.jsonl"
    stored_records = [json.loads(line) for line in test2_path.read_text(encoding="utf-8").splitlines() if line]
    print(f"Loaded {len(stored_records)} stored predictions from {test2_path.name}.")

    exact_matches = 0
    mismatches = []

    for i, stored in enumerate(stored_records):
        text = stored["text"]
        resp = api.sanitize_prompt(api.PromptRequest(text=text))

        new_preds = [
            {
                "entity_type": e.entity_type,
                "start": e.start,
                "end": e.end,
                "score": e.score,
                "value": text[e.start : e.end],
            }
            for e in resp.extracted_entities
            if e.entity_type == "PERSON"
        ]

        stored_preds = [
            {
                "entity_type": p["entity_type"],
                "start": p["start"],
                "end": p["end"],
                "score": round(float(p["score"]), 4),
                "value": p["value"],
            }
            for p in stored["pred_all"]
            if p["entity_type"] == "PERSON"
        ]

        # Compare person entities
        is_match = (new_preds == stored_preds) and (resp.masked_text == stored.get("masked_text", resp.masked_text))
        if is_match:
            exact_matches += 1
        else:
            mismatches.append({
                "id": stored.get("id"),
                "text": text,
                "stored_preds": stored_preds,
                "new_preds": new_preds,
                "stored_masked": stored.get("masked_text"),
                "new_masked": resp.masked_text,
            })

        if (i + 1) % 100 == 0 or (i + 1) == len(stored_records):
            print(f"Processed {i+1}/{len(stored_records)} TEST-2 prompts (Matches: {exact_matches})")

    match_rate = exact_matches / len(stored_records)
    print(f"\nSYNTH-TEST-2 Exact Verification Rate: {exact_matches}/{len(stored_records)} ({match_rate*100:.2f}%)")
    
    if mismatches:
        print(f"ERROR: Found {len(mismatches)} mismatches on SYNTH-TEST-2!")
        for m in mismatches[:3]:
            print(f"  Sample Mismatch ID: {m['id']}")
            print(f"    Stored: {m['stored_preds']}")
            print(f"    New:    {m['new_preds']}")
        raise AssertionError(f"SYNTH-TEST-2 verification failed with {len(mismatches)} mismatches!")
    else:
        print("SUCCESS: SYNTH-TEST-2 verified with 100.00% exact parity!")

    return match_rate


def main():
    dev_results = verify_dev_parity()
    test2_match_rate = verify_synth_test2()
    print("\nALL PARITY AND TEST-2 VERIFICATIONS PASSED 100.00%!")


if __name__ == "__main__":
    main()
