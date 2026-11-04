"""Evaluate secrets detection (CREDIT_CARD and API_KEY) on frozen 300-prompt test set (B1).

Dataset: eval/ner_diagnosis/artifacts/secrets_eval_300.jsonl
Manifest: eval/ner_diagnosis/artifacts/secrets_eval_manifest.json

Evaluates ONCE.
Reports Recall, Precision, and Wilson 95% Confidence Intervals.
Outputs reports/secrets_300_results.json.
"""
from __future__ import annotations

import json
import math
import os
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "eval/ner_diagnosis")]

os.environ.setdefault("TLDEXTRACT_CACHE", str(Path(tempfile.gettempdir()) / "tldextract"))
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ["INFERENCE_BACKEND"] = "onnx"

import main as api

TARGET_SECRET_TYPES = {"CREDIT_CARD", "API_KEY"}


def wilson_ci(k: int, n: int, z: float = 1.95996) -> tuple[float, float]:
    """Calculate Wilson score 95% confidence interval in percentage [0, 100]."""
    if n == 0:
        return 0.0, 0.0
    p = k / n
    denom = 1 + z**2 / n
    centre = (p + z**2 / (2 * n)) / denom
    spread = z * math.sqrt((p * (1 - p) / n + z**2 / (4 * n**2))) / denom
    return max(0.0, (centre - spread) * 100.0), min(100.0, (centre + spread) * 100.0)


def overlaps(s1: tuple[int, int], s2: tuple[int, int]) -> bool:
    return max(s1[0], s2[0]) < min(s1[1], s2[1])


