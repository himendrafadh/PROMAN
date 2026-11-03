"""One-time final evaluation of v7 on frozen SYNTH-TEST-3 and LONG-TEST-2 datasets.
Metrics reported:
- K1 nama (canonical fragment leakage)
- K2 recall partial + 95% Wilson Confidence Interval
- K3 (partial & strict precision, recall, F1)
- K4 total and per subtype (safe_generic, non_person_entity, common_word)
- Latency (median, mean, p95)
- Number of prompts with changed outputs vs v6
"""
from __future__ import annotations

import json
import math
import os
import sys
import time
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "eval/ner_diagnosis")]
ART = ROOT / "eval/ner_diagnosis/artifacts"
REV = ART / "person_revision"

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ["INFERENCE_BACKEND"] = "onnx"

import main as api
from person_metrics import evaluate


def wilson_score_interval(successes: int, total: int, confidence: float = 0.95) -> tuple[float, float]:
    """Calculate Wilson score 95% confidence interval for a binomial proportion."""
    if total == 0:
        return 0.0, 0.0
    z = 1.95996  # 95% confidence
    p = successes / total
    denominator = 1 + z**2 / total
    centre = (p + z**2 / (2 * total)) / denominator
    spread = (z * math.sqrt((p * (1 - p) + z**2 / (4 * total)) / total)) / denominator
    return max(0.0, centre - spread), min(1.0, centre + spread)


