import json
import math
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

DATASET_PATH = ROOT / "eval/ner_diagnosis/artifacts/fresh_secrets_frozen_dataset.jsonl"
OUT_REPORT = ROOT / "reports/fresh_secrets_evaluation_report.json"

def wilson_ci(k: int, n: int, z: float = 1.95996) -> tuple[float, float]:
    if n == 0:
        return 0.0, 0.0
    p = k / n
    denom = 1 + z**2 / n
    centre = (p + z**2 / (2 * n)) / denom
    spread = z * math.sqrt((p * (1 - p) / n + z**2 / (4 * n**2))) / denom
    return max(0.0, (centre - spread) * 100.0), min(100.0, (centre + spread) * 100.0)

def overlaps(s1, s2):
    return max(s1[0], s2[0]) < min(s1[1], s2[1])

prompts = [json.loads(line) for line in DATASET_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]

stats = {
    "API_KEY": {"tp": 0, "fp": 0, "fn": 0, "gold_total": 0, "pred_total": 0},
    "CREDIT_CARD": {"tp": 0, "fp": 0, "fn": 0, "gold_total": 0, "pred_total": 0},
    "negative_controls": {"total_prompts": 0, "fp_card": 0, "fp_apikey": 0, "clean": 0},
}

sub_type_stats = {}

for p in prompts:
    text = p["text"]
    cat = p["category"]
    sub_type = p.get("sub_type", "unknown")
    golds = p.get("gold", [])
    
    if sub_type not in sub_type_stats:
        sub_type_stats[sub_type] = {"gold": len(golds), "detected": 0, "correct": 0}
    
    req = api.PromptRequest(text=text)
    resp = api.sanitize_prompt(req)
    preds = [e for e in resp.extracted_entities if e.entity_type in ("API_KEY", "CREDIT_CARD")]
    
    if cat == "negative_controls":
        stats["negative_controls"]["total_prompts"] += 1
        fp_c = sum(1 for e in preds if e.entity_type == "CREDIT_CARD")
        fp_k = sum(1 for e in preds if e.entity_type == "API_KEY")
        if fp_c > 0:
            stats["negative_controls"]["fp_card"] += 1
            stats["CREDIT_CARD"]["fp"] += fp_c
        if fp_k > 0:
            stats["negative_controls"]["fp_apikey"] += 1
            stats["API_KEY"]["fp"] += fp_k
        if fp_c == 0 and fp_k == 0:
            stats["negative_controls"]["clean"] += 1
        continue
        
    for etype in ("API_KEY", "CREDIT_CARD"):
        e_golds = [g for g in golds if g["entity_type"] == etype]
        e_preds = [e for e in preds if e.entity_type == etype]
        
        stats[etype]["gold_total"] += len(e_golds)
        stats[etype]["pred_total"] += len(e_preds)
        
        matched_preds = set()
        matched_golds = set()
        
        for g_idx, g in enumerate(e_golds):
            g_span = (g["start"], g["end"])
            for p_idx, pred in enumerate(e_preds):
                p_span = (pred.start, pred.end)
                if overlaps(g_span, p_span):
                    matched_golds.add(g_idx)
                    matched_preds.add(p_idx)
                    break
                    
        tp = len(matched_golds)
        fn = len(e_golds) - tp
        fp = len(e_preds) - len(matched_preds)
        
        stats[etype]["tp"] += tp
        stats[etype]["fn"] += fn
        stats[etype]["fp"] += fp
        
        if e_golds:
            sub_type_stats[sub_type]["detected"] += len(e_preds)
            sub_type_stats[sub_type]["correct"] += tp

# Metrics calculation
results_report = {
    "dataset": "fresh_secrets_frozen_dataset.jsonl",
    "seed": 202611059,
    "total_prompts": len(prompts),
    "evaluation_mode": "one_shot_fresh_evaluation",
    "metrics": {},
    "sub_types": sub_type_stats,
}

for etype in ("API_KEY", "CREDIT_CARD"):
    s = stats[etype]
    tp = s["tp"]
    fp = s["fp"]
    fn = s["fn"]
    
    rec = (tp / (tp + fn) * 100.0) if (tp + fn) > 0 else 0.0
    prec = (tp / (tp + fp) * 100.0) if (tp + fp) > 0 else 0.0
    rec_ci = wilson_ci(tp, tp + fn)
    prec_ci = wilson_ci(tp, tp + fp)
    
    results_report["metrics"][etype] = {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "gold_total": s["gold_total"],
        "pred_total": s["pred_total"],
        "recall_pct": round(rec, 2),
        "recall_95ci": [round(rec_ci[0], 2), round(rec_ci[1], 2)],
        "precision_pct": round(prec, 2),
        "precision_95ci": [round(prec_ci[0], 2), round(prec_ci[1], 2)],
    }

neg = stats["negative_controls"]
results_report["metrics"]["negative_controls"] = {
    "total_prompts": neg["total_prompts"],
    "clean_prompts": neg["clean"],
    "fp_card": neg["fp_card"],
    "fp_apikey": neg["fp_apikey"],
    "specificity_pct": round(neg["clean"] / neg["total_prompts"] * 100.0, 2),
    "specificity_95ci": [round(x, 2) for x in wilson_ci(neg["clean"], neg["total_prompts"])],
}

OUT_REPORT.write_text(json.dumps(results_report, indent=2), encoding="utf-8")
print(f"Fresh secrets evaluation report written to {OUT_REPORT}")
print("\n=== SUMMARY METRICS ===")
for etype in ("API_KEY", "CREDIT_CARD"):
    m = results_report["metrics"][etype]
    print(f"{etype}: Recall={m['recall_pct']}% {m['recall_95ci']} (TP={m['tp']}, FN={m['fn']}) | Precision={m['precision_pct']}% {m['precision_95ci']} (FP={m['fp']})")
m_neg = results_report["metrics"]["negative_controls"]
print(f"Negative Controls: Specificity={m_neg['specificity_pct']}% {m_neg['specificity_95ci']} ({m_neg['clean_prompts']}/{m_neg['total_prompts']} clean, FP_card={m_neg['fp_card']}, FP_key={m_neg['fp_apikey']})")
