"""One-shot evaluation of Backend v8 on frozen NPWP dataset (eval/ner_diagnosis/artifacts/npwp_frozen_dataset.jsonl).

Evaluates:
- 15-digit dot-dash (30)
- 15-digit spaces (30)
- 15-digit dots/hyphens (30)
- 16-digit spaces (30)
- 16-digit dots (30)
- 16-digit hyphens (30)
- collision_controls (30): ensures no cross-contamination between NPWP, NIK, and PHONE.
Outputs reports/npwp_evaluation_report.json.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT)]

os.environ.setdefault("TLDEXTRACT_CACHE", str(Path(tempfile.gettempdir()) / "tldextract"))
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

import main as api

ART = ROOT / "eval/ner_diagnosis/artifacts"
NPWP_DATASET = ART / "npwp_frozen_dataset.jsonl"


def main():
    print("=" * 80)
    print("ONE-SHOT EVALUATION ON FROZEN NPWP DATASET (210 PROMPTS)")
    print("=" * 80)

    with open(NPWP_DATASET, "r", encoding="utf-8") as f:
        prompts = [json.loads(line) for line in f if line.strip()]

    print(f"Loaded {len(prompts)} prompts from {NPWP_DATASET.name}.")

    category_stats = {}
    collision_errors = []
    overall_npwp_gold = 0
    overall_npwp_detected = 0
    overall_npwp_matched = 0

    for p in prompts:
        cat = p["category"]
        if cat not in category_stats:
            category_stats[cat] = {
                "total_prompts": 0,
                "gold_npwp_count": 0,
                "detected_npwp_count": 0,
                "correct_npwp_count": 0,
                "gold_nik_count": 0,
                "detected_nik_count": 0,
                "correct_nik_count": 0,
                "gold_phone_count": 0,
                "detected_phone_count": 0,
                "correct_phone_count": 0,
            }

        stats = category_stats[cat]
        stats["total_prompts"] += 1

        text = p["text"]
        resp = api.sanitize_prompt(api.PromptRequest(text=text))
        extracted = resp.extracted_entities

        # Group gold entities by type
        gold_npwp = [g for g in p["gold"] if g["entity_type"] == "ID_NPWP"]
        gold_nik = [g for g in p["gold"] if g["entity_type"] == "ID_NIK"]
        gold_phone = [g for g in p["gold"] if g["entity_type"] == "ID_PHONE"]

        stats["gold_npwp_count"] += len(gold_npwp)
        stats["gold_nik_count"] += len(gold_nik)
        stats["gold_phone_count"] += len(gold_phone)

        overall_npwp_gold += len(gold_npwp)

        # Extracted entities
        det_npwp = [e for e in extracted if e.entity_type == "ID_NPWP"]
        det_nik = [e for e in extracted if e.entity_type == "ID_NIK"]
        det_phone = [e for e in extracted if e.entity_type == "ID_PHONE"]

        stats["detected_npwp_count"] += len(det_npwp)
        stats["detected_nik_count"] += len(det_nik)
        stats["detected_phone_count"] += len(det_phone)

        overall_npwp_detected += len(det_npwp)

        # Check NPWP matches
        for g in gold_npwp:
            matched = any(
                e.start == g["start"] and e.end == g["end"]
                for e in det_npwp
            )
            if matched:
                stats["correct_npwp_count"] += 1
                overall_npwp_matched += 1
            else:
                collision_errors.append({
                    "id": p["id"],
                    "category": cat,
                    "expected_npwp": g["value"],
                    "extracted": [(e.entity_type, text[e.start:e.end]) for e in extracted],
                })

        # Check collision on NIK / PHONE
        for g in gold_nik:
            if any(e.start == g["start"] and e.end == g["end"] for e in det_nik):
                stats["correct_nik_count"] += 1
            # Check if mistakenly labeled as NPWP
            if any(e.start == g["start"] and e.end == g["end"] for e in det_npwp):
                collision_errors.append({
                    "id": p["id"],
                    "error": "NIK misclassified as NPWP",
                    "value": g["value"],
                })

        for g in gold_phone:
            if any(e.start == g["start"] and e.end == g["end"] for e in det_phone):
                stats["correct_phone_count"] += 1
            # Check if mistakenly labeled as NPWP
            if any(e.start == g["start"] and e.end == g["end"] for e in det_npwp):
                collision_errors.append({
                    "id": p["id"],
                    "error": "PHONE misclassified as NPWP",
                    "value": g["value"],
                })

    print("\n" + "=" * 90)
    print("NPWP FROZEN BENCHMARK RESULTS PER FORMAT:")
    print("=" * 90)
    print(f"{'Category':<24} | {'Gold NPWP':<10} | {'Detected':<10} | {'Correct':<10} | {'Recall':<10} | {'Precision':<10}")
    print("-" * 90)

    report = {
        "dataset": "NPWP_EVAL_FROZEN_210",
        "total_prompts": len(prompts),
        "total_gold_npwp": overall_npwp_gold,
        "total_detected_npwp": overall_npwp_detected,
        "total_correct_npwp": overall_npwp_matched,
        "overall_npwp_recall_pct": round(overall_npwp_matched / overall_npwp_gold * 100.0, 2) if overall_npwp_gold else 100.0,
        "overall_npwp_precision_pct": round(overall_npwp_matched / overall_npwp_detected * 100.0, 2) if overall_npwp_detected else 100.0,
        "categories": {},
        "collision_errors_count": len(collision_errors),
        "collision_errors": collision_errors,
    }

    for cat, s in category_stats.items():
        k_gold = s["gold_npwp_count"]
        k_det = s["detected_npwp_count"]
        k_cor = s["correct_npwp_count"]
        rec = (k_cor / k_gold * 100.0) if k_gold else 100.0
        prec = (k_cor / k_det * 100.0) if k_det else 100.0
        print(f"{cat:<24} | {k_gold:>9}  | {k_det:>8}  | {k_cor:>8}  | {rec:>6.2f}%    | {prec:>6.2f}%")

        report["categories"][cat] = {
            "total_prompts": s["total_prompts"],
            "gold_npwp": k_gold,
            "detected_npwp": k_det,
            "correct_npwp": k_cor,
            "npwp_recall_pct": round(rec, 2),
            "npwp_precision_pct": round(prec, 2),
            "gold_nik": s["gold_nik_count"],
            "correct_nik": s["correct_nik_count"],
            "gold_phone": s["gold_phone_count"],
            "correct_phone": s["correct_phone_count"],
        }

    print("-" * 90)
    print(f"OVERALL NPWP RECALL:    {report['overall_npwp_recall_pct']}% ({overall_npwp_matched}/{overall_npwp_gold})")
    print(f"OVERALL NPWP PRECISION: {report['overall_npwp_precision_pct']}% ({overall_npwp_matched}/{overall_npwp_detected})")
    print(f"COLLISION ERRORS:       {len(collision_errors)}")
    print("=" * 90)

    out_file = ROOT / "reports" / "npwp_evaluation_report.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(f"Saved evaluation report to: {out_file}")


if __name__ == "__main__":
    main()
