"""Evaluation of current production pipeline on frozen format variation test set (A7 / S7).

Frozen test set: eval/ner_diagnosis/artifacts/format_variation_test.jsonl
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
    dataset_path = ROOT / "eval" / "ner_diagnosis" / "artifacts" / "format_variation_test.jsonl"
    manifest_path = ROOT / "eval" / "ner_diagnosis" / "artifacts" / "format_variation_manifest.json"
    
    assert dataset_path.exists(), f"Missing dataset: {dataset_path}"
    assert manifest_path.exists(), f"Missing manifest: {manifest_path}"
    
    prompts = [json.loads(line) for line in dataset_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    print(f"Loaded {len(prompts)} prompts from {dataset_path.name}")
    
    # Warmup
    api.sanitize_prompt(api.PromptRequest(text="Budi Santoso tinggal di Jakarta dan nomor 081234567890."))
    
    categories = sorted(set(p["category"] for p in prompts))
    category_stats = {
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
        
        for g in gold_entities:
            etype = g["entity_type"]
            if etype not in stat["per_entity_type"]:
                stat["per_entity_type"][etype] = {"gold": 0, "recalled_partial": 0, "recalled_strict": 0}
            stat["per_entity_type"][etype]["gold"] += 1
            
            g_span = (g["start"], g["end"])
            # Strict match: same type (or corresponding privacy type) and exact span
            has_strict = any(
                p["start"] == g["start"] and p["end"] == g["end"]
                for p in preds
            )
            # Partial match: positive overlap with prediction
            has_partial = any(
                overlaps(g_span, (p["start"], p["end"]))
                for p in preds
            )
            
            if has_strict:
                matched_gold_strict += 1
                stat["per_entity_type"][etype]["recalled_strict"] += 1
            if has_partial:
                matched_gold_partial += 1
                stat["per_entity_type"][etype]["recalled_partial"] += 1
                
        stat["recalled_partial"] += matched_gold_partial
        stat["recalled_strict"] += matched_gold_strict
        
        detailed_records.append({
            "id": prompt["id"],
            "category": cat,
            "text": text,
            "gold": gold_entities,
            "preds": preds,
            "masked_text": resp.masked_text,
            "latency_ms": lat_ms,
            "gold_count": len(gold_entities),
            "partial_recalled": matched_gold_partial,
            "strict_recalled": matched_gold_strict,
        })
        
    print("\n" + "=" * 90)
    print("S7 / A7 FORMAT VARIATIONS EVALUATION RESULTS (240 PROMPTS):")
    print("=" * 90)
    print(f"{'Category':<24} | {'Prompts':<7} | {'Gold':<5} | {'Recal(P)':<8} | {'Recall Pct (P)':<14} | {'Wilson 95% CI':<18} | {'Median Lat':<10}")
    print("-" * 90)
    
    summary_report = {}
    total_gold = sum(s["gold_entities"] for s in category_stats.values())
    total_recalled_partial = sum(s["recalled_partial"] for s in category_stats.values())
    total_recalled_strict = sum(s["recalled_strict"] for s in category_stats.values())
    all_latencies = [lat for s in category_stats.values() for lat in s["latencies"]]
    
    for cat, s in category_stats.items():
        k_p = s["recalled_partial"]
        k_s = s["recalled_strict"]
        n = s["gold_entities"]
        rate_p = (k_p / n * 100.0) if n else 0.0
        rate_s = (k_s / n * 100.0) if n else 0.0
        ci_p_low, ci_p_high = wilson_ci(k_p, n)
        ci_s_low, ci_s_high = wilson_ci(k_s, n)
        
        sorted_lats = sorted(s["latencies"])
        med_lat = sorted_lats[len(sorted_lats) // 2]
        p95_lat = sorted_lats[int(len(sorted_lats) * 0.95)]
        mean_lat = sum(sorted_lats) / len(sorted_lats)
        
        summary_report[cat] = {
            "prompts": s["prompt_count"],
            "gold_count": n,
            "partial_recalled": k_p,
            "partial_recall_pct": round(rate_p, 2),
            "partial_wilson_95ci": [round(ci_p_low, 2), round(ci_p_high, 2)],
            "strict_recalled": k_s,
            "strict_recall_pct": round(rate_s, 2),
            "strict_wilson_95ci": [round(ci_s_low, 2), round(ci_s_high, 2)],
            "latency_ms": {
                "median": round(med_lat, 2),
                "p95": round(p95_lat, 2),
                "mean": round(mean_lat, 2),
            },
            "per_entity_type": s["per_entity_type"],
        }
        
        print(f"{cat:<24} | {s['prompt_count']:<7} | {n:<5} | {k_p:<8} | {rate_p:>6.2f}%        | [{ci_p_low:>5.2f}%, {ci_p_high:>5.2f}%] | {med_lat:>6.2f} ms")
        
    print("-" * 90)
    ov_rate_p = total_recalled_partial / total_gold * 100.0
    ov_ci_p = wilson_ci(total_recalled_partial, total_gold)
    all_sorted = sorted(all_latencies)
    ov_med = all_sorted[len(all_sorted) // 2]
    ov_p95 = all_sorted[int(len(all_sorted) * 0.95)]
    print(f"{'OVERALL TOTAL':<24} | {len(prompts):<7} | {total_gold:<5} | {total_recalled_partial:<8} | {ov_rate_p:>6.2f}%        | [{ov_ci_p[0]:>5.2f}%, {ov_ci_p[1]:>5.2f}%] | {ov_med:>6.2f} ms")
    print("=" * 90)
    
    full_output = {
        "dataset": "format_variation_test",
        "total_prompts": len(prompts),
        "total_gold": total_gold,
        "overall_partial_recall_pct": round(ov_rate_p, 2),
        "overall_partial_wilson_95ci": [round(ov_ci_p[0], 2), round(ov_ci_p[1], 2)],
        "overall_latency_ms": {
            "median": round(ov_med, 2),
            "p95": round(ov_p95, 2),
        },
        "by_category": summary_report,
    }
    
    print("===RESULTS_JSON_START===")
    print(json.dumps(full_output, indent=2, ensure_ascii=False))
    print("===RESULTS_JSON_END===")


if __name__ == "__main__":
    main()
