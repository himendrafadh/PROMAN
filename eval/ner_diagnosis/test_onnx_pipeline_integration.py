"""Test ONNX pipeline integration and verify parity ONNX vs PyTorch on pipeline v7.
Verifies that entity outputs and masked text are identical between ONNX and PyTorch backends across:
- SYNTH-DEV
- IndoNLU DEV
- SYNTH-TEST-2
- LONG-DEV
"""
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
    """Ensure ONNX session is loaded and available for inference."""
    api.INFERENCE_BACKEND = "onnx"
    api.ONNX_INTRA_OP_THREADS = intra_op_threads
    pipe, per_indices, org_loc_indices = api._get_hf_pipe_components()
    if not pipe:
        raise RuntimeError("Failed to get HF pipe components!")
    return api._ONNX_SESSION


def verify_dataset_backend_parity(records, dataset_name: str, limit: int | None = 50):
    """Run PyTorch and ONNX backends on records and assert 100% exact entity parity."""
    if limit is not None and limit > 0:
        test_records = records[:limit]
    else:
        test_records = records

    print(f"\n--- Menguji Paritas {dataset_name} ({len(test_records)} prompt) ---")

    # 1. PyTorch backend run
    api.INFERENCE_BACKEND = "pytorch"
    pt_results = []
    for r in test_records:
        text = r["text"]
        resp_pt = api.sanitize_prompt(api.PromptRequest(text=text))
        preds = [
            {
                "entity_type": e.entity_type,
                "start": e.start,
                "end": e.end,
                "score": float(e.score),
                "value": text[e.start : e.end],
            }
            for e in resp_pt.extracted_entities
        ]
        pt_results.append({
            "id": r.get("id"),
            "text": text,
            "pred_all": preds,
            "masked_text": resp_pt.masked_text,
            "gold": r.get("gold", r.get("gold_person", r.get("entities", []))),
        })

    # 2. ONNX backend run
    api.INFERENCE_BACKEND = "onnx"
    onnx_results = []
    for r in test_records:
        text = r["text"]
        resp_onnx = api.sanitize_prompt(api.PromptRequest(text=text))
        preds = [
            {
                "entity_type": e.entity_type,
                "start": e.start,
                "end": e.end,
                "score": float(e.score),
                "value": text[e.start : e.end],
            }
            for e in resp_onnx.extracted_entities
        ]
        onnx_results.append({
            "id": r.get("id"),
            "text": text,
            "pred_all": preds,
            "masked_text": resp_onnx.masked_text,
            "gold": r.get("gold", r.get("gold_person", r.get("entities", []))),
        })

    # 3. Verify exact match per prompt
    mismatches = []
    max_score_diff = 0.0

    for i, (pt_item, onnx_item) in enumerate(zip(pt_results, onnx_results)):
        pt_spans = [(p["entity_type"], p["start"], p["end"], p["value"]) for p in pt_item["pred_all"]]
        onnx_spans = [(p["entity_type"], p["start"], p["end"], p["value"]) for p in onnx_item["pred_all"]]

        if pt_spans != onnx_spans or pt_item["masked_text"] != onnx_item["masked_text"]:
            mismatches.append({
                "idx": i,
                "id": pt_item["id"],
                "pt_spans": pt_spans,
                "onnx_spans": onnx_spans,
                "pt_masked": pt_item["masked_text"],
                "onnx_masked": onnx_item["masked_text"],
            })
        else:
            for p_pt, p_on in zip(pt_item["pred_all"], onnx_item["pred_all"]):
                diff = abs(p_pt["score"] - p_on["score"])
                if diff > max_score_diff:
                    max_score_diff = diff

    match_count = len(test_records) - len(mismatches)
    match_pct = (match_count / len(test_records)) * 100.0
    print(f"  Paritas Entitas: {match_count}/{len(test_records)} ({match_pct:.2f}%)")
    print(f"  Selisih Skor Maksimum: {max_score_diff:.6e}")

    assert len(mismatches) == 0, (
        f"{dataset_name} paritas backend gagal dengan {len(mismatches)} selisih! "
        f"Contoh pertama: {mismatches[0]}"
    )
    assert max_score_diff < 1e-2, f"Selisih skor float terlalu besar: {max_score_diff}"

    # 4. Standardize gold and assert metric parity if gold available
    eval_pt = []
    eval_onnx = []
    for pt_item, onnx_item in zip(pt_results, onnx_results):
        clean_gold = []
        for g in pt_item["gold"]:
            if isinstance(g, dict):
                t = g.get("type", g.get("entity_type", "PERSON"))
                clean_gold.append({"type": t, "start": g["start"], "end": g["end"], "value": g["value"]})
            elif isinstance(g, (list, tuple)) and len(g) >= 4:
                clean_gold.append({"type": g[2], "start": g[0], "end": g[1], "value": g[3]})
        eval_pt.append(dict(pt_item, gold=clean_gold, gold_person=clean_gold))
        eval_onnx.append(dict(onnx_item, gold=clean_gold, gold_person=clean_gold))

    if eval_pt and any(len(x["gold"]) > 0 for x in eval_pt):
        m_pt = evaluate(eval_pt, n_boot=1)
        m_onnx = evaluate(eval_onnx, n_boot=1)
        print(f"  Strict F1:  ONNX={m_onnx['strict']['f1']:.4f} | PT={m_pt['strict']['f1']:.4f}")
        print(f"  Partial F1: ONNX={m_onnx['partial']['f1']:.4f} | PT={m_pt['partial']['f1']:.4f}")
        print(f"  Leakage:    ONNX={m_onnx['fragment_leakage']['leaked']} | PT={m_pt['fragment_leakage']['leaked']}")
        assert round(m_pt["strict"]["f1"], 4) == round(m_onnx["strict"]["f1"], 4), "Metrik Strict F1 berbeda antar backend!"
        assert round(m_pt["partial"]["f1"], 4) == round(m_onnx["partial"]["f1"], 4), "Metrik Partial F1 berbeda antar backend!"
        assert m_pt["fragment_leakage"]["leaked"] == m_onnx["fragment_leakage"]["leaked"], "Metrik kebocoran berbeda antar backend!"

    print(f"  Paritas {dataset_name}: 100.00% EXACT MATCH IDENTIK!")
    return match_count


