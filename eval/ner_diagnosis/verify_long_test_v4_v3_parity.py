"""Verify parity of v4 (ONNX) vs v3 (PyTorch) on LONG-TEST (100 prompts).
Strictly checks identity of predictions and masked_text; does NOT compute new metrics.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "eval/ner_diagnosis")]
ART = ROOT / "eval/ner_diagnosis/artifacts"

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

import main as api

def verify_long_test_parity():
    test_file = ART / "long_test_100_prompts.jsonl"
    prompts = [json.loads(line) for line in test_file.read_text(encoding="utf-8").splitlines() if line]
    print(f"Loaded {len(prompts)} prompts from {test_file.name}.")

    # 1. Run with v3 (PyTorch backend)
    print("\nRunning baseline v3 (PyTorch backend) on LONG-TEST...")
    api.INFERENCE_BACKEND = "pytorch"
    api._ONNX_SESSION = None
    v3_results = []
    for i, item in enumerate(prompts):
        resp = api.sanitize_prompt(api.PromptRequest(text=item["text"]))
        entities = [
            {"entity_type": e.entity_type, "start": e.start, "end": e.end, "value": item["text"][e.start:e.end]}
            for e in resp.extracted_entities if e.entity_type == "PERSON"
        ]
        v3_results.append({
            "id": item["id"],
            "masked_text": resp.masked_text,
            "entities": entities,
        })
        if (i + 1) % 25 == 0:
            print(f"  v3 processed {i + 1}/100...")

    # 2. Run with v4 (ONNX backend)
    print("\nRunning v4 (ONNX backend) on LONG-TEST...")
    api.INFERENCE_BACKEND = "onnx"
    api._HF_PIPE = None  # Force re-init with ONNX
    api._get_hf_pipe_components()

    v4_results = []
    for i, item in enumerate(prompts):
        resp = api.sanitize_prompt(api.PromptRequest(text=item["text"]))
        entities = [
            {"entity_type": e.entity_type, "start": e.start, "end": e.end, "value": item["text"][e.start:e.end]}
            for e in resp.extracted_entities if e.entity_type == "PERSON"
        ]
        v4_results.append({
            "id": item["id"],
            "masked_text": resp.masked_text,
            "entities": entities,
        })
        if (i + 1) % 25 == 0:
            print(f"  v4 processed {i + 1}/100...")

    # 3. Compare identity
    print("\n" + "=" * 70)
    print("VERIFIKASI IDENTITAS PREDIKSI v4 VS v3 PADA LONG-TEST")
    print("=" * 70)

    entity_matches = 0
    masked_matches = 0
    mismatches = []

    for r3, r4 in zip(v3_results, v4_results):
        ent_match = (r3["entities"] == r4["entities"])
        mask_match = (r3["masked_text"] == r4["masked_text"])
        if ent_match:
            entity_matches += 1
        if mask_match:
            masked_matches += 1
        if not (ent_match and mask_match):
            mismatches.append({"id": r3["id"], "v3": r3, "v4": r4})

    print(f"Entitas PERSON Identik : {entity_matches} / {len(prompts)} ({entity_matches/len(prompts)*100:.2f}%)")
    print(f"Masked Text Identik    : {masked_matches} / {len(prompts)} ({masked_matches/len(prompts)*100:.2f}%)")
    print(f"Jumlah Ketidakcocokan  : {len(mismatches)}")
    print("=" * 70)

    assert entity_matches == len(prompts), f"Mismatch found in {len(mismatches)} prompts!"
    assert masked_matches == len(prompts), "Masked text mismatch found!"
    print("VERIFIKASI SUKSES: Prediksi v4 dan v3 pada LONG-TEST 100% IDENTIK!")

if __name__ == "__main__":
    verify_long_test_parity()
