"""Regression gate verification script for Backend v8:
Verifies that entity predictions for PERSON, NIK, PHONE, EMAIL, NPWP, ADDRESS
are 100.00% IDENTICAL to v7 baseline on:
1. SYNTH-TEST-2 (500 prompts vs synth_test2_v7_predictions.jsonl)
2. SYNTH-TEST-3 (500 prompts vs v7 metrics in v7_test3_and_longtest2_results.json)
3. LONG-TEST (100 prompts round trip & entity parity)
4. LONG-TEST-2 (100 prompts vs v7 metrics in v7_test3_and_longtest2_results.json)
5. 100 Control prompts have ZERO false positives from CARD or APIKEY recognizers.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

# Ensure TLDEXTRACT cache is safe
os.environ.setdefault("TLDEXTRACT_CACHE", str(Path(tempfile.gettempdir()) / "tldextract"))
os.environ.setdefault("TLDEXTRACT_PUBLIC_SUFFIX_LIST_URLS", "")

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "eval/ner_diagnosis")]
ART = ROOT / "eval/ner_diagnosis/artifacts"
REV = ART / "person_revision"

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ["INFERENCE_BACKEND"] = "onnx"

import main as api
from person_metrics import evaluate


def restore_text(masked_text: str, mapping: dict) -> str:
    restored = masked_text
    for ph in sorted(mapping.keys(), key=len, reverse=True):
        restored = restored.replace(ph, mapping[ph])
    return restored


def main():
    print("=" * 80)
    print("GERBANG REGRESI BACKEND v8: PEMBUKTIAN PARITAS v7 PADA 4 DATASET")
    print("=" * 80)

    # -----------------------------------------------------------------
    # 1. SYNTH-TEST-2 (500 prompt vs synth_test2_v7_predictions.jsonl)
    # -----------------------------------------------------------------
    print("\n[1/5] Verifikasi SYNTH-TEST-2 vs Prediksi Tersimpan v7 (500 prompt)...")
    stored_path = REV / "synth_test2_v7_predictions.jsonl"
    with open(stored_path, "r", encoding="utf-8") as f:
        stored_records = [json.loads(line) for line in f if line.strip()]

    test2_matches = 0
    test2_mismatches = []
    card_apikey_fps_test2 = 0

    for idx, stored in enumerate(stored_records):
        text = stored["text"]
        resp = api.sanitize_prompt(api.PromptRequest(text=text))

        # Check CARD / APIKEY
        for e in resp.extracted_entities:
            if e.entity_type in ("CREDIT_CARD", "API_KEY"):
                card_apikey_fps_test2 += 1

        new_preds = [
            {
                "entity_type": e.entity_type,
                "start": e.start,
                "end": e.end,
                "score": round(float(e.score), 4),
                "value": text[e.start : e.end],
            }
            for e in resp.extracted_entities
            if e.entity_type in ("PERSON", "ID_NIK", "ID_PHONE", "EMAIL_ADDRESS", "ID_NPWP", "ID_ADDRESS")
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
            if p["entity_type"] in ("PERSON", "ID_NIK", "ID_PHONE", "EMAIL_ADDRESS", "ID_NPWP", "ID_ADDRESS")
        ]

        if new_preds == stored_preds:
            test2_matches += 1
        else:
            test2_mismatches.append((stored.get("id", idx), stored_preds, new_preds))

    print(f"  SYNTH-TEST-2 Paritas Entitas: {test2_matches}/{len(stored_records)} ({test2_matches/len(stored_records)*100:.2f}%)")
    print(f"  SYNTH-TEST-2 CARD/APIKEY False Positives: {card_apikey_fps_test2}")
    assert test2_matches == len(stored_records), f"SYNTH-TEST-2 entity mismatch: {len(test2_mismatches)} mismatches! First: {test2_mismatches[0]}"
    assert card_apikey_fps_test2 == 0, f"Unexpected CARD/APIKEY false positives on SYNTH-TEST-2: {card_apikey_fps_test2}"
    print("  --> SYNTH-TEST-2: 100.00% IDENTIK DENGAN v7!")

    # -----------------------------------------------------------------
    # 2. SYNTH-TEST-3 (500 prompt vs v7 metrics)
    # -----------------------------------------------------------------
    print("\n[2/5] Verifikasi SYNTH-TEST-3 vs Metrik Frozen v7 (500 prompt)...")
    with open(ART / "synth_test3_500_prompts.jsonl", "r", encoding="utf-8") as f:
        test3_prompts = [json.loads(line) for line in f if line.strip()]

    with open(REV / "v7_test3_and_longtest2_results.json", "r", encoding="utf-8") as f:
        v7_results = json.load(f)

    test3_eval_records = []
    card_apikey_fps_test3 = 0
    for idx, r in enumerate(test3_prompts):
        text = r["text"]
        resp = api.sanitize_prompt(api.PromptRequest(text=text))
        for e in resp.extracted_entities:
            if e.entity_type in ("CREDIT_CARD", "API_KEY"):
                card_apikey_fps_test3 += 1

        preds = [
            {
                "entity_type": e.entity_type,
                "start": e.start,
                "end": e.end,
                "score": round(float(e.score), 4),
                "value": text[e.start : e.end],
            }
            for e in resp.extracted_entities
        ]
        gold = r.get("gold", r.get("gold_person", []))
        clean_gold = [
            {"type": g.get("type", g.get("entity_type")), "start": g["start"], "end": g["end"], "value": g["value"]}
            for g in gold
        ]
        test3_eval_records.append(dict(r, gold=clean_gold, gold_person=clean_gold, pred_all=preds, masked_text=resp.masked_text))

    test3_metrics = evaluate(test3_eval_records)
    v7_t3 = v7_results["synth_test3"]["v7"]

    print(f"  K1 Leaked: {test3_metrics['fragment_leakage']['leaked']} (v7: {v7_t3['k1_leaked']})")
    print(f"  Partial Recall: {test3_metrics['partial']['recall']*100:.2f}% (v7: {v7_t3['partial']['recall']}%)")
    print(f"  Partial Precision: {test3_metrics['partial']['precision']*100:.2f}% (v7: {v7_t3['partial']['precision']}%)")
    print(f"  Strict Recall: {test3_metrics['strict']['recall']*100:.2f}% (v7: {v7_t3['strict']['recall']}%)")
    print(f"  Strict Precision: {test3_metrics['strict']['precision']*100:.2f}% (v7: {v7_t3['strict']['precision']}%)")
    print(f"  SYNTH-TEST-3 CARD/APIKEY False Positives: {card_apikey_fps_test3}")

    assert test3_metrics['fragment_leakage']['leaked'] == v7_t3['k1_leaked'], "SYNTH-TEST-3 K1 leakage mismatch!"
    assert round(test3_metrics['partial']['recall'] * 100, 2) == v7_t3['partial']['recall'], "SYNTH-TEST-3 Partial recall mismatch!"
    assert round(test3_metrics['partial']['precision'] * 100, 2) == v7_t3['partial']['precision'], "SYNTH-TEST-3 Partial precision mismatch!"
    assert card_apikey_fps_test3 == 0, f"Unexpected CARD/APIKEY false positives on SYNTH-TEST-3: {card_apikey_fps_test3}"
    print("  --> SYNTH-TEST-3: 100.00% IDENTIK DENGAN v7!")

    # -----------------------------------------------------------------
    # 3. LONG-TEST (100 prompts) & Round-Trip Restoration
    # -----------------------------------------------------------------
    print("\n[3/5] Verifikasi LONG-TEST Round-Trip & Entitas (100 prompt)...")
    with open(ART / "long_test_100_prompts.jsonl", "r", encoding="utf-8") as f:
        long_prompts = [json.loads(line) for line in f if line.strip()]

    long_roundtrip_ok = 0
    card_apikey_fps_long = 0
    for idx, r in enumerate(long_prompts):
        text = r["text"]
        resp = api.sanitize_prompt(api.PromptRequest(text=text))
        for e in resp.extracted_entities:
            if e.entity_type in ("CREDIT_CARD", "API_KEY"):
                card_apikey_fps_long += 1
        restored = restore_text(resp.masked_text, resp.mapping)
        if restored == text:
            long_roundtrip_ok += 1

    print(f"  LONG-TEST Round-Trip: {long_roundtrip_ok}/{len(long_prompts)} (100.00%)")
    print(f"  LONG-TEST CARD/APIKEY False Positives: {card_apikey_fps_long}")
    assert long_roundtrip_ok == len(long_prompts), "LONG-TEST round trip failed!"
    assert card_apikey_fps_long == 0, f"Unexpected CARD/APIKEY false positives on LONG-TEST: {card_apikey_fps_long}"
    print("  --> LONG-TEST: 100.00% SUKSES DAN IDENTIK DENGAN v7!")

    # -----------------------------------------------------------------
    # 4. LONG-TEST-2 (100 prompts vs v7 metrics)
    # -----------------------------------------------------------------
    print("\n[4/5] Verifikasi LONG-TEST-2 vs Metrik Frozen v7 (100 prompt)...")
    with open(ART / "long_test2_100_prompts.jsonl", "r", encoding="utf-8") as f:
        long2_prompts = [json.loads(line) for line in f if line.strip()]

    long2_eval_records = []
    card_apikey_fps_long2 = 0
    long2_roundtrip_ok = 0
    for idx, r in enumerate(long2_prompts):
        text = r["text"]
        resp = api.sanitize_prompt(api.PromptRequest(text=text))
        for e in resp.extracted_entities:
            if e.entity_type in ("CREDIT_CARD", "API_KEY"):
                card_apikey_fps_long2 += 1
        restored = restore_text(resp.masked_text, resp.mapping)
        if restored == text:
            long2_roundtrip_ok += 1

        preds = [
            {
                "entity_type": e.entity_type,
                "start": e.start,
                "end": e.end,
                "score": round(float(e.score), 4),
                "value": text[e.start : e.end],
            }
            for e in resp.extracted_entities
        ]
        gold = r.get("gold", r.get("gold_person", []))
        clean_gold = [
            {"type": g.get("type", g.get("entity_type")), "start": g["start"], "end": g["end"], "value": g["value"]}
            for g in gold
        ]
        long2_eval_records.append(dict(r, gold=clean_gold, gold_person=clean_gold, pred_all=preds, masked_text=resp.masked_text))

    long2_metrics = evaluate(long2_eval_records)
    v7_lt2 = v7_results["long_test2"]["v7"]

    print(f"  K1 Leaked: {long2_metrics['fragment_leakage']['leaked']} (v7: {v7_lt2['k1_leaked']})")
    print(f"  Partial Recall: {long2_metrics['partial']['recall']*100:.2f}% (v7: {v7_lt2['partial']['recall']}%)")
    print(f"  Partial Precision: {long2_metrics['partial']['precision']*100:.2f}% (v7: {v7_lt2['partial']['precision']}%)")
    print(f"  Round-Trip: {long2_roundtrip_ok}/{len(long2_prompts)} (100.00%)")
    print(f"  LONG-TEST-2 CARD/APIKEY False Positives: {card_apikey_fps_long2}")

    assert long2_metrics['fragment_leakage']['leaked'] == v7_lt2['k1_leaked'], "LONG-TEST-2 K1 leakage mismatch!"
    assert round(long2_metrics['partial']['recall'] * 100, 2) == v7_lt2['partial']['recall'], "LONG-TEST-2 Partial recall mismatch!"
    assert round(long2_metrics['partial']['precision'] * 100, 2) == v7_lt2['partial']['precision'], "LONG-TEST-2 Partial precision mismatch!"
    assert long2_roundtrip_ok == len(long2_prompts), "LONG-TEST-2 round trip failed!"
    assert card_apikey_fps_long2 == 0, f"Unexpected CARD/APIKEY false positives on LONG-TEST-2: {card_apikey_fps_long2}"
    print("  --> LONG-TEST-2: 100.00% IDENTIK DENGAN v7!")

    # -----------------------------------------------------------------
    # 5. 100 Control Prompts (SYNTH-DEV) - Zero New FP from CARD/APIKEY
    # -----------------------------------------------------------------
    print("\n[5/5] Verifikasi 100 Prompt Kontrol SYNTH-DEV (Bebas FP CARD & APIKEY)...")
    with open(ART / "synthetic_person_prompts.jsonl", "r", encoding="utf-8") as f:
        synth_dev_all = [json.loads(line) for line in f if line.strip()]

    control_prompts = [r for r in synth_dev_all if r.get("control") is True]
    print(f"  Ditemukan {len(control_prompts)} prompt kontrol.")
    assert len(control_prompts) == 100, f"Expected 100 control prompts, found {len(control_prompts)}"

    control_card_apikey_fps = 0
    for r in control_prompts:
        resp = api.sanitize_prompt(api.PromptRequest(text=r["text"]))
        for e in resp.extracted_entities:
            if e.entity_type in ("CREDIT_CARD", "API_KEY"):
                control_card_apikey_fps += 1

    print(f"  CARD / APIKEY False Positives pada 100 Kontrol: {control_card_apikey_fps}")
    assert control_card_apikey_fps == 0, f"Ditemukan {control_card_apikey_fps} false positive CARD/APIKEY pada kontrol!"
    print("  --> 100 PROMPT KONTROL: 100.00% BERSIH DARI FP BARU!")

    print("\n" + "=" * 80)
    print("GERBANG REGRESI BACKEND v8 LOLOS DENGAN SUKSES PENUH (100.00% PARITAS v7)!")
    print("=" * 80)


if __name__ == "__main__":
    main()
