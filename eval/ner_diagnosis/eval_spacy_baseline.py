"""Baseline evaluation of spaCy xx_ent_wiki_sm on synthetic datasets.

Label: baseline pembanding, bukan evaluasi v7, tanpa tuning.
Datasets:
1. SYNTH-DEV (eval/ner_diagnosis/artifacts/synthetic_person_prompts.jsonl)
2. SYNTH-TEST-2 (eval/ner_diagnosis/artifacts/synth_test2_frozen.jsonl)
3. SYNTH-TEST-3 (eval/ner_diagnosis/artifacts/synth_test3_500_prompts.jsonl)
4. LONG-TEST (eval/ner_diagnosis/artifacts/long_test_100_prompts.jsonl)
5. LONG-TEST-2 (eval/ner_diagnosis/artifacts/long_test2_100_prompts.jsonl)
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

from common import build_analyzer
from person_metrics import evaluate


def wilson_ci(k: int, n: int, z: float = 1.95996) -> tuple[float, float]:
    """Calculate Wilson score 95% confidence interval in percentage [0, 100]."""
    if n == 0:
        return 0.0, 0.0
    p = k / n
    denom = 1 + z**2 / n
    centre = (p + z**2 / (2 * n)) / denom
    spread = z * math.sqrt((p * (1 - p) / n + z**2 / (4 * n**2))) / denom
    return max(0.0, (centre - spread) * 100.0), min(100.0, (centre + spread) * 100.0)


def load_dataset(path: Path) -> list[dict[str, Any]]:
    records = []
    with open(path, "r", encoding="utf-8") as f:
        for idx, line in enumerate(f):
            if not line.strip():
                continue
            item = json.loads(line)
            # Standardize gold entities
            raw_gold = item.get("gold", item.get("gold_person", item.get("entities", [])))
            clean_gold = []
            for g in raw_gold:
                if isinstance(g, dict):
                    etype = g.get("type", g.get("entity_type", "PERSON"))
                    clean_gold.append({
                        "entity_type": etype,
                        "start": g["start"],
                        "end": g["end"],
                        "value": g.get("value", item["text"][g["start"]:g["end"]]),
                    })
                elif isinstance(g, (list, tuple)) and len(g) >= 4:
                    clean_gold.append({
                        "entity_type": g[2],
                        "start": g[0],
                        "end": g[1],
                        "value": g[3],
                    })
            records.append({
                "id": item.get("id", idx),
                "text": item["text"],
                "gold_person": clean_gold,
                "control": item.get("control", False),
            })
    return records


def run_spacy_eval_on_dataset(name: str, path: Path, analyzer: Any, lang: str) -> dict[str, Any]:
    dataset = load_dataset(path)
    total_prompts = len(dataset)
    total_gold = sum(len(d["gold_person"]) for d in dataset)
    
    latencies = []
    eval_records = []
    
    for row in dataset:
        text = row["text"]
        t0 = time.perf_counter()
        raw = analyzer.analyze(
            text=text,
            entities=None,
            language=lang,
            score_threshold=0.0,
        )
        lat_ms = (time.perf_counter() - t0) * 1000.0
        latencies.append(lat_ms)
        
        preds = [
            {
                "entity_type": r.entity_type,
                "start": r.start,
                "end": r.end,
                "score": float(r.score),
                "value": text[r.start:r.end],
            }
            for r in raw
        ]
        
        eval_records.append({
            "text": text,
            "gold_person": row["gold_person"],
            "pred_all": preds,
            "control": row["control"],
            "latency_ms": lat_ms,
        })
        
    metrics = evaluate(eval_records)
    
    # Calculate CIs
    # Strict
    s_tp = metrics["strict"]["tp"]
    s_fp = metrics["strict"]["fp"]
    s_fn = metrics["strict"]["fn"]
    s_rec = metrics["strict"]["recall"] * 100.0
    s_prec = metrics["strict"]["precision"] * 100.0
    s_f1 = metrics["strict"]["f1"] * 100.0
    s_rec_ci = wilson_ci(s_tp, s_tp + s_fn)
    s_prec_ci = wilson_ci(s_tp, s_tp + s_fp)
    
    # Partial
    p_tp = metrics["partial"]["tp"]
    p_fp = metrics["partial"]["fp"]
    p_fn = metrics["partial"]["fn"]
    p_rec = metrics["partial"]["recall"] * 100.0
    p_prec = metrics["partial"]["precision"] * 100.0
    p_f1 = metrics["partial"]["f1"] * 100.0
    p_rec_ci = wilson_ci(p_tp, p_tp + p_fn)
    p_prec_ci = wilson_ci(p_tp, p_tp + p_fp)
    
    # K1 Name Leakage
    k1_leaked = metrics["fragment_leakage"]["leaked"]
    k1_total = metrics["fragment_leakage"]["total"]
    k1_rate = metrics["fragment_leakage"]["rate"] * 100.0
    k1_ci = wilson_ci(k1_leaked, k1_total)
    
    # Latency
    sorted_lat = sorted(latencies)
    median_lat = sorted_lat[len(sorted_lat) // 2]
    p95_lat = sorted_lat[int(len(sorted_lat) * 0.95)]
    mean_lat = sum(latencies) / len(latencies)
    
    result = {
        "dataset": name,
        "label": "baseline pembanding, bukan evaluasi v7, tanpa tuning",
        "engine": "spaCy xx_ent_wiki_sm",
        "path": str(path),
        "prompts": total_prompts,
        "gold_person_count": total_gold,
        "k1_leakage": {
            "leaked": k1_leaked,
            "total": k1_total,
            "rate_pct": round(k1_rate, 2),
            "wilson_95ci": [round(k1_ci[0], 2), round(k1_ci[1], 2)],
        },
        "k2_recall": {
            "partial_pct": round(p_rec, 2),
            "partial_wilson_95ci": [round(p_rec_ci[0], 2), round(p_rec_ci[1], 2)],
            "strict_pct": round(s_rec, 2),
            "strict_wilson_95ci": [round(s_rec_ci[0], 2), round(s_rec_ci[1], 2)],
        },
        "k3_precision": {
            "partial_pct": round(p_prec, 2),
            "partial_wilson_95ci": [round(p_prec_ci[0], 2), round(p_prec_ci[1], 2)],
            "strict_pct": round(s_prec, 2),
            "strict_wilson_95ci": [round(s_prec_ci[0], 2), round(s_prec_ci[1], 2)],
        },
        "f1": {
            "partial_pct": round(p_f1, 2),
            "strict_pct": round(s_f1, 2),
        },
        "raw_counts": {
            "strict": {"tp": s_tp, "fp": s_fp, "fn": s_fn},
            "partial": {"tp": p_tp, "fp": p_fp, "fn": p_fn},
        },
        "latency_ms": {
            "median": round(median_lat, 2),
            "p95": round(p95_lat, 2),
            "mean": round(mean_lat, 2),
        },
    }
    return result


def main():
    print("=" * 70)
    print("EVALUASI BASELINE SPACY xx_ent_wiki_sm (TANPA TUNING)")
    print("Label: baseline pembanding, bukan evaluasi v7, tanpa tuning")
    print("=" * 70)
    
    print("\nInisialisasi spaCy analyzer (xx_ent_wiki_sm)...")
    analyzer, lang = build_analyzer("xx_ent_wiki_sm")
    # Warmup
    analyzer.analyze(text="Budi Santoso bertemu Siti Nurhaliza di Jakarta.", language=lang)
    print("Inisialisasi selesai.\n")
    
    datasets = [
        ("SYNTH-DEV", ROOT / "eval/ner_diagnosis/artifacts/synthetic_person_prompts.jsonl"),
        ("SYNTH-TEST-2", ROOT / "eval/ner_diagnosis/artifacts/synth_test2_frozen.jsonl"),
        ("SYNTH-TEST-3", ROOT / "eval/ner_diagnosis/artifacts/synth_test3_500_prompts.jsonl"),
        ("LONG-TEST", ROOT / "eval/ner_diagnosis/artifacts/long_test_100_prompts.jsonl"),
        ("LONG-TEST-2", ROOT / "eval/ner_diagnosis/artifacts/long_test2_100_prompts.jsonl"),
    ]
    
    all_results = {}
    
    for name, path in datasets:
        print(f"--> Menjalankan evaluasi pada {name} ({path.name})...")
        res = run_spacy_eval_on_dataset(name, path, analyzer, lang)
        all_results[name] = res
        
        print(f"    Gold: {res['gold_person_count']} entitas")
        print(f"    K1 Bocor Nama : {res['k1_leakage']['leaked']}/{res['k1_leakage']['total']} ({res['k1_leakage']['rate_pct']}%) [Wilson 95%: {res['k1_leakage']['wilson_95ci'][0]}%, {res['k1_leakage']['wilson_95ci'][1]}%]")
        print(f"    K2 Partial Rec: {res['k2_recall']['partial_pct']}% [Wilson 95%: {res['k2_recall']['partial_wilson_95ci'][0]}%, {res['k2_recall']['partial_wilson_95ci'][1]}%]")
        print(f"    K2 Strict Rec : {res['k2_recall']['strict_pct']}% [Wilson 95%: {res['k2_recall']['strict_wilson_95ci'][0]}%, {res['k2_recall']['strict_wilson_95ci'][1]}%]")
        print(f"    K3 Partial Prc: {res['k3_precision']['partial_pct']}% [Wilson 95%: {res['k3_precision']['partial_wilson_95ci'][0]}%, {res['k3_precision']['partial_wilson_95ci'][1]}%]")
        print(f"    K3 Strict Prc : {res['k3_precision']['strict_pct']}% [Wilson 95%: {res['k3_precision']['strict_wilson_95ci'][0]}%, {res['k3_precision']['strict_wilson_95ci'][1]}%]")
        print(f"    Latency ms    : median={res['latency_ms']['median']}ms, p95={res['latency_ms']['p95']}ms\n")

    print("===RESULTS_JSON_START===")
    print(json.dumps(all_results, indent=2, ensure_ascii=False))
    print("===RESULTS_JSON_END===")


if __name__ == "__main__":
    main()
