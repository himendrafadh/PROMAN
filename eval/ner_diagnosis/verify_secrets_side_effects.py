"""Verify secrets layer side effects across SYNTH-DEV (500) and 4 consumption sets (1,200):
- Counts CARD and APIKEY entities in v8 vs v7
- Compares masked_text SHA-256 hash per prompt between v7 and v8
- Asserts 0 differences
- Outputs reports/secrets_side_effects_audit.json
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List

os.environ.setdefault("TLDEXTRACT_CACHE", str(Path(tempfile.gettempdir()) / "tldextract"))
os.environ.setdefault("TLDEXTRACT_PUBLIC_SUFFIX_LIST_URLS", "")
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ["INFERENCE_BACKEND"] = "onnx"

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "eval/ner_diagnosis")]
ART = ROOT / "eval/ner_diagnosis/artifacts"

import main as api_v8

DATASETS = [
    ("SYNTH-DEV", ART / "synthetic_person_prompts.jsonl", 500),
    ("SYNTH-TEST-2", ART / "synth_test2_frozen.jsonl", 500),
    ("SYNTH-TEST-3", ART / "synth_test3_500_prompts.jsonl", 500),
    ("LONG-TEST", ART / "long_test_100_prompts.jsonl", 100),
    ("LONG-TEST-2", ART / "long_test2_100_prompts.jsonl", 100),
]

def hash_str(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()

def main():
    print("=" * 80)
    print("AUDITING SECRETS LAYER SIDE EFFECTS ACROSS 1,700 PROMPTS (v7 vs v8)")
    print("=" * 80)

    total_prompts_checked = 0
    total_diffs = 0
    total_v8_cards = 0
    total_v8_apikeys = 0

    results = {
        "description": "Side-effects audit of CARD & APIKEY recognizers on 1,700 non-secret prompts",
        "total_prompts": 0,
        "total_differences": 0,
        "total_v8_card_fps": 0,
        "total_v8_apikey_fps": 0,
        "datasets": {}
    }

    for dname, dpath, expected_count in DATASETS:
        print(f"\nEvaluating dataset {dname} ({dpath.name})...")
        with open(dpath, "r", encoding="utf-8") as f:
            prompts = [json.loads(l) for l in f if l.strip()]
        assert len(prompts) == expected_count, f"Expected {expected_count}, got {len(prompts)}"

        # 1. Run v7 via isolated subprocess
        v7_tmp = ART / f"{dname.lower()}_v7_masked_cache.jsonl"
        if not v7_tmp.exists():
            print(f"  Generating v7 baseline masked_text via isolated subprocess...")
            cmd = [
                sys.executable,
                str(ROOT / "eval/ner_diagnosis/run_v7_masked_text.py"),
                str(dpath),
                str(v7_tmp),
            ]
            subprocess.run(cmd, check=True)

        with open(v7_tmp, "r", encoding="utf-8") as f:
            v7_records = [json.loads(l) for l in f if l.strip()]

        v7_map = {r["id"]: r for r in v7_records}

        # 2. Run v8 and compare
        different_prompts = []
        d_v8_cards = 0
        d_v8_apikeys = 0

        for p in prompts:
            pid = str(p.get("id", ""))
            text = p["text"]
            v7_item = v7_map[pid]
            v7_masked = v7_item["masked_text"]
            v7_hash = hash_str(v7_masked)

            resp_v8 = api_v8.sanitize_prompt(api_v8.PromptRequest(text=text))
            v8_masked = resp_v8.masked_text
            v8_hash = hash_str(v8_masked)

            cards = [e for e in resp_v8.extracted_entities if e.entity_type == "CREDIT_CARD"]
            apikeys = [e for e in resp_v8.extracted_entities if e.entity_type == "API_KEY"]

            d_v8_cards += len(cards)
            d_v8_apikeys += len(apikeys)

            if v7_hash != v8_hash or len(cards) > 0 or len(apikeys) > 0:
                different_prompts.append({
                    "id": pid,
                    "v7_hash": v7_hash,
                    "v8_hash": v8_hash,
                    "v8_cards": len(cards),
                    "v8_apikeys": len(apikeys),
                    "v7_masked_text": v7_masked[:120],
                    "v8_masked_text": v8_masked[:120],
                })

        print(f"  v7 vs v8 masked_text identical: {len(prompts) - len(different_prompts)}/{len(prompts)}")
        print(f"  v8 CARD FP count:   {d_v8_cards}")
        print(f"  v8 APIKEY FP count: {d_v8_apikeys}")
        print(f"  Different prompts:  {len(different_prompts)}")

        results["datasets"][dname] = {
            "num_prompts": len(prompts),
            "v7_vs_v8_identical_count": len(prompts) - len(different_prompts),
            "different_prompts_count": len(different_prompts),
            "v8_card_fps": d_v8_cards,
            "v8_apikey_fps": d_v8_apikeys,
            "different_prompts": different_prompts,
        }

        total_prompts_checked += len(prompts)
        total_diffs += len(different_prompts)
        total_v8_cards += d_v8_cards
        total_v8_apikeys += d_v8_apikeys

    results["total_prompts"] = total_prompts_checked
    results["total_differences"] = total_diffs
    results["total_v8_card_fps"] = total_v8_cards
    results["total_v8_apikey_fps"] = total_v8_apikeys

    out_file = ROOT / "reports" / "secrets_side_effects_audit.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)

    print("\n" + "=" * 80)
    print(f"OVERALL SUMMARY: {total_prompts_checked} PROMPTS AUDITED")
    print(f"Total differences in masked_text: {total_diffs}")
    print(f"Total v8 CARD False Positives:   {total_v8_cards}")
    print(f"Total v8 APIKEY False Positives: {total_v8_apikeys}")
    print(f"REPORT SAVED TO: {out_file}")
    print("=" * 80)

    if total_diffs > 0 or total_v8_cards > 0 or total_v8_apikeys > 0:
        print("ERROR: Side effects detected!")
        sys.exit(1)
    else:
        print("SUCCESS: 0 side effects! Perfectly clean v7 parity maintained.")

if __name__ == "__main__":
    main()
