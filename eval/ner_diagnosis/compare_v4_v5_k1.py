"""Script to compare K1 (structured leaks + fragment leaks) between v4 and v5,
and check for overlapping spans across SYNTH-DEV, TEST-2, and LONG-TEST.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]
ART = ROOT / "eval/ner_diagnosis/artifacts"
REV = ART / "person_revision"

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

import main as api
from person_dev_experiments import read_jsonl


def old_presidio_anonymize(text: str, analysis_results: list) -> str:
    """Old v4 Presidio Anonymizer logic."""
    res = api.anonymizer.anonymize(
        text=text,
        analyzer_results=analysis_results,
        operators=api.ANONYMIZER_OPERATORS,
    )
    return res.text


def get_name_tokens_ge3(name: str) -> list[str]:
    """Get lexical tokens with >= 3 unicode letters from a gold name."""
    tokens = re.findall(r"\w+|[^\w\s]", name, flags=re.UNICODE)
    return [t for t in tokens if len(re.findall(r"[^\W\d_]", t, flags=re.UNICODE)) >= 3]


def evaluate_dataset_k1(dataset_name: str, records: list[dict]):
    print(f"\n{'='*70}")
    print(f"Evaluasi K1 & Overlap: {dataset_name} ({len(records)} records)")
    print(f"{'='*70}")

    v4_struct_leaks = 0
    v5_struct_leaks = 0
    v4_fragment_leaks = 0
    v5_fragment_leaks = 0
    total_gold_persons = 0
    total_gold_structured = 0

    exact_duplicates_count = 0
    enclosed_overlaps_count = 0
    partial_overlaps_count = 0
    overlap_cases = []

    for idx, r in enumerate(records):
        text = r["text"]
        resp = api.sanitize_prompt(api.PromptRequest(text=text))
        v5_masked = resp.masked_text

        # Reconstruct v4 masked_text using the exact detected entities
        # By converting extracted_entities back to RecognizerResult for presidio anonymizer
        rec_results = [
            api.RecognizerResult(e.entity_type, e.start, e.end, e.score)
            for e in resp.extracted_entities
        ]
        v4_masked = old_presidio_anonymize(text, rec_results)

        # 1. Check overlaps in detected entities
        sorted_ents = sorted(resp.extracted_entities, key=lambda e: (e.start, e.end))
        for i in range(len(sorted_ents)):
            for j in range(i + 1, len(sorted_ents)):
                e1 = sorted_ents[i]
                e2 = sorted_ents[j]
                if e2.start >= e1.end:
                    break
                # Overlap exists!
                if e1.start == e2.start and e1.end == e2.end:
                    exact_duplicates_count += 1
                    overlap_cases.append({
                        "type": "exact_duplicate",
                        "idx": idx,
                        "text": text[max(0, e1.start-10):min(len(text), e1.end+10)],
                        "e1": f"{e1.entity_type}({e1.start}:{e1.end})={e1.entity_value}",
                        "e2": f"{e2.entity_type}({e2.start}:{e2.end})={e2.entity_value}",
                    })
                elif (e1.start <= e2.start and e1.end >= e2.end) or (e2.start <= e1.start and e2.end >= e1.end):
                    enclosed_overlaps_count += 1
                    overlap_cases.append({
                        "type": "enclosed_overlap",
                        "idx": idx,
                        "text": text[max(0, min(e1.start, e2.start)-10):min(len(text), max(e1.end, e2.end)+10)],
                        "e1": f"{e1.entity_type}({e1.start}:{e1.end})={e1.entity_value}",
                        "e2": f"{e2.entity_type}({e2.start}:{e2.end})={e2.entity_value}",
                    })
                else:
                    partial_overlaps_count += 1
                    overlap_cases.append({
                        "type": "partial_overlap",
                        "idx": idx,
                        "text": text[max(0, min(e1.start, e2.start)-10):min(len(text), max(e1.end, e2.end)+10)],
                        "e1": f"{e1.entity_type}({e1.start}:{e1.end})={e1.entity_value}",
                        "e2": f"{e2.entity_type}({e2.start}:{e2.end})={e2.entity_value}",
                    })

        # 2. Check gold structured leaks
        gold_structured = []
        if "structured_vals" in r:
            gold_structured = r["structured_vals"]
        elif "gold_entities" in r:
            gold_structured = [e["value"] for e in r["gold_entities"] if e.get("entity_type") != "PERSON"]
        elif "gold_structured" in r:
            gold_structured = [e["value"] for e in r["gold_structured"]]

        total_gold_structured += len(gold_structured)
        for s_val in gold_structured:
            if s_val in v4_masked:
                v4_struct_leaks += 1
            if s_val in v5_masked:
                v5_struct_leaks += 1

        # 3. Check gold person fragment leaks
        gold_persons = []
        if "gold_person" in r:
            gold_persons = r["gold_person"]
        elif "gold_entities" in r:
            gold_persons = [e for e in r["gold_entities"] if e.get("entity_type") == "PERSON"]

        total_gold_persons += len(gold_persons)
        for gp in gold_persons:
            p_val = gp["value"] if isinstance(gp, dict) else str(gp)
            tokens = get_name_tokens_ge3(p_val)
            if not tokens:
                continue

            # Does any token leak into masked_text?
            v4_leaked = any(tok in v4_masked for tok in tokens)
            v5_leaked = any(tok in v5_masked for tok in tokens)

            if v4_leaked:
                v4_fragment_leaks += 1
            if v5_leaked:
                v5_fragment_leaks += 1

    print(f"Total Gold Persons Checked:    {total_gold_persons}")
    print(f"Total Gold Structured Checked: {total_gold_structured}")
    print(f"Structured PII Leaks:          v4 = {v4_struct_leaks} | v5 = {v5_struct_leaks}")
    print(f"Name Fragment Leaks:           v4 = {v4_fragment_leaks} | v5 = {v5_fragment_leaks}")
    print(f"Overlap Cases Detected:")
    print(f"  Exact Duplicates (same span): {exact_duplicates_count}")
    print(f"  Enclosed Overlaps (subset):  {enclosed_overlaps_count}")
    print(f"  Partial Overlaps (boundary): {partial_overlaps_count}")

    if overlap_cases:
        print("\nContoh Kasus Overlap:")
        for case in overlap_cases[:5]:
            print(f"  [{case['type']}] Doc {case['idx']}: {case['e1']} vs {case['e2']}")
            print(f"    Context: '{case['text']}'")

    return {
        "dataset": dataset_name,
        "count": len(records),
        "v4_struct_leaks": v4_struct_leaks,
        "v5_struct_leaks": v5_struct_leaks,
        "v4_fragment_leaks": v4_fragment_leaks,
        "v5_fragment_leaks": v5_fragment_leaks,
        "total_gold_persons": total_gold_persons,
        "total_gold_structured": total_gold_structured,
        "exact_duplicates": exact_duplicates_count,
        "enclosed_overlaps": enclosed_overlaps_count,
        "partial_overlaps": partial_overlaps_count,
        "overlap_cases": overlap_cases,
    }


def main():
    results = {}
    # 1. SYNTH-DEV
    synth_prompts = read_jsonl(ART / "synthetic_person_prompts.jsonl")
    results["SYNTH-DEV"] = evaluate_dataset_k1("SYNTH-DEV", synth_prompts)

    # 2. TEST-2
    test2_prompts = read_jsonl(REV / "synth_test2_predictions.jsonl")
    results["TEST-2"] = evaluate_dataset_k1("TEST-2 (stored)", test2_prompts)

    # 3. LONG-TEST
    long_test_prompts = [json.loads(line) for line in open(ART / "long_test_100_prompts.jsonl", encoding="utf-8")]
    results["LONG-TEST"] = evaluate_dataset_k1("LONG-TEST", long_test_prompts)

    # Save summary
    out_file = ART / "k1_v4_v5_comparison.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    print(f"\nSaved comparison to {out_file}")


if __name__ == "__main__":
    main()