def run_dataset_eval(dataset_path: Path, is_long: bool = False) -> dict:
    with open(dataset_path, "r", encoding="utf-8") as f:
        prompts = [json.loads(line) for line in f if line.strip()]

    print(f"\nEvaluating {dataset_path.name} ({len(prompts)} prompts)...")

    # 1. Run v6 baseline (expansion disabled)
    api.PERSON_EXPAND_WORD_BOUNDARY = False
    api.PERSON_EXPAND_ADJACENT = False
    api.PERSON_CONTEXT_TRIGGER = False

    v6_outputs = []
    print("  Running v6 baseline...")
    for idx, r in enumerate(prompts):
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
        v6_outputs.append({
            "id": r.get("id", idx),
            "masked_text": resp.masked_text,
            "pred_all": preds,
            "extracted_entities": resp.extracted_entities,
            "placeholder_map": resp.placeholder_map,
        })

    # 2. Run v7 final (expansion enabled)
    api.PERSON_EXPAND_WORD_BOUNDARY = True
    api.PERSON_EXPAND_ADJACENT = True
    api.PERSON_TAU_EXPAND = 0.02
    api.PERSON_CONTEXT_TRIGGER = True
    api.PERSON_TAU_CTX = 0.08

    v7_outputs = []
    latencies = []
    print("  Running v7 final evaluation...")
    for idx, r in enumerate(prompts):
        t0 = time.perf_counter()
        resp = api.sanitize_prompt(api.PromptRequest(text=r["text"]))
        lat_ms = (time.perf_counter() - t0) * 1000.0
        latencies.append(lat_ms)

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
        v7_outputs.append({
            "id": r.get("id", idx),
            "masked_text": resp.masked_text,
            "pred_all": preds,
            "extracted_entities": resp.extracted_entities,
            "placeholder_map": resp.placeholder_map,
        })

    # Compare changes between v6 and v7
    changed_count = 0
    for v6_o, v7_o in zip(v6_outputs, v7_outputs):
        if v6_o["masked_text"] != v7_o["masked_text"] or len(v6_o["pred_all"]) != len(v7_o["pred_all"]):
            changed_count += 1
        else:
            v6_spans = [(p["start"], p["end"]) for p in v6_o["pred_all"]]
            v7_spans = [(p["start"], p["end"]) for p in v7_o["pred_all"]]
            if v6_spans != v7_spans:
                changed_count += 1

    # Format evaluation records for person_metrics
    eval_records_v6 = []
    eval_records_v7 = []
    for r, v6_o, v7_o in zip(prompts, v6_outputs, v7_outputs):
        gold = r.get("gold", r.get("gold_person", r.get("entities", [])))
        # standardize gold
        clean_gold = []
        for g in gold:
            if isinstance(g, dict):
                entity_type = g.get("type", g.get("entity_type"))
                clean_gold.append({"type": entity_type, "start": g["start"], "end": g["end"], "value": g["value"]})
            elif isinstance(g, (list, tuple)) and len(g) >= 4:
                clean_gold.append({"type": g[2], "start": g[0], "end": g[1], "value": g[3]})

        eval_records_v6.append(dict(r, gold=clean_gold, gold_person=clean_gold, pred_all=v6_o["pred_all"], masked_text=v6_o["masked_text"]))
        eval_records_v7.append(dict(r, gold=clean_gold, gold_person=clean_gold, pred_all=v7_o["pred_all"], masked_text=v7_o["masked_text"]))

    metrics_v6 = evaluate(eval_records_v6)
    metrics_v7 = evaluate(eval_records_v7)

    # K2 Recall Partial + CI for v7
    tp_partial = metrics_v7["partial"]["tp"]
    fn_partial = metrics_v7["partial"]["fn"]
    total_gold = tp_partial + fn_partial
    rec_partial = metrics_v7["partial"]["recall"]
    ci_low, ci_high = wilson_score_interval(tp_partial, total_gold, confidence=0.95)

    # K4 breakdown if control prompts exist
    k4_stats = {}
    if any(r.get("control") for r in prompts):
        ctrl_prompts = [(r, v7_o) for r, v7_o in zip(prompts, v7_outputs) if r.get("control")]
        subtypes = ["safe_generic", "non_person_entity", "common_word"]
        k4_stats["total_control"] = len(ctrl_prompts)
        k4_stats["total_fp"] = 0
        for sub in subtypes:
            sub_pairs = [p for p in ctrl_prompts if p[0].get("control_subtype") == sub]
            sub_fps = sum(len(p[1]["pred_all"]) for p in sub_pairs)
            k4_stats[f"{sub}_count"] = len(sub_pairs)
            k4_stats[f"{sub}_fp"] = sub_fps
            k4_stats["total_fp"] += sub_fps

    med_lat = float(np.median(latencies))
    mean_lat = float(np.mean(latencies))
    p95_lat = float(np.percentile(latencies, 95))

    return {
        "dataset": dataset_path.name,
        "num_prompts": len(prompts),
        "changed_prompts_vs_v6": changed_count,
        "changed_percentage": round(changed_count / len(prompts) * 100.0, 2),
        "v6": {
            "k1_leaked": metrics_v6["fragment_leakage"]["leaked"],
            "k1_total": metrics_v6["fragment_leakage"]["total"],
            "k1_rate": round(metrics_v6["fragment_leakage"]["rate"] * 100.0, 2),
            "partial": {
                "precision": round(metrics_v6["partial"]["precision"] * 100.0, 2),
                "recall": round(metrics_v6["partial"]["recall"] * 100.0, 2),
                "f1": round(metrics_v6["partial"]["f1"] * 100.0, 2),
            },
            "strict": {
                "precision": round(metrics_v6["strict"]["precision"] * 100.0, 2),
                "recall": round(metrics_v6["strict"]["recall"] * 100.0, 2),
                "f1": round(metrics_v6["strict"]["f1"] * 100.0, 2),
            },
        },
        "v7": {
            "k1_leaked": metrics_v7["fragment_leakage"]["leaked"],
            "k1_total": metrics_v7["fragment_leakage"]["total"],
            "k1_rate": round(metrics_v7["fragment_leakage"]["rate"] * 100.0, 2),
            "k2_partial_recall": round(rec_partial * 100.0, 2),
            "k2_wilson_95ci": [round(ci_low * 100.0, 2), round(ci_high * 100.0, 2)],
            "partial": {
                "precision": round(metrics_v7["partial"]["precision"] * 100.0, 2),
                "recall": round(metrics_v7["partial"]["recall"] * 100.0, 2),
                "f1": round(metrics_v7["partial"]["f1"] * 100.0, 2),
            },
            "strict": {
                "precision": round(metrics_v7["strict"]["precision"] * 100.0, 2),
                "recall": round(metrics_v7["strict"]["recall"] * 100.0, 2),
                "f1": round(metrics_v7["strict"]["f1"] * 100.0, 2),
            },
            "k4_control_fps": k4_stats,
            "latency_ms": {
                "median": round(med_lat, 2),
                "mean": round(mean_lat, 2),
                "p95": round(p95_lat, 2),
            },
        },
    }


