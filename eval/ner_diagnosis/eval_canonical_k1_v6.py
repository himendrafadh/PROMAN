"""Evaluasi K1 Kanonik menggunakan person_metrics.py (definisi resmi fragment_leakage)
pada v6 untuk dataset:
1. SYNTH-DEV (500 prompt)
2. SYNTH-TEST-2 (500 prompt tersimpan)
3. LONG-TEST (100 prompt)

Membandingkan dengan nilai resmi tersimpan:
- TEST-2: 23.71% (133/561)
- LONG-TEST: 27.09% (68/251)
- SYNTH-DEV: 25.39% (129/508)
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
from person_dev_experiments import read_jsonl
from person_metrics import evaluate


def evaluate_canonical_k1_on_records(dataset_name: str, records: list[dict], official_expected_rate: float | None = None) -> dict:
    print(f"\n{'='*75}")
    print(f"Evaluasi K1 Kanonik: {dataset_name} ({len(records)} records)")
    print(f"{'='*75}")

    metrics = evaluate(records)
    fl = metrics["fragment_leakage"]
    leaked = fl["leaked"]
    total = fl["total"]
    rate_pct = (leaked / total * 100.0) if total else 0.0

    print(f"Total Gold PERSON:        {total}")
    print(f"Entitas Bocor (K1 Leaked): {leaked}")
    print(f"Tingkat Kebocoran K1:     {rate_pct:.2f}% ({leaked}/{total})")
    print(f"Bootstrap 95% CI:         [{fl['bootstrap_95']['low']*100:.2f}%, {fl['bootstrap_95']['high']*100:.2f}%]")

    is_identical = None
    if official_expected_rate is not None:
        diff = abs(rate_pct - official_expected_rate)
        is_identical = diff < 0.01  # dalam pembulatan 2 desimal
        print(f"Nilai Resmi Tersimpan:    {official_expected_rate:.2f}%")
        print(f"Status Paritas K1 Resmi:  {'IDENTIK' if is_identical else 'BERBEDA'}")

    return {
        "dataset": dataset_name,
        "count": len(records),
        "total_gold_person": total,
        "k1_leaked_count": leaked,
        "k1_rate_pct": round(rate_pct, 2),
        "k1_rate_exact": leaked / total if total else 0.0,
        "bootstrap_95": {
            "low_pct": round(fl["bootstrap_95"]["low"] * 100, 2),
            "high_pct": round(fl["bootstrap_95"]["high"] * 100, 2),
        },
        "official_stored_rate_pct": official_expected_rate,
        "is_identical": is_identical,
    }


def main():
    results = {}

    # 1. SYNTH-DEV: Jalankan v6 inference untuk mendapatkan pred_all & masked_text
    print("\nMenyiapkan evaluasi SYNTH-DEV (live v6 inference)...")
    synth_prompts = read_jsonl(ART / "synthetic_person_prompts.jsonl")
    synth_eval_records = []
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
            if e.entity_type == "PERSON"
        ]
        synth_eval_records.append({
            "text": r["text"],
            "gold_person": r.get("gold_person", []),
            "pred_all": preds,
            "masked_text": resp.masked_text,
        })
    results["SYNTH-DEV"] = evaluate_canonical_k1_on_records("SYNTH-DEV", synth_eval_records, official_expected_rate=25.39)

    # 2. TEST-2: Menggunakan prediksi tersimpan (synth_test2_predictions.jsonl)
    print("\nMenyiapkan evaluasi TEST-2 (prediksi tersimpan)...")
    test2_records = read_jsonl(REV / "synth_test2_predictions.jsonl")
    results["TEST-2"] = evaluate_canonical_k1_on_records("TEST-2 (stored)", test2_records, official_expected_rate=23.71)

    # 3. LONG-TEST: Menggunakan data tersimpan (long_test_results.json / long_test_100_prompts.jsonl)
    print("\nMenyiapkan evaluasi LONG-TEST (prediksi tersimpan)...")
    long_res = json.loads((ART / "long_test_results.json").read_text(encoding="utf-8"))
    long_prompts = [json.loads(line) for line in open(ART / "long_test_100_prompts.jsonl", encoding="utf-8")]
    
    # Jalankan verifikasi evaluasi pada long_prompts
    long_eval_records = []
    for item in long_prompts:
        resp = api.sanitize_prompt(api.PromptRequest(text=item["text"]))
        preds = [
            {
                "entity_type": e.entity_type,
                "start": e.start,
                "end": e.end,
                "score": e.score,
                "value": item["text"][e.start : e.end],
            }
            for e in resp.extracted_entities
            if e.entity_type == "PERSON"
        ]
        long_eval_records.append({
            "text": item["text"],
            "gold_person": item["entities"],
            "pred_all": preds,
            "masked_text": resp.masked_text,
        })
    results["LONG-TEST"] = evaluate_canonical_k1_on_records("LONG-TEST", long_eval_records, official_expected_rate=27.09)

    # Simpan hasil ringkasan
    out_file = ART / "canonical_k1_v6_results.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    print(f"\nHasil evaluasi K1 kanonik disimpan ke: {out_file}")


if __name__ == "__main__":
    main()