def main():
    dataset_path = ROOT / "eval" / "ner_diagnosis" / "artifacts" / "secrets_eval_300.jsonl"
    manifest_path = ROOT / "eval" / "ner_diagnosis" / "artifacts" / "secrets_eval_manifest.json"

    assert dataset_path.exists(), f"Missing dataset: {dataset_path}"
    assert manifest_path.exists(), f"Missing manifest: {manifest_path}"

    prompts = [json.loads(line) for line in dataset_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    print(f"Loaded {len(prompts)} prompts from {dataset_path.name}")

    # Warmup
    api.sanitize_prompt(api.PromptRequest(text="Tes API key sk-123456789012345678901234."))

    # Stats tracking
    stats: dict[str, Any] = {
        "CREDIT_CARD": {"tp": 0, "fp": 0, "fn": 0, "gold_total": 0, "pred_total": 0},
        "API_KEY": {"tp": 0, "fp": 0, "fn": 0, "gold_total": 0, "pred_total": 0},
    }

    negative_fp_counts: dict[str, int] = {}
    detailed_records = []

    for prompt in prompts:
        pid = prompt["id"]
        group = prompt["group"]
        text = prompt["text"]
        gold_entities = prompt["gold"]

        for g in gold_entities:
            gtype = g["entity_type"]
            if gtype in stats:
                stats[gtype]["gold_total"] += 1

        resp = api.sanitize_prompt(api.PromptRequest(text=text))
        secret_preds = [
            e for e in resp.extracted_entities
            if e.entity_type in TARGET_SECRET_TYPES
        ]

        for p in secret_preds:
            if p.entity_type in stats:
                stats[p.entity_type]["pred_total"] += 1

        # Match gold to pred
        matched_preds = set()
        for g in gold_entities:
            gtype = g["entity_type"]
            gspan = (g["start"], g["end"])
            matched = False
            for p_idx, p in enumerate(secret_preds):
                if p.entity_type == gtype and p_idx not in matched_preds:
                    pspan = (p.start, p.end)
                    if pspan == gspan or overlaps(pspan, gspan):
                        matched = True
                        matched_preds.add(p_idx)
                        stats[gtype]["tp"] += 1
                        break
            if not matched:
                stats[gtype]["fn"] += 1

        # Unmatched preds are false positives
        for p_idx, p in enumerate(secret_preds):
            if p_idx not in matched_preds:
                stats[p.entity_type]["fp"] += 1
                if group.startswith("negative"):
                    negative_fp_counts[group] = negative_fp_counts.get(group, 0) + 1

        detailed_records.append({
            "id": pid,
            "group": group,
            "gold_count": len(gold_entities),
            "secret_pred_count": len(secret_preds),
            "blocked": resp.blocked,
            "block_reason": resp.block_reason,
            "preds": [{"type": e.entity_type, "val": text[e.start:e.end]} for e in secret_preds],
        })

    # Calculations
    print("\n" + "=" * 90)
    print("SECRETS EVALUATION RESULTS (300 PROMPTS)")
    print("=" * 90)
    print(f"{'Entity Type':<15} | {'Gold':<5} | {'Pred':<5} | {'TP':<4} | {'FP':<4} | {'FN':<4} | {'Recall (95% CI)':<22} | {'Precision (95% CI)':<22}")
    print("-" * 90)

    summary_results = {}
    total_gold = sum(stats[t]["gold_total"] for t in stats)
    total_tp = sum(stats[t]["tp"] for t in stats)
    total_fp = sum(stats[t]["fp"] for t in stats)
    total_fn = sum(stats[t]["fn"] for t in stats)
    total_pred = sum(stats[t]["pred_total"] for t in stats)

    for etype in ["CREDIT_CARD", "API_KEY"]:
        s = stats[etype]
        rec = (s["tp"] / s["gold_total"] * 100.0) if s["gold_total"] > 0 else 0.0
        rec_ci = wilson_ci(s["tp"], s["gold_total"])

        prec = (s["tp"] / s["pred_total"] * 100.0) if s["pred_total"] > 0 else 100.0
        prec_ci = wilson_ci(s["tp"], s["pred_total"]) if s["pred_total"] > 0 else (100.0, 100.0)

        rec_str = f"{rec:5.1f}% [{rec_ci[0]:4.1f}%, {rec_ci[1]:4.1f}%]"
        prec_str = f"{prec:5.1f}% [{prec_ci[0]:4.1f}%, {prec_ci[1]:4.1f}%]"

        print(f"{etype:<15} | {s['gold_total']:<5} | {s['pred_total']:<5} | {s['tp']:<4} | {s['fp']:<4} | {s['fn']:<4} | {rec_str:<22} | {prec_str:<22}")

        summary_results[etype] = {
            "gold_total": s["gold_total"],
            "pred_total": s["pred_total"],
            "tp": s["tp"],
            "fp": s["fp"],
            "fn": s["fn"],
            "recall_pct": round(rec, 2),
            "recall_wilson_ci95": [round(rec_ci[0], 2), round(rec_ci[1], 2)],
            "precision_pct": round(prec, 2),
            "precision_wilson_ci95": [round(prec_ci[0], 2), round(prec_ci[1], 2)],
        }

    overall_rec = (total_tp / total_gold * 100.0) if total_gold > 0 else 0.0
    overall_rec_ci = wilson_ci(total_tp, total_gold)
    overall_prec = (total_tp / total_pred * 100.0) if total_pred > 0 else 100.0
    overall_prec_ci = wilson_ci(total_tp, total_pred) if total_pred > 0 else (100.0, 100.0)

    print("-" * 90)
    print(f"{'OVERALL SECRETS':<15} | {total_gold:<5} | {total_pred:<5} | {total_tp:<4} | {total_fp:<4} | {total_fn:<4} | {overall_rec:5.1f}% [{overall_rec_ci[0]:4.1f}%, {overall_rec_ci[1]:4.1f}%] | {overall_prec:5.1f}% [{overall_prec_ci[0]:4.1f}%, {overall_prec_ci[1]:4.1f}%]")
    print("=" * 90)

    print(f"\nNegative Controls (100 prompts) False Positives: {total_fp} / 100")
    if negative_fp_counts:
        for grp, cnt in sorted(negative_fp_counts.items()):
            print(f"  {grp}: {cnt} false positives")
    else:
        print("  Zero false positives across all 100 negative controls (100% specificity)!")

    out_file = ROOT / "reports" / "secrets_300_results.json"
    report_data = {
        "dataset": "secrets_eval_300.jsonl",
        "dataset_sha256": json.loads(manifest_path.read_text())["sha256"],
        "evaluated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "summary": summary_results,
        "overall": {
            "total_gold": total_gold,
            "total_pred": total_pred,
            "total_tp": total_tp,
            "total_fp": total_fp,
            "total_fn": total_fn,
            "recall_pct": round(overall_rec, 2),
            "recall_wilson_ci95": [round(overall_rec_ci[0], 2), round(overall_rec_ci[1], 2)],
            "precision_pct": round(overall_prec, 2),
            "precision_wilson_ci95": [round(overall_prec_ci[0], 2), round(overall_prec_ci[1], 2)],
            "negative_controls_fp_count": total_fp,
            "negative_controls_specificity_pct": round((100 - total_fp) / 100 * 100.0, 2),
        },
        "negative_fp_breakdown": negative_fp_counts,
    }
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(report_data, f, indent=2)
    print(f"\nReport written to: {out_file}")


if __name__ == "__main__":
    main()
