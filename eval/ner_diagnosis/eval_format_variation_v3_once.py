"""One-shot evaluation on format_variation_test_v3.jsonl (Butir 2 & Butir 6).
Evaluates the independent v3 test set (seed 20261105, 0 overlap) ONCE after Butir 1 and Butir 6.
Generates honest comparison report of v1 (himpunan awal terpakai), v2 (himpunan terpakai),
and v3 (himpunan segar baru).
Outputs reports/format_variation_honest_comparison.json and markdown table.
"""
from __future__ import annotations

import json
import math
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT)]

os.environ.setdefault("TLDEXTRACT_CACHE", str(Path(tempfile.gettempdir()) / "tldextract"))
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

import main as api

ART = ROOT / "eval/ner_diagnosis/artifacts"


def wilson_ci(k: int, n: int, z: float = 1.95996) -> tuple[float, float]:
    if n == 0:
        return 0.0, 0.0
    p = k / n
    denom = 1 + z**2 / n
    centre = (p + z**2 / (2 * n)) / denom
    spread = z * math.sqrt((p * (1 - p) / n + z**2 / (4 * n**2))) / denom
    return max(0.0, (centre - spread) * 100.0), min(100.0, (centre + spread) * 100.0)


def overlaps(s1: tuple[int, int], s2: tuple[int, int]) -> bool:
    return max(s1[0], s2[0]) < min(s1[1], s2[1])


def eval_dataset(dataset_path: Path, dataset_label: str) -> dict:
    prompts = [json.loads(line) for line in dataset_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    categories = sorted(set(p["category"] for p in prompts))
    category_stats = {
        cat: {
            "prompt_count": 0,
            "gold_entities": 0,
            "recalled_partial": 0,
            "recalled_strict": 0,
            "per_entity_type": {},
        }
        for cat in categories
    }

    for p in prompts:
        cat = p["category"]
        text = p["text"]
        golds = p.get("gold", p.get("entities", []))

        cstat = category_stats[cat]
        cstat["prompt_count"] += 1
        cstat["gold_entities"] += len(golds)

        resp = api.sanitize_prompt(api.PromptRequest(text=text))
        preds = resp.extracted_entities

        for g in golds:
            etype = g.get("type", g.get("entity_type"))
            g_span = (g["start"], g["end"])

            if etype not in cstat["per_entity_type"]:
                cstat["per_entity_type"][etype] = {"gold": 0, "partial": 0, "strict": 0}
            cstat["per_entity_type"][etype]["gold"] += 1

            # Partial match: same type and overlapping span
            p_match = any(
                e.entity_type == etype and overlaps(g_span, (e.start, e.end))
                for e in preds
            )
            # Strict match: same type and exact start/end
            s_match = any(
                e.entity_type == etype and e.start == g_span[0] and e.end == g_span[1]
                for e in preds
            )

            if p_match:
                cstat["recalled_partial"] += 1
                cstat["per_entity_type"][etype]["partial"] += 1
            if s_match:
                cstat["recalled_strict"] += 1
                cstat["per_entity_type"][etype]["strict"] += 1

    summary_cat = {}
    tot_gold = 0
    tot_p = 0
    tot_s = 0

    for cat, s in category_stats.items():
        n = s["gold_entities"]
        kp = s["recalled_partial"]
        ks = s["recalled_strict"]
        tot_gold += n
        tot_p += kp
        tot_s += ks

        p_ci = wilson_ci(kp, n)
        s_ci = wilson_ci(ks, n)

        summary_cat[cat] = {
            "prompts": s["prompt_count"],
            "gold_entities": n,
            "partial_recall_pct": round(kp / n * 100.0, 2) if n else 100.0,
            "partial_95ci": [round(p_ci[0], 2), round(p_ci[1], 2)],
            "strict_recall_pct": round(ks / n * 100.0, 2) if n else 100.0,
            "strict_95ci": [round(s_ci[0], 2), round(s_ci[1], 2)],
            "per_entity_type": s["per_entity_type"],
        }

    return {
        "dataset_file": dataset_path.name,
        "label": dataset_label,
        "total_prompts": len(prompts),
        "total_gold_entities": tot_gold,
        "overall_partial_recall_pct": round(tot_p / tot_gold * 100.0, 2) if tot_gold else 100.0,
        "overall_strict_recall_pct": round(tot_s / tot_gold * 100.0, 2) if tot_gold else 100.0,
        "categories": summary_cat,
    }


def main():
    print("=" * 80)
    print("EVALUASI SATU KALI HIMPUNAN FORMAT VARIATION v3 (SETELAH BUTIR 1 & 6)")
    print("=" * 80)

    # 1. Warmup
    api.sanitize_prompt(api.PromptRequest(text="Budi Santoso di Jakarta 081234567890."))

    # 2. Evaluate v3 ONCE
    v3_path = ART / "format_variation_test_v3.jsonl"
    print(f"Evaluating {v3_path.name} (fresh seed 20261105, 0 overlap)...")
    res_v3 = eval_dataset(v3_path, "v3 (himpunan segar baru, seed 20261105, 0 overlap, dievaluasi sekali)")

    # 3. Load or compute v1 and v2 for honest comparison
    v1_path = ART / "format_variation_test.jsonl"
    v2_path = ART / "format_variation_test_v2.jsonl"

    print(f"Evaluating {v1_path.name} (himpunan awal terpakai)...")
    res_v1 = eval_dataset(v1_path, "v1 (himpunan awal terpakai saat eksplorasi)")

    print(f"Evaluating {v2_path.name} (himpunan terpakai)...")
    res_v2 = eval_dataset(v2_path, "v2 (himpunan terpakai, berbagi seed/entitas dengan v1)")

    all_results = {
        "v1": res_v1,
        "v2": res_v2,
        "v3": res_v3,
    }

    out_file = ROOT / "reports" / "format_variation_honest_comparison.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(all_results, f, indent=2)

    # Print honest tables
    for ver_key, res in all_results.items():
        print("\n" + "=" * 90)
        print(f"TABEL EVALUASI {ver_key.upper()}: {res['label']}")
        print(f"File: {res['dataset_file']} | Prompts: {res['total_prompts']} | Gold Entities: {res['total_gold_entities']}")
        print("=" * 90)
        print(f"{'Kategori':<24} | {'Prompts':<8} | {'Gold':<6} | {'Strict Recall':<15} | {'Partial Recall':<15}")
        print("-" * 90)
        for cat, s in res["categories"].items():
            print(f"{cat:<24} | {s['prompts']:<8} | {s['gold_entities']:<6} | {s['strict_recall_pct']:>6.2f}%         | {s['partial_recall_pct']:>6.2f}%")
        print("-" * 90)
        print(f"{'OVERALL':<24} | {res['total_prompts']:<8} | {res['total_gold_entities']:<6} | {res['overall_strict_recall_pct']:>6.2f}%         | {res['overall_partial_recall_pct']:>6.2f}%")
        print("=" * 90)

    print(f"\nReport saved to: {out_file}")


if __name__ == "__main__":
    main()
