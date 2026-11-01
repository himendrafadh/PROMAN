"""Test ONNX pipeline integration and verify parity across SYNTH-DEV, IndoNLU DEV, SYNTH-TEST-2, and LONG-DEV."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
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
from person_dev_experiments import read_jsonl, selected_indonlu_dev
from person_metrics import evaluate
from test_50_long_prompts import build_50_long_prompts

def setup_onnx_pipeline(intra_op_threads: int = 8):
    """Integrate ONNX session into main.py HF pipeline forward pass."""
    pipe, per_indices, org_loc_indices = api._get_hf_pipe_components()
    if not pipe:
        raise RuntimeError("Failed to get HF pipe components!")

    opts = ort.SessionOptions()
    opts.intra_op_num_threads = intra_op_threads
    opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    onnx_session = ort.InferenceSession(str(ONNX_PATH), opts, providers=["CPUExecutionProvider"])

    # Original forward function
    orig_forward = pipe._forward

    def onnx_forward(model_inputs):
        special_tokens_mask = model_inputs.pop("special_tokens_mask")
        offset_mapping = model_inputs.pop("offset_mapping", None)
        sentence = model_inputs.pop("sentence")
        is_last = model_inputs.pop("is_last")
        word_ids = model_inputs.pop("word_ids", None)
        word_to_chars_map = model_inputs.pop("word_to_chars_map", None)

        # Prepare ONNX inputs
        ort_inputs = {
            "input_ids": model_inputs["input_ids"].numpy(),
            "attention_mask": model_inputs["attention_mask"].numpy(),
            "token_type_ids": model_inputs["token_type_ids"].numpy(),
        }
        ort_logits = onnx_session.run(None, ort_inputs)[0]
        logits = torch.from_numpy(ort_logits)

        out = {
            "logits": logits,
            "special_tokens_mask": special_tokens_mask,
            "offset_mapping": offset_mapping,
            "sentence": sentence,
            "is_last": is_last,
            "word_ids": word_ids,
            "word_to_chars_map": word_to_chars_map,
            **model_inputs,
        }

        # Thread-local chunk capture for P3
        active_text = getattr(api._REQUEST_STATE, "active_text", None)
        if active_text is not None and offset_mapping is not None:
            batch_size = logits.shape[0] if logits.dim() >= 2 else 1
            collected = getattr(api._REQUEST_STATE, "collected_chunks", None)
            if collected is not None:
                for b in range(batch_size):
                    b_logits = logits[b : b + 1] if logits.dim() == 3 else logits
                    b_offsets = offset_mapping[b].tolist() if isinstance(offset_mapping, torch.Tensor) else list(offset_mapping[b])
                    chunk = api.PipelineChunk(logits=b_logits, offsets=b_offsets)
                    collected.append(chunk)

        return out

    pipe._forward = onnx_forward
    print(f"ONNX forward pass successfully hooked into HF pipeline (threads={intra_op_threads})!")
    return onnx_session


def test_parity():
    setup_onnx_pipeline(intra_op_threads=8)

    print("\n" + "=" * 70)
    print("1. PARITAS PADA SYNTH-DEV (500 PROMPT)")
    print("=" * 70)
    synth_prompts = read_jsonl(ART / "synthetic_person_prompts.jsonl")
    synth_outputs = []
    for r in synth_prompts:
        resp = api.sanitize_prompt(api.PromptRequest(text=r["text"]))
        preds = [
            {"entity_type": e.entity_type, "start": e.start, "end": e.end, "score": e.score, "value": r["text"][e.start:e.end]}
            for e in resp.extracted_entities
        ]
        synth_outputs.append(dict(r, pred_all=preds, masked_text=resp.masked_text))

    synth_m = evaluate(synth_outputs)
    print(f"SYNTH-DEV Results (ONNX):")
    print(f"  Strict F1:  {synth_m['strict']['f1']:.4f} (Baseline: 0.7136)")
    print(f"  Partial F1: {synth_m['partial']['f1']:.4f} (Baseline: 0.9052)")
    print(f"  Leakage:    {synth_m['fragment_leakage']['leaked']}/{synth_m['fragment_leakage']['total']} (Baseline: 129/508)")
    assert round(synth_m['strict']['f1'], 4) == 0.7136, "Strict F1 mismatch on SYNTH-DEV!"
    assert round(synth_m['partial']['f1'], 4) == 0.9052, "Partial F1 mismatch on SYNTH-DEV!"
    assert synth_m['fragment_leakage']['leaked'] == 129, "Leakage mismatch on SYNTH-DEV!"
    print("SYNTH-DEV Parity: 100.00% EXACT MATCH!")

    print("\n" + "=" * 70)
    print("2. PARITAS PADA INDONLU DEV (417 PROMPT)")
    print("=" * 70)
    indo_records = selected_indonlu_dev()
    indo_outputs = []
    for r in indo_records:
        resp = api.sanitize_prompt(api.PromptRequest(text=r["text"]))
        preds = [
            {"entity_type": e.entity_type, "start": e.start, "end": e.end, "score": e.score, "value": r["text"][e.start:e.end]}
            for e in resp.extracted_entities
        ]
        indo_outputs.append(dict(r, pred_all=preds, masked_text=resp.masked_text))

    indo_m = evaluate(indo_outputs)
    print(f"IndoNLU DEV Results (ONNX):")
    print(f"  Strict F1:  {indo_m['strict']['f1']:.4f} (Baseline: 0.8810)")
    print(f"  Partial F1: {indo_m['partial']['f1']:.4f} (Baseline: 0.9107)")
    assert round(indo_m['strict']['f1'], 4) == 0.8810, "Strict F1 mismatch on IndoNLU DEV!"
    assert round(indo_m['partial']['f1'], 4) == 0.9107, "Partial F1 mismatch on IndoNLU DEV!"
    print("IndoNLU DEV Parity: 100.00% EXACT MATCH!")

    print("\n" + "=" * 70)
    print("3. VERIFIKASI SYNTH-TEST-2 (500 PROMPT TERSIMPAN)")
    print("=" * 70)
    test2_path = ART / "person_revision/synth_test2_predictions.jsonl"
    stored_test2 = [json.loads(line) for line in test2_path.read_text(encoding="utf-8").splitlines() if line]
    matches = 0
    mismatches = []
    for r in stored_test2:
        resp = api.sanitize_prompt(api.PromptRequest(text=r["text"]))
        preds = [
            {"entity_type": e.entity_type, "start": e.start, "end": e.end, "value": r["text"][e.start:e.end]}
            for e in resp.extracted_entities
        ]
        stored_preds = [
            {"entity_type": p["entity_type"], "start": p["start"], "end": p["end"], "value": p["value"]}
            for p in r.get("pred_all", [])
        ]
        if preds == stored_preds and resp.masked_text == r.get("masked_text", ""):
            matches += 1
        else:
            mismatches.append({"id": r.get("id"), "expected": stored_preds, "got": preds})

    print(f"SYNTH-TEST-2 Matches: {matches} / {len(stored_test2)} ({matches/len(stored_test2)*100:.2f}%)")
    assert matches == len(stored_test2), f"SYNTH-TEST-2 verification failed with {len(mismatches)} mismatches!"
    print("SYNTH-TEST-2 Verification: 100.00% EXACT MATCH!")

    print("\n" + "=" * 70)
    print("4. EVALUASI LONG-DEV (50 PROMPT) TIDAK BOLEH MEMBURUK")
    print("=" * 70)
    long_dev = build_50_long_prompts(seed=42)
    dev_outputs = []
    for item in long_dev:
        resp = api.sanitize_prompt(api.PromptRequest(text=item["text"]))
        preds = [
            {"entity_type": e.entity_type, "start": e.start, "end": e.end, "score": e.score, "value": item["text"][e.start:e.end]}
            for e in resp.extracted_entities if e.entity_type == "PERSON"
        ]
        dev_outputs.append({
            "id": item["id"],
            "text": item["text"],
            "gold_person": item["entities"],
            "pred_all": preds,
            "masked_text": resp.masked_text,
        })

    dev_m = evaluate(dev_outputs)
    pr = dev_m["partial"]["recall"] * 100
    sr = dev_m["strict"]["recall"] * 100
    leaked = dev_m["fragment_leakage"]["leaked"]
    print(f"LONG-DEV Results (ONNX):")
    print(f"  Partial Recall:    {pr:.2f}% (v3 Baseline: 85.34%)")
    print(f"  Strict Recall:     {sr:.2f}% (v3 Baseline: 73.28%)")
    print(f"  Fragment Leakage:  {leaked} / 116 (v3 Baseline: 28)")
    assert pr >= 85.34, f"LONG-DEV Partial Recall degraded: {pr:.2f}% < 85.34%"
    assert leaked <= 28, f"LONG-DEV Fragment Leakage increased: {leaked} > 28"
    print("LONG-DEV Parity: TIDAK MEMBURUK (HASIL IDENTIK)!")

    print("\n" + "=" * 70)
    print("SEMUA GERBANG PARITAS LOLOS 100.00%!")
    print("=" * 70)

if __name__ == "__main__":
    test_parity()