def main():
    print("=" * 70)
    print("ONE-TIME EVALUATION OF FINAL CONFIGURATION (v7) ON FROZEN TEST SETS")
    print("=" * 70)

    test3_path = ART / "synth_test3_500_prompts.jsonl"
    long2_path = ART / "long_test2_100_prompts.jsonl"

    res_test3 = run_dataset_eval(test3_path, is_long=False)
    res_long2 = run_dataset_eval(long2_path, is_long=True)

    final_results = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "config_version": "v7",
        "synth_test3": res_test3,
        "long_test2": res_long2,
    }

    out_file = REV / "v7_test3_and_longtest2_results.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(final_results, f, indent=2)

    print("\n" + "=" * 70)
    print("HASIL EVALUASI SYNTH-TEST-3 (500 PROMPTS):")
    print("=" * 70)
    print(f"Prompt yang keluarannya berubah vs v6: {res_test3['changed_prompts_vs_v6']}/{res_test3['num_prompts']} ({res_test3['changed_percentage']}%)")
    print(f"K1 Kebocoran Fragmen (v6 -> v7)    : {res_test3['v6']['k1_rate']}% -> {res_test3['v7']['k1_rate']}% (turun {res_test3['v6']['k1_rate'] - res_test3['v7']['k1_rate']:.2f} pp)")
    print(f"K2 Recall Partial + 95% CI (v7)     : {res_test3['v7']['k2_partial_recall']}% [CI: {res_test3['v7']['k2_wilson_95ci'][0]}% - {res_test3['v7']['k2_wilson_95ci'][1]}%]")
    print(f"K3 Partial Precision / Recall / F1  : {res_test3['v7']['partial']['precision']}% / {res_test3['v7']['partial']['recall']}% / {res_test3['v7']['partial']['f1']}%")
    print(f"K3 Strict Precision / Recall / F1   : {res_test3['v7']['strict']['precision']}% / {res_test3['v7']['strict']['recall']}% / {res_test3['v7']['strict']['f1']}%")
    print(f"K4 False Positives pada Kontrol     : Total {res_test3['v7']['k4_control_fps']['total_fp']} (Generic: {res_test3['v7']['k4_control_fps'].get('safe_generic_fp', 0)}, Entity: {res_test3['v7']['k4_control_fps'].get('non_person_entity_fp', 0)}, Common: {res_test3['v7']['k4_control_fps'].get('common_word_fp', 0)})")
    print(f"Latensi (Median / p95)              : {res_test3['v7']['latency_ms']['median']} ms / {res_test3['v7']['latency_ms']['p95']} ms")

    print("\n" + "=" * 70)
    print("HASIL EVALUASI LONG-TEST-2 (100 PROMPTS):")
    print("=" * 70)
    print(f"Prompt yang keluarannya berubah vs v6: {res_long2['changed_prompts_vs_v6']}/{res_long2['num_prompts']} ({res_long2['changed_percentage']}%)")
    print(f"K1 Kebocoran Fragmen (v6 -> v7)    : {res_long2['v6']['k1_rate']}% -> {res_long2['v7']['k1_rate']}% (turun {res_long2['v6']['k1_rate'] - res_long2['v7']['k1_rate']:.2f} pp)")
    print(f"K2 Recall Partial + 95% CI (v7)     : {res_long2['v7']['k2_partial_recall']}% [CI: {res_long2['v7']['k2_wilson_95ci'][0]}% - {res_long2['v7']['k2_wilson_95ci'][1]}%]")
    print(f"K3 Partial Precision / Recall / F1  : {res_long2['v7']['partial']['precision']}% / {res_long2['v7']['partial']['recall']}% / {res_long2['v7']['partial']['f1']}%")
    print(f"K3 Strict Precision / Recall / F1   : {res_long2['v7']['strict']['precision']}% / {res_long2['v7']['strict']['recall']}% / {res_long2['v7']['strict']['f1']}%")
    print(f"Latensi (Median / p95)              : {res_long2['v7']['latency_ms']['median']} ms / {res_long2['v7']['latency_ms']['p95']} ms")
    print(f"\nDisimpan ke {out_file}")


if __name__ == "__main__":
    main()
