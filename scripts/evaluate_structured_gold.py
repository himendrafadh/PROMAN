"""Evaluasi K1 (Kebocoran) dan K2 (Recall) untuk Data Terstruktur dari Label Emas.

Mengevaluasi entitas terstruktur: NIK, NPWP, EMAIL, TELEPON, KARTU, API KEY
secara terpisah per himpunan data:
1. 5 Himpunan Kanonis:
   - SYNTH-DEV (Tuning, 500 prompt)
   - SYNTH-TEST-2 (Terpakai, 500 prompt)
   - SYNTH-TEST-3 (Independen, 500 prompt)
   - LONG-TEST (Terpakai, 100 prompt)
   - LONG-TEST-2 (Independen, 100 prompt)
   (Dicatat secara metodologis bahwa 5 himpunan ini adalah korpus khusus PERSON dengan N=0 entitas terstruktur emas)

2. Himpunan Pengujian Terstruktur Independen (Label Emas Bersih / Tanpa Overlap):
   - format_variation_test_v3.jsonl (NIK, NPWP, Telepon)
   - fresh_secrets_frozen_dataset.jsonl (Kartu Kredit, API Key)

3. Himpunan Pengujian Terstruktur Terpakai / Tuning:
   - format_variation_test_v2.jsonl (NIK, NPWP, Telepon)
   - secrets_eval_300.jsonl (Kartu Kredit, API Key)
   - npwp_frozen_dataset.jsonl (NPWP, NIK, Telepon)
   - english_test_50_prompts.jsonl (Email)

Menghitung N entitas, bocor, FN, recall, dan Wilson 95% CI per himpunan dan per tipe.
Menyimpan hasil ke reports/structured_gold_evaluation.json.
"""
from __future__ import annotations

import json
import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

os.environ.setdefault("TLDEXTRACT_CACHE", str(Path(tempfile.gettempdir()) / "tldextract"))
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ["INFERENCE_BACKEND"] = "onnx"

import main as api

STRUCTURED_TYPES = {
    "ID_NIK": "NIK",
    "ID_NPWP": "NPWP",
    "EMAIL_ADDRESS": "email",
    "ID_PHONE": "telepon",
    "CREDIT_CARD": "kartu",
    "API_KEY": "API key",
}


def wilson_ci(k: int, n: int, z: float = 1.95996) -> tuple[float, float]:
    if n == 0:
        return 0.0, 0.0
    p = k / n
    denom = 1 + z**2 / n
    centre = (p + z**2 / (2 * n)) / denom
    spread = z * math.sqrt((p * (1 - p) / n + z**2 / (4 * n**2))) / denom
    return max(0.0, (centre - spread) * 100.0), min(100.0, (centre + spread) * 100.0)