def test_parity():
    """Pytest entrypoint for ONNX vs PyTorch backend parity on pipeline v7."""
    setup_onnx_pipeline(intra_op_threads=8)
    limit = int(os.environ.get("ONNX_PARITY_LIMIT", "50"))
    if os.environ.get("ONNX_PARITY_FULL", "0") == "1":
        limit = None

    print("\n" + "=" * 70)
    print("UJI PARITAS ONNX VS PYTORCH PADA PIPELINE V7")
    print("=" * 70)

    # 1. SYNTH-DEV
    synth_prompts = read_jsonl(ART / "synthetic_person_prompts.jsonl")
    verify_dataset_backend_parity(synth_prompts, "SYNTH-DEV", limit=limit)

    # 2. IndoNLU DEV
    indo_records = selected_indonlu_dev()
    verify_dataset_backend_parity(indo_records, "IndoNLU DEV", limit=limit)

    # 3. SYNTH-TEST-2
    test2_prompts = [json.loads(line) for line in open(ART / "synth_test2_frozen.jsonl", encoding="utf-8") if line.strip()]
    verify_dataset_backend_parity(test2_prompts, "SYNTH-TEST-2", limit=limit)

    # 4. LONG-DEV
    long_dev = build_50_long_prompts(seed=42)
    long_limit = min(limit, 25) if limit else None
    verify_dataset_backend_parity(long_dev, "LONG-DEV", limit=long_limit)

    # Restore default backend
    api.INFERENCE_BACKEND = "onnx"

    print("\n" + "=" * 70)
    print("SEMUA GERBANG PARITAS ONNX VS PYTORCH V7 LOLOS 100.00% IDENTIK!")
    print("=" * 70)


if __name__ == "__main__":
    test_parity()
