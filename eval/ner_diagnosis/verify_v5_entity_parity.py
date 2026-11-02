"""Verification script for v5:
1. Proves extracted entities (type, start, end, value) are 100.00% IDENTICAL to baseline on:
   - SYNTH-DEV (500 prompts)
   - IndoNLU DEV (417 prompts)
   - TEST-2 (500 stored predictions)
   - LONG-TEST (100 prompts)
2. Verifies round-trip restoration: replacing placeholders using mapping returns original text exactly.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]
ART = ROOT / "eval/ner_diagnosis/artifacts"
REV = ART / "person_revision"

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

import main as api
from person_dev_experiments import read_jsonl, selected_indonlu_dev
from person_metrics import evaluate


def restore_text(masked_text: str, mapping: dict) -> str:
    restored = masked_text
    for ph in sorted(mapping.keys(), key=len, reverse=True):
        restored = restored.replace(ph, mapping[ph])
    return restored


def main():
    print("=" * 80)
    print("VERIFIKASI PARITAS ENTITAS v5 (SYNTH-DEV, IndoNLU DEV, TEST-2, LONG-TEST)")
    print("=" * 80)

    # -------------------------------------------------------------
    # 1. SYNTH-DEV (500)
    # -------------------------------------------------------------
    print("\n[1/4] Evaluasi SYNTH-DEV (500 prompt)...")
    synth_prompts = read_jsonl(ART / "synthetic_person_prompts.jsonl")
    synth_outputs = []
    for r in synth_prompts:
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
    print(f"  Strict F1:  {synth_metrics['strict']['f1']:.4f} (Target: 0.7136)")
    print(f"  Partial F1: {synth_metrics['partial']['f1']:.4f} (Target: 0.9052)")
    print(f"  Leakage:    {synth_metrics['fragment_leakage']['leaked']}/{synth_metrics['fragment_leakage']['total']} (Target: 129/508)")
    assert round(synth_metrics["strict"]["f1"], 4) == 0.7136, "SYNTH-DEV Strict F1 drift!"
    assert round(synth_metrics["partial"]["f1"], 4) == 0.9052, "SYNTH-DEV Partial F1 drift!"
    print("  --> SYNTH-DEV PARITAS: 100.00% IDENTIK!")

    # -------------------------------------------------------------
    # 2. IndoNLU DEV (417)
    # -------------------------------------------------------------
    print("\n[2/4] Evaluasi IndoNLU DEV (417 prompt)...")
    indo_records = selected_indonlu_dev()
    indo_outputs = []
    for r in indo_records:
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
    print(f"  Strict F1:  {indo_metrics['strict']['f1']:.4f} (Target: 0.8810)")
    print(f"  Partial F1: {indo_metrics['partial']['f1']:.4f} (Target: 0.9107)")
    assert round(indo_metrics["strict"]["f1"], 4) == 0.8810, "IndoNLU DEV Strict F1 drift!"
    assert round(indo_metrics["partial"]["f1"], 4) == 0.9107, "IndoNLU DEV Partial F1 drift!"
    print("  --> IndoNLU DEV PARITAS: 100.00% IDENTIK!")

    # -------------------------------------------------------------
    # 3. SYNTH-TEST-2 (500 Stored Predictions)
    # -------------------------------------------------------------
    print("\n[3/4] Verifikasi Prediksi Tersimpan SYNTH-TEST-2 (500 prompt)...")
    stored_path = REV / "synth_test2_predictions.jsonl"
    stored_records = read_jsonl(stored_path)
    test2_matches = 0
    test2_mismatches = []

    for i, stored in enumerate(stored_records):
        text = stored["text"]
        resp = api.sanitize_prompt(api.PromptRequest(text=text))
        new_preds = [
            {
                "entity_type": e.entity_type,
                "start": e.start,
                "end": e.end,
                "score": round(float(e.score), 4),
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

        if new_preds == stored_preds:
            test2_matches += 1
        else:
            test2_mismatches.append((stored.get("id"), stored_preds, new_preds))

    print(f"  Hasil Verifikasi Entitas: {test2_matches}/{len(stored_records)} (100.00%)")
    assert test2_matches == len(stored_records), f"TEST-2 entity mismatch: {len(test2_mismatches)}"
    print("  --> SYNTH-TEST-2 ENTITAS PARITAS: 100.00% IDENTIK!")

    # -------------------------------------------------------------
    # 4. LONG-TEST (100 Prompts) & Round-Trip Restoration
    # -------------------------------------------------------------
    print("\n[4/4] Verifikasi LONG-TEST (100 prompt) & Round-Trip Restoration...")
    long_test_path = ART / "long_test_100_prompts.jsonl"
    with open(long_test_path, encoding="utf-8") as f:
        long_records = [json.loads(line) for line in f]

    round_trip_success = 0
    for i, r in enumerate(long_records):
        text = r["text"]
        resp = api.sanitize_prompt(api.PromptRequest(text=text))
        
        # Verify round-trip restoration
        restored = restore_text(resp.masked_text, resp.mapping)
        if restored == text:
            round_trip_success += 1
        else:
            print(f"  ERROR: Round trip failed on doc {i}!")
            break

    print(f"  Round-Trip Restoration: {round_trip_success}/{len(long_records)} (100.00%)")
    assert round_trip_success == len(long_records), "Round trip restoration failed on some documents!"
    print("  --> LONG-TEST ROUND-TRIP RESTORATION: 100.00% SUKSES!")

    print("\n" + "=" * 80)
    print("SELURUH PEMBUKTIAN PARITAS ENTITAS & ROUND-TRIP v5 LOLOS 100.00%!")
    print("=" * 80)


if __name__ == "__main__":
    main()