def evaluate_dataset_file(filepath: Path, dataset_name: str, status_label: str) -> dict:
    type_stats = {
        t: {
            "type_name": name,
            "gold_entities": 0,
            "recalled_entities": 0,
            "fn_entities": 0,
            "recall_pct": 0.0,
            "recall_95ci": [0.0, 0.0],
            "leaked_entities": 0,
            "leakage_pct": 0.0,
            "leakage_95ci": [0.0, 0.0],
        }
        for t, name in STRUCTURED_TYPES.items()
    }

    with open(filepath, "r", encoding="utf-8") as f:
        records = [json.loads(line) for line in f if line.strip()]

    prompt_count = 0
    for r in records:
        if r.get("category") == "negative_controls":
            continue
        prompt_count += 1
        text = r["text"]
        golds = r.get("gold") or r.get("entities") or r.get("gold_person") or []

        resp = api.sanitize_prompt(api.PromptRequest(text=text))
        masked = resp.masked_text
        preds = resp.extracted_entities

        for g in golds:
            t = g.get("type") or g.get("entity_type")
            if t not in STRUCTURED_TYPES:
                continue

            val = g.get("value")
            if not val and "start" in g and "end" in g:
                val = text[g["start"] : g["end"]]

            st = type_stats[t]
            st["gold_entities"] += 1

            # Recall: same type and overlapping span
            matched = any(
                p.entity_type == t and max(p.start, g["start"]) < min(p.end, g["end"])
                for p in preds
            )
            if matched:
                st["recalled_entities"] += 1
            else:
                st["fn_entities"] += 1

            # Leakage: verbatim value or >= half length in masked_text
            is_leaked = False
            if val:
                if val in masked:
                    is_leaked = True
                elif len(val) >= 8 and val[: len(val) // 2] in masked:
                    is_leaked = True
            if is_leaked:
                st["leaked_entities"] += 1

    # Compute percentages and Wilson CI
    tot_gold = 0
    tot_recalled = 0
    tot_fn = 0
    tot_leaked = 0

    for t, st in type_stats.items():
        n = st["gold_entities"]
        k_rec = st["recalled_entities"]
        k_leak = st["leaked_entities"]

        tot_gold += n
        tot_recalled += k_rec
        tot_fn += st["fn_entities"]
        tot_leaked += k_leak

        if n > 0:
            st["recall_pct"] = round(k_rec / n * 100.0, 2)
            rec_ci = wilson_ci(k_rec, n)
            st["recall_95ci"] = [round(rec_ci[0], 2), round(rec_ci[1], 2)]

            st["leakage_pct"] = round(k_leak / n * 100.0, 2)
            leak_ci = wilson_ci(k_leak, n)
            st["leakage_95ci"] = [round(leak_ci[0], 2), round(leak_ci[1], 2)]
        else:
            st["recall_pct"] = 100.0
            st["recall_95ci"] = [0.0, 0.0]
            st["leakage_pct"] = 0.0
            st["leakage_95ci"] = [0.0, 0.0]

    tot_rec_ci = wilson_ci(tot_recalled, tot_gold) if tot_gold > 0 else (0.0, 0.0)
    tot_leak_ci = wilson_ci(tot_leaked, tot_gold) if tot_gold > 0 else (0.0, 0.0)

    return {
        "dataset_name": dataset_name,
        "status_label": status_label,
        "file": str(filepath.relative_to(ROOT)),
        "prompt_count": prompt_count,
        "total_gold_structured_entities": tot_gold,
        "total_recalled": tot_recalled,
        "total_fn": tot_fn,
        "overall_recall_pct": round(tot_recalled / tot_gold * 100.0, 2) if tot_gold > 0 else 100.0,
        "overall_recall_95ci": [round(tot_rec_ci[0], 2), round(tot_rec_ci[1], 2)],
        "total_leaked": tot_leaked,
        "overall_leakage_pct": round(tot_leaked / tot_gold * 100.0, 2) if tot_gold > 0 else 0.0,
        "overall_leakage_95ci": [round(tot_leak_ci[0], 2), round(tot_leak_ci[1], 2)],
        "per_type": type_stats,
    }


def aggregate_group(datasets: list[dict], group_name: str, status_label: str) -> dict:
    type_stats = {
        t: {
            "type_name": name,
            "gold_entities": 0,
            "recalled_entities": 0,
            "fn_entities": 0,
            "recall_pct": 0.0,
            "recall_95ci": [0.0, 0.0],
            "leaked_entities": 0,
            "leakage_pct": 0.0,
            "leakage_95ci": [0.0, 0.0],
        }
        for t, name in STRUCTURED_TYPES.items()
    }

    tot_prompts = sum(d["prompt_count"] for d in datasets)
    tot_gold = sum(d["total_gold_structured_entities"] for d in datasets)
    tot_recalled = sum(d["total_recalled"] for d in datasets)
    tot_fn = sum(d["total_fn"] for d in datasets)
    tot_leaked = sum(d["total_leaked"] for d in datasets)

    for d in datasets:
        for t, st in d["per_type"].items():
            type_stats[t]["gold_entities"] += st["gold_entities"]
            type_stats[t]["recalled_entities"] += st["recalled_entities"]
            type_stats[t]["fn_entities"] += st["fn_entities"]
            type_stats[t]["leaked_entities"] += st["leaked_entities"]

    for t, st in type_stats.items():
        n = st["gold_entities"]
        k_rec = st["recalled_entities"]
        k_leak = st["leaked_entities"]
        if n > 0:
            st["recall_pct"] = round(k_rec / n * 100.0, 2)
            rec_ci = wilson_ci(k_rec, n)
            st["recall_95ci"] = [round(rec_ci[0], 2), round(rec_ci[1], 2)]
            st["leakage_pct"] = round(k_leak / n * 100.0, 2)
            leak_ci = wilson_ci(k_leak, n)
            st["leakage_95ci"] = [round(leak_ci[0], 2), round(leak_ci[1], 2)]
        else:
            st["recall_pct"] = 100.0
            st["recall_95ci"] = [0.0, 0.0]
            st["leakage_pct"] = 0.0
            st["leakage_95ci"] = [0.0, 0.0]

    tot_rec_ci = wilson_ci(tot_recalled, tot_gold) if tot_gold > 0 else (0.0, 0.0)
    tot_leak_ci = wilson_ci(tot_leaked, tot_gold) if tot_gold > 0 else (0.0, 0.0)

    return {
        "group_name": group_name,
        "status_label": status_label,
        "total_prompts": tot_prompts,
        "total_gold_structured_entities": tot_gold,
        "total_recalled": tot_recalled,
        "total_fn": tot_fn,
        "overall_recall_pct": round(tot_recalled / tot_gold * 100.0, 2) if tot_gold > 0 else 100.0,
        "overall_recall_95ci": [round(tot_rec_ci[0], 2), round(tot_rec_ci[1], 2)],
        "total_leaked": tot_leaked,
        "overall_leakage_pct": round(tot_leaked / tot_gold * 100.0, 2) if tot_gold > 0 else 0.0,
        "overall_leakage_95ci": [round(tot_leak_ci[0], 2), round(tot_leak_ci[1], 2)],
        "per_type": type_stats,
    }


def main():
    print("=" * 80)
    print("EVALUASI K1 (KEBOCORAN) & K2 (RECALL) DATA TERSTRUKTUR DARI LABEL EMAS")
    print("=" * 80)

    commit_sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=str(ROOT)).decode("utf-8").strip()

    # 1. Evaluasi 5 Himpunan Kanonis
    canonical_specs = [
        ("SYNTH-DEV", "tuning (tandai: 0 label emas terstruktur)", ROOT / "eval/ner_diagnosis/artifacts/synthetic_person_prompts.jsonl"),
        ("SYNTH-TEST-2", "terpakai (0 label emas terstruktur)", ROOT / "eval/ner_diagnosis/artifacts/synth_test2_frozen.jsonl"),
        ("SYNTH-TEST-3", "independen (0 label emas terstruktur)", ROOT / "eval/ner_diagnosis/artifacts/synth_test3_500_prompts.jsonl"),
        ("LONG-TEST", "terpakai (0 label emas terstruktur)", ROOT / "eval/ner_diagnosis/artifacts/long_test_100_prompts.jsonl"),
        ("LONG-TEST-2", "independen (0 label emas terstruktur)", ROOT / "eval/ner_diagnosis/artifacts/long_test2_100_prompts.jsonl"),
    ]

    canonical_results = {}
    print("\n--- [1] 5 Himpunan Kanonis ---")
    for name, lbl, p in canonical_specs:
        print(f"Mengevaluasi {name} ({p.name})...")
        res = evaluate_dataset_file(p, name, lbl)
        canonical_results[name] = res
        print(f"  {name}: {res['prompt_count']} prompts, Gold Entitas Terstruktur: {res['total_gold_structured_entities']}")

    # 2. Evaluasi Himpunan Independen Terstruktur
    indep_specs = [
        ("Format Variation v3", "independen (seed 20261105, 0 overlap)", ROOT / "eval/ner_diagnosis/artifacts/format_variation_test_v3.jsonl"),
        ("Fresh Secrets", "independen (seed 202611059, 0 overlap)", ROOT / "eval/ner_diagnosis/artifacts/fresh_secrets_frozen_dataset.jsonl"),
    ]

    indep_results = {}
    print("\n--- [2] Himpunan Pengujian Independen Terstruktur ---")
    for name, lbl, p in indep_specs:
        print(f"Mengevaluasi {name} ({p.name})...")
        res = evaluate_dataset_file(p, name, lbl)
        indep_results[name] = res
        print(f"  {name}: {res['prompt_count']} prompts, Gold: {res['total_gold_structured_entities']}, Recall: {res['overall_recall_pct']}%, Leaked: {res['overall_leakage_pct']}%")

    indep_group = aggregate_group(list(indep_results.values()), "Total Independen Terstruktur", "independen")

    # 3. Evaluasi Himpunan Terpakai / Tuning Terstruktur
    used_specs = [
        ("Format Variation v2", "terpakai (berbagi seed dengan v1)", ROOT / "eval/ner_diagnosis/artifacts/format_variation_test_v2.jsonl"),
        ("Secrets 300", "terpakai (eksplorasi)", ROOT / "eval/ner_diagnosis/artifacts/secrets_eval_300.jsonl"),
        ("NPWP Frozen", "terpakai (analisis NPWP)", ROOT / "eval/ner_diagnosis/artifacts/npwp_frozen_dataset.jsonl"),
        ("English Prompts", "terpakai (email & person)", ROOT / "eval/ner_diagnosis/artifacts/english_test_50_prompts.jsonl"),
    ]

    used_results = {}
    print("\n--- [3] Himpunan Pengujian Terpakai / Tuning Terstruktur ---")
    for name, lbl, p in used_specs:
        print(f"Mengevaluasi {name} ({p.name})...")
        res = evaluate_dataset_file(p, name, lbl)
        used_results[name] = res
        print(f"  {name}: {res['prompt_count']} prompts, Gold: {res['total_gold_structured_entities']}, Recall: {res['overall_recall_pct']}%, Leaked: {res['overall_leakage_pct']}%")

    used_group = aggregate_group(list(used_results.values()), "Total Terpakai / Tuning Terstruktur", "terpakai")

    report_payload = {
        "commit_sha": commit_sha,
        "methodology": "Evaluasi K1 (kebocoran) dan K2 (recall) dari label emas data terstruktur (NIK, NPWP, email, telepon, kartu, API key). Memisahkan secara tegas himpunan independen, terpakai, dan 5 himpunan kanonis.",
        "canonical_datasets": canonical_results,
        "structured_independent_datasets": indep_results,
        "structured_independent_aggregate": indep_group,
        "structured_used_datasets": used_results,
        "structured_used_aggregate": used_group,
    }

    out_file = ROOT / "reports/structured_gold_evaluation.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(report_payload, f, indent=2)

    print(f"\n[OK] Laporan evaluasi label emas disimpan ke: {out_file}")
    print("\n=== RINGKASAN INDEPENDEN ===")
    print(f"Total Gold Entitas: {indep_group['total_gold_structured_entities']}")
    print(f"K1 Kebocoran: {indep_group['overall_leakage_pct']}% ({indep_group['total_leaked']}/{indep_group['total_gold_structured_entities']}) [95% CI: {indep_group['overall_leakage_95ci']}]")
    print(f"K2 Recall:    {indep_group['overall_recall_pct']}% ({indep_group['total_recalled']}/{indep_group['total_gold_structured_entities']}) [95% CI: {indep_group['overall_recall_95ci']}]")
    for t, st in indep_group["per_type"].items():
        if st["gold_entities"] > 0:
            print(f"  - {st['type_name']} (N={st['gold_entities']}): Recall={st['recall_pct']}% {st['recall_95ci']}, Leaked={st['leakage_pct']}% {st['leakage_95ci']}")


if __name__ == "__main__":
    main()
