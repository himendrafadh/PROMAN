"""Evaluation of current production pipeline on frozen format variation test set v2 (A7 / S7).

Frozen test set: eval/ner_diagnosis/artifacts/format_variation_test_v2.jsonl
Evaluates ONCE. Reports recall per category with Wilson 95% CI and latency.
Does NOT tune or modify detection code.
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
    dataset_path = ROOT / "eval" / "ner_diagnosis" / "artifacts" / "format_variation_test_v2.jsonl"
    manifest_path = ROOT / "eval" / "ner_diagnosis" / "artifacts" / "format_variation_manifest_v2.json"

    assert dataset_path.exists(), f"Missing dataset: {dataset_path}"
    assert manifest_path.exists(), f"Missing manifest: {manifest_path}"

    prompts = [json.loads(line) for line in dataset_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    print(f"Loaded {len(prompts)} prompts from {dataset_path.name}")

    # Warmup
    api.sanitize_prompt(api.PromptRequest(text="Budi Santoso tinggal di Jakarta dan nomor 081234567890."))

    categories = sorted(set(p["category"] for p in prompts))
    category_stats: dict[str, dict[str, Any]] = {
        cat: {
            "prompt_count": 0,
            "gold_entities": 0,
            "recalled_partial": 0,
            "recalled_strict": 0,
            "latencies": [],
            "per_entity_type": {},
        }
        for cat in categories
    }

    detailed_records = []

    for idx, prompt in enumerate(prompts):
        cat = prompt["category"]
        text = prompt["text"]
        gold_entities = prompt["gold"]

        t0 = time.perf_counter()
        resp = api.sanitize_prompt(api.PromptRequest(text=text))
        lat_ms = (time.perf_counter() - t0) * 1000.0

        preds = [
            {
                "entity_type": e.entity_type,
                "start": e.start,
                "end": e.end,
                "score": float(e.score),
                "value": text[e.start:e.end],
            }
            for e in resp.extracted_entities
        ]

        stat = category_stats[cat]
        stat["prompt_count"] += 1
        stat["gold_entities"] += len(gold_entities)
        stat["latencies"].append(lat_ms)

        # Check recall for each gold entity
        matched_gold_partial = 0
        matched_gold_strict = 0
        gold_match_details = []

        for g in gold_entities:
            gtype = g["entity_type"]
            gspan = (g["start"], g["end"])

            if gtype not in stat["per_entity_type"]:
                stat["per_entity_type"][gtype] = {"gold": 0, "partial": 0, "strict": 0}
            stat["per_entity_type"][gtype]["gold"] += 1

            # Find matching pred
            strict_hit = False
            partial_hit = False
            for p in preds:
                if p["entity_type"] == gtype:
                    pspan = (p["start"], p["end"])
                    if pspan == gspan:
                        strict_hit = True
                        partial_hit = True
                        break
                    elif overlaps(pspan, gspan):
                        partial_hit = True

            if partial_hit:
                matched_gold_partial += 1
                stat["per_entity_type"][gtype]["partial"] += 1
            if strict_hit:
                matched_gold_strict += 1
                stat["per_entity_type"][gtype]["strict"] += 1

            gold_match_details.append({
                "gold": g,
                "partial_hit": partial_hit,
                "strict_hit": strict_hit,
            })

        stat["recalled_partial"] += matched_gold_partial
        stat["recalled_strict"] += matched_gold_strict

        detailed_records.append({
            "id": prompt["id"],
            "category": cat,
            "latency_ms": lat_ms,
            "gold_count": len(gold_entities),
            "pred_count": len(preds),
            "matched_partial": matched_gold_partial,
            "matched_strict": matched_gold_strict,
            "gold_matches": gold_match_details,
            "predictions": preds,
        })

    # Summary table
    print("\n" + "=" * 95)
    print(f"{'Category':<24} | {'Prompts':<7} | {'Gold':<5} | {'Strict Recall (95% CI)':<26} | {'Partial Recall':<15} | {'Median Lat (ms)':<15}")
    print("-" * 95)

    summary_results = {}
    for cat in categories:
        s = category_stats[cat]
        g = s["gold_entities"]
        sr = s["recalled_strict"]
        pr = s["recalled_partial"]

        sr_pct = (sr / g * 100.0) if g > 0 else 0.0
        pr_pct = (pr / g * 100.0) if g > 0 else 0.0
        ci_low, ci_high = wilson_ci(sr, g)

        lats = sorted(s["latencies"])
        med_lat = lats[len(lats) // 2] if lats else 0.0
        p95_lat = lats[int(len(lats) * 0.95)] if lats else 0.0

        ci_str = f"{sr_pct:5.1f}% [{ci_low:4.1f}%, {ci_high:4.1f}%]"
        pr_str = f"{pr_pct:5.1f}% ({pr}/{g})"
        lat_str = f"{med_lat:5.1f} (p95: {p95_lat:5.1f})"

        print(f"{cat:<24} | {s['prompt_count']:<7} | {g:<5} | {ci_str:<26} | {pr_str:<15} | {lat_str:<15}")

        summary_results[cat] = {
            "prompt_count": s["prompt_count"],
            "gold_entities": g,
            "strict_recalled": sr,
            "strict_recall_pct": round(sr_pct, 2),
            "strict_recall_wilson_ci95": [round(ci_low, 2), round(ci_high, 2)],
            "partial_recalled": pr,
            "partial_recall_pct": round(pr_pct, 2),
            "latency_median_ms": round(med_lat, 2),
            "latency_p95_ms": round(p95_lat, 2),
            "per_entity_type": s["per_entity_type"],
        }

    print("=" * 95)

    out_file = ROOT / "reports" / "format_variation_results_v2.json"
    report_data = {
        "dataset": "format_variation_test_v2.jsonl",
        "dataset_sha256": json.loads(manifest_path.read_text())["sha256"],
        "evaluated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "summary": summary_results,
    }
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(report_data, f, indent=2)
    print(f"\nReport written to: {out_file}")


if __name__ == "__main__":
    main()
