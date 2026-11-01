"""Detailed analysis of SYNTH-TEST-2 results for synthetic_test2_report.md."""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
import re
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "eval/ner_diagnosis/artifacts"
OUT = ART / "person_revision"

def read_jsonl(p: Path):
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]

def wilson_ci(k: int, n: int, z: float = 1.95996) -> tuple[float, float]:
    if n == 0:
        return 0.0, 0.0
    p = k / n
    denom = 1 + z**2 / n
    center = (p + z**2 / (2 * n)) / denom
    margin = (z * np.sqrt((p * (1 - p) + z**2 / (4 * n)) / n)) / denom
    return max(0.0, float(center - margin)), min(1.0, float(center + margin))

def main():
    test2_preds = read_jsonl(OUT / "synth_test2_predictions.jsonl")
    metrics = json.loads((OUT / "synth_test2_metrics.json").read_text(encoding="utf-8"))
    final_cfg = json.loads((OUT / "final_config_test2.json").read_text(encoding="utf-8"))
    
    # K4 breakdown
    controls = [r for r in test2_preds if r.get("control")]
    k4_subtypes = {}
    for r in controls:
        subtype = r.get("control_subtype", "unknown")
        has_fp = bool([p for p in r["pred_all"] if p["entity_type"] == "PERSON"])
        k4_subtypes.setdefault(subtype, []).append(has_fp)
        
    print("=== K4 SUBTYPES ===")
    for st, flags in sorted(k4_subtypes.items()):
        n_fp = sum(flags)
        total = len(flags)
        low, high = wilson_ci(n_fp, total)
        print(f"{st}: {n_fp}/{total} ({n_fp/total:.4f}) [Wilson 95%: {low:.4f}, {high:.4f}]")
        
    # Fragment leakage breakdown
    # Classes:
    # i. tidak terdeteksi sama sekali (0 overlap with gold)
    # ii. terdeteksi sebagian (positive overlap, but >=1 eligible token not covered)
    # iii. di bawah threshold (not detected, but would be covered if threshold was 0) - wait, raw scores in pred_all
    
    _WORD_PUNCT = re.compile(r"\w+|[^\w\s]", re.UNICODE)
    
    def get_coverage(preds):
        merged = []
        for p in sorted(preds, key=lambda x: (x["start"], x["end"])):
            if merged and p["start"] <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(p["end"], merged[-1][1]))
            else:
                merged.append((p["start"], p["end"]))
        return merged

    leak_classes = Counter()
    leak_by_len = {1: Counter(), 2: Counter(), 3: Counter()}
    gold_by_len = Counter()
    
    all_gold_leak_details = []
    
    for r in test2_preds:
        if r.get("control"):
            continue
        text = r["text"]
        preds = [p for p in r["pred_all"] if p["entity_type"] == "PERSON"]
        cov = get_coverage(preds)
        
        for g in r["gold_person"]:
            words = g["value"].split()
            tok_len = len(words)
            gold_by_len[tok_len] += 1
            
            # Check overlap with any prediction
            overlaps = [p for p in preds if max(g["start"], p["start"]) < min(g["end"], p["end"])]
            
            # Check leakage
            leaked_tokens = []
            for token in _WORD_PUNCT.finditer(text[g["start"]:g["end"]]):
                if sum(c.isalpha() for c in token.group()) < 3:
                    continue
                ts, te = g["start"] + token.start(), g["start"] + token.end()
                if not any(left <= ts and te <= right for left, right in cov):
                    leaked_tokens.append(token.group())
                    
            if leaked_tokens:
                if not overlaps:
                    c = "i. tidak terdeteksi sama sekali"
                else:
                    c = "ii. terdeteksi sebagian"
                leak_classes[c] += 1
                leak_by_len[tok_len][c] += 1
                all_gold_leak_details.append({
                    "id": r["id"],
                    "gold": g["value"],
                    "class": c,
                    "tok_len": tok_len,
                    "leaked_tokens": leaked_tokens,
                    "text": text,
                    "preds": preds
                })
                
    print("\n=== FRAGMENT LEAKAGE BY CLASS ===")
    total_leaked = sum(leak_classes.values())
    total_gold = sum(gold_by_len.values())
    for c, cnt in sorted(leak_classes.items()):
        print(f"{c}: {cnt}/{total_leaked} ({cnt/total_leaked:.4f} of leaked, {cnt/total_gold:.4f} of all gold)")
        
    print("\n=== FRAGMENT LEAKAGE BY NAME LENGTH ===")
    for l in sorted(gold_by_len.keys()):
        tot = gold_by_len[l]
        lk = sum(leak_by_len[l].values())
        rate = lk / tot if tot else 0.0
        low, high = wilson_ci(lk, tot)
        print(f"Length {l} tokens: gold={tot}, leaked={lk} ({rate:.4f}) [Wilson 95%: {low:.4f}, {high:.4f}]")
        for c, cnt in sorted(leak_by_len[l].items()):
            print(f"   {c}: {cnt}")
            
    summary = {
        "metrics": metrics,
        "k4_subtypes": {st: {"fp": sum(f), "total": len(f), "rate": sum(f)/len(f)} for st, f in k4_subtypes.items()},
        "leak_classes": dict(leak_classes),
        "gold_by_len": dict(gold_by_len),
        "leak_by_len": {str(k): dict(v) for k, v in leak_by_len.items()},
        "total_gold": total_gold,
        "total_leaked": total_leaked,
    }
    (OUT / "synth_test2_breakdown.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print("\nBreakdown saved to synth_test2_breakdown.json")

if __name__ == "__main__":
    main()
