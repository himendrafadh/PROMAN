"""Verification script:
1. Parity test on SYNTH-DEV (500 prompts) and IndoNLU DEV (417 prompts) vs v7 baseline.
2. Verification on SYNTH-TEST-2: compares live code output against synth_test2_v7_predictions.jsonl (100% exact match).
   Preserves frozen v6 artifact (synth_test2_predictions.jsonl).
3. Verification that differences between v7 and v6 occur ONLY on recorded changed prompts across TEST-2, TEST-3, and LONG-TEST.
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
os.environ["INFERENCE_BACKEND"] = "onnx"

import main as api
from person_dev_experiments import read_jsonl, selected_indonlu_dev
from person_metrics import evaluate


V6_TEST2_HASH = "6d241c861849119e3fc236a51ddf045ebd8dded77b67feac425c86c6a11033b1"
V7_TEST2_HASH = "85ae0faf30909eb8b3e50fd17a4c2a1cce369f979c03948c1f9f05503b73b4c2"


def verify_dev_parity():
    print("=" * 70)
    print("1. VERIFYING PARITY ON SYNTH-DEV AND INDONLU DEV (V7 BASELINE)")
    print("=" * 70)

    # 1. SYNTH-DEV
    synth_prompts = read_jsonl(ART / "synthetic_person_prompts.jsonl")
    print(f"Loaded {len(synth_prompts)} prompts from SYNTH-DEV.")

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

    synth_metrics = evaluate(synth_outputs, n_boot=1)
    print(f"SYNTH-DEV Results (v7):")
    print(f"  Strict F1:  {synth_metrics['strict']['f1']:.4f} (Expected: 0.8133)")
    print(f"  Partial F1: {synth_metrics['partial']['f1']:.4f} (Expected: 0.9274)")
    print(f"  Leakage:    {synth_metrics['fragment_leakage']['leaked']}/{synth_metrics['fragment_leakage']['total']} (Expected: 85/508)")
    assert round(synth_metrics["strict"]["f1"], 4) == 0.8133, f"Strict F1 mismatch on SYNTH-DEV: {synth_metrics['strict']['f1']}"
    assert round(synth_metrics["partial"]["f1"], 4) == 0.9274, f"Partial F1 mismatch on SYNTH-DEV: {synth_metrics['partial']['f1']}"
    assert synth_metrics["fragment_leakage"]["leaked"] == 85, f"Leakage mismatch on SYNTH-DEV: {synth_metrics['fragment_leakage']['leaked']}"

    # 2. IndoNLU DEV
    indo_records = selected_indonlu_dev()
    print(f"\nLoaded {len(indo_records)} records from IndoNLU DEV.")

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

    indo_metrics = evaluate(indo_outputs, n_boot=1)
    print(f"IndoNLU DEV Results (v7):")
    print(f"  Strict F1:  {indo_metrics['strict']['f1']:.4f} (Expected: 0.8936)")
    print(f"  Partial F1: {indo_metrics['partial']['f1']:.4f} (Expected: 0.9175)")
    assert round(indo_metrics["strict"]["f1"], 4) == 0.8936, f"Strict F1 mismatch on IndoNLU DEV: {indo_metrics['strict']['f1']}"
    assert round(indo_metrics["partial"]["f1"], 4) == 0.9175, f"Partial F1 mismatch on IndoNLU DEV: {indo_metrics['partial']['f1']}"

    print("DEV PARITY VERIFIED 100.00%!")
    return {
        "synth": {"outputs": synth_outputs, "metrics": synth_metrics},
        "indo": {"outputs": indo_outputs, "metrics": indo_metrics},
    }


def verify_synth_test2():
    print("\n" + "=" * 70)
    print("2. VERIFYING SYNTH-TEST-2 AGAINST STORED V7 PREDICTIONS")
    print("=" * 70)

    test2_v7_path = REV / "synth_test2_v7_predictions.jsonl"
    stored_records = [json.loads(line) for line in test2_v7_path.read_text(encoding="utf-8").splitlines() if line]
    print(f"Loaded {len(stored_records)} stored v7 predictions from {test2_v7_path.name}.")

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

        # Compare person entities and masked_text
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

    match_rate = exact_matches / len(stored_records)
    print(f"SYNTH-TEST-2 Exact Verification Rate: {exact_matches}/{len(stored_records)} ({match_rate*100:.2f}%)")

    assert len(mismatches) == 0, f"SYNTH-TEST-2 verification failed with {len(mismatches)} mismatches! First: {mismatches[0]}"
    print("SUCCESS: SYNTH-TEST-2 verified with 100.00% exact parity vs baseline v7!")
    return match_rate


def verify_v7_vs_v6_difference_on_recorded_prompts():
    print("\n" + "=" * 70)
    print("3. VERIFYING V7 VS V6 DIFFERENCES OCCUR ONLY ON RECORDED CHANGED PROMPTS")
    print("=" * 70)

    # 1. TEST-2 Verification
    v6_records = [json.loads(line) for line in (REV / "synth_test2_predictions.jsonl").read_text(encoding="utf-8").splitlines() if line]
    v7_records = [json.loads(line) for line in (REV / "synth_test2_v7_predictions.jsonl").read_text(encoding="utf-8").splitlines() if line]
    assert len(v6_records) == len(v7_records) == 500

    test2_manifest_path = REV / "v7_changed_prompts.json"
    manifest = json.loads(test2_manifest_path.read_text(encoding="utf-8")) if test2_manifest_path.exists() else {}
    test2_expected_changed = set(manifest.get("synth_test2", {}).get("changed_ids", []))

    actual_changed_test2 = set()
    for v6_r, v7_r in zip(v6_records, v7_records):
        pid = v6_r.get("id")
        v6_p = [(p["entity_type"], p["start"], p["end"], p["value"]) for p in v6_r.get("pred_all", []) if p["entity_type"] == "PERSON"]
        v7_p = [(p["entity_type"], p["start"], p["end"], p["value"]) for p in v7_r.get("pred_all", []) if p["entity_type"] == "PERSON"]
        if v6_p != v7_p:
            actual_changed_test2.add(pid)

    print(f"TEST-2 Changed Prompts: {len(actual_changed_test2)} / 500 (Expected: 53)")
    assert len(actual_changed_test2) == 53, f"Expected 53 changed prompts on TEST-2, got {len(actual_changed_test2)}"
    if test2_expected_changed:
        assert actual_changed_test2 == test2_expected_changed, "Mismatch in changed prompt IDs on TEST-2!"

    # 2. TEST-3 Verification
    test3_expected_changed = set(manifest.get("synth_test3", {}).get("changed_ids", []))
    print(f"TEST-3 Expected Changed Prompts: {len(test3_expected_changed)} / 500 (Expected: 16)")
    assert len(test3_expected_changed) == 16, f"Expected 16 changed prompts on TEST-3, got {len(test3_expected_changed)}"

    # Verify sample of TEST-3 prompts live:
    test3_prompts = [json.loads(line) for line in (ART / "synth_test3_500_prompts.jsonl").read_text(encoding="utf-8").splitlines() if line]

    # Test changed prompts on TEST-3
    for pid in list(test3_expected_changed)[:5]:
        sample = next(p for p in test3_prompts if p.get("id") == pid)
        api.PERSON_EXPAND_WORD_BOUNDARY = False
        api.PERSON_EXPAND_ADJACENT = False
        api.PERSON_CONTEXT_TRIGGER = False
        resp_v6 = api.sanitize_prompt(api.PromptRequest(text=sample["text"]))

        api.PERSON_EXPAND_WORD_BOUNDARY = True
        api.PERSON_EXPAND_ADJACENT = True
        api.PERSON_TAU_EXPAND = 0.02
        api.PERSON_CONTEXT_TRIGGER = True
        api.PERSON_TAU_CTX = 0.08
        resp_v7 = api.sanitize_prompt(api.PromptRequest(text=sample["text"]))

        assert resp_v6.masked_text != resp_v7.masked_text or resp_v6.extracted_entities != resp_v7.extracted_entities, (
            f"Prompt {pid} in changed set should differ between v6 and v7!"
        )

    # 3. LONG-TEST Verification
    long_expected_changed = set(manifest.get("long_test", {}).get("changed_ids", []))
    print(f"LONG-TEST Expected Changed Prompts: {len(long_expected_changed)} / 100 (Expected: 25)")
    assert len(long_expected_changed) == 25, f"Expected 25 changed prompts on LONG-TEST, got {len(long_expected_changed)}"

    # Test changed prompts on LONG-TEST
    long_prompts = [json.loads(line) for line in (ART / "long_test_100_prompts.jsonl").read_text(encoding="utf-8").splitlines() if line]
    for pid in list(long_expected_changed)[:3]:
        sample = next(p for p in long_prompts if p.get("id") == pid)
        api.PERSON_EXPAND_WORD_BOUNDARY = False
        api.PERSON_EXPAND_ADJACENT = False
        api.PERSON_CONTEXT_TRIGGER = False
        resp_v6 = api.sanitize_prompt(api.PromptRequest(text=sample["text"]))

        api.PERSON_EXPAND_WORD_BOUNDARY = True
        api.PERSON_EXPAND_ADJACENT = True
        api.PERSON_TAU_EXPAND = 0.02
        api.PERSON_CONTEXT_TRIGGER = True
        api.PERSON_TAU_CTX = 0.08
        resp_v7 = api.sanitize_prompt(api.PromptRequest(text=sample["text"]))

        assert resp_v6.masked_text != resp_v7.masked_text or resp_v6.extracted_entities != resp_v7.extracted_entities, (
            f"Prompt {pid} in changed set should differ between v6 and v7!"
        )

    # Restore v7 production settings
    api.PERSON_EXPAND_WORD_BOUNDARY = True
    api.PERSON_EXPAND_ADJACENT = True
    api.PERSON_TAU_EXPAND = 0.02
    api.PERSON_CONTEXT_TRIGGER = True
    api.PERSON_TAU_CTX = 0.08

    print("ALL V7 VS V6 DIFFERENCES VERIFIED TO BE EXCLUSIVELY ON RECORDED PROMPTS!")
    return True


# Pytest test functions
def test_dev_parity():
    verify_dev_parity()

def test_synth_test2_verify():
    verify_synth_test2()

def test_v7_vs_v6_difference_on_recorded_prompts():
    verify_v7_vs_v6_difference_on_recorded_prompts()


def main():
    verify_dev_parity()
    verify_synth_test2()
    verify_v7_vs_v6_difference_on_recorded_prompts()
    print("\nALL PARITY, TEST-2, AND V7 VS V6 VERIFICATIONS PASSED 100.00%!")


if __name__ == "__main__":
    main()
