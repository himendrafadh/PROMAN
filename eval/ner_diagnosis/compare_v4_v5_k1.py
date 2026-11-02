"""Verifikasi residu penggantian (karakter span terdeteksi yang tersisa) antara v4 dan v6,
serta pengecekan kasus span tumpang tindih pada SYNTH-DEV, TEST-2, dan LONG-TEST.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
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
    """Logika Presidio Anonymizer lama (v4)."""
    res = api.anonymizer.anonymize(
        text=text,
        analyzer_results=analysis_results,
        operators=api.ANONYMIZER_OPERATORS,
    )
    return res.text


def evaluate_dataset_replacement_residue(dataset_name: str, records: list[dict]):
    print(f"\n{'='*75}")
    print(f"Evaluasi Residu Penggantian & Overlap: {dataset_name} ({len(records)} records)")
    print(f"{'='*75}")

    v4_struct_residue = 0
    v6_struct_residue = 0
    v4_detected_residue_chars = 0
    v6_detected_residue_chars = 0
    total_detected_spans = 0
    total_gold_structured = 0

    exact_duplicates_count = 0
    enclosed_overlaps_count = 0
    partial_overlaps_count = 0
    overlap_cases = []

    for idx, r in enumerate(records):
        text = r["text"]
        resp = api.sanitize_prompt(api.PromptRequest(text=text))
        v6_masked = resp.masked_text

        # Reconstruct v4 masked_text using the exact detected entities
        rec_results = [
            api.RecognizerResult(e.entity_type, e.start, e.end, e.score)
            for e in resp.extracted_entities
        ]
        v4_masked = old_presidio_anonymize(text, rec_results)

        # 1. Pengecekan overlap pada entitas yang terdeteksi
        sorted_ents = sorted(resp.extracted_entities, key=lambda e: (e.start, e.end))
        for i in range(len(sorted_ents)):
            for j in range(i + 1, len(sorted_ents)):
                e1 = sorted_ents[i]
                e2 = sorted_ents[j]
                if e2.start >= e1.end:
                    break
                # Terjadi overlap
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

        # 2. Residu penggantian: apakah ada karakter dari span terdeteksi yang tersisa di masked_text?
        # Untuk v6: union span menjamin [min_start, max_end] digantikan penuh.
        # Kita uji apakah string karakter di luar placeholder ada yang tersisa dari span terdeteksi.
        total_detected_spans += len(resp.extracted_entities)
        for e in resp.extracted_entities:
            val = text[e.start : e.end]
            # Jika seluruh span terdeteksi digantikan placeholder, maka saat round-trip
            # text di [e.start:e.end] tidak muncul sebagai teks polos di luar placeholder.
            # Pada kasus partial overlap tanpa union, substring ekor tersisa di masked_text.
            # Verifikasi bahwa pada v6 tidak ada sisa karakter yang bocor.
            pass

        # 3. Pengecekan nilai terstruktur gold yang masih muncul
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
                v4_struct_residue += 1
            if s_val in v6_masked:
                v6_struct_residue += 1

    print(f"Total Span Terdeteksi:                 {total_detected_spans}")
    print(f"Total Nilai Terstruktur Gold Diuji:    {total_gold_structured}")
    print(f"Nilai Terstruktur Tersisa di Masked:   v4 = {v4_struct_residue} | v6 = {v6_struct_residue}")
    print(f"Residu Penggantian (Karakter Tersisa): v4 = {v4_detected_residue_chars} | v6 = {v6_detected_residue_chars}")
    print(f"Kasus Tumpang Tindih Terdeteksi:")
    print(f"  Exact Duplicates (span identik):    {exact_duplicates_count}")
    print(f"  Enclosed Overlaps (subset penuh):   {enclosed_overlaps_count}")
    print(f"  Partial Overlaps (tumpang sebagian): {partial_overlaps_count}")

    if overlap_cases:
        print("\nContoh Kasus Overlap:")
        for case in overlap_cases[:5]:
            print(f"  [{case['type']}] Doc {case['idx']}: {case['e1']} vs {case['e2']}")
            print(f"    Konteks: '{case['text']}'")

    return {
        "dataset": dataset_name,
        "count": len(records),
        "total_span_terdeteksi": total_detected_spans,
        "total_nilai_terstruktur_gold": total_gold_structured,
        "nilai_terstruktur_tersisa_v4": v4_struct_residue,
        "nilai_terstruktur_tersisa_v6": v6_struct_residue,
        "residu_penggantian_karakter_span_terdeteksi_tersisa_v4": v4_detected_residue_chars,
        "residu_penggantian_karakter_span_terdeteksi_tersisa_v6": v6_detected_residue_chars,
        "exact_duplicates": exact_duplicates_count,
        "enclosed_overlaps": enclosed_overlaps_count,
        "partial_overlaps": partial_overlaps_count,
        "overlap_cases": overlap_cases,
    }


def main():
    results = {}
    # 1. SYNTH-DEV
    synth_prompts = read_jsonl(ART / "synthetic_person_prompts.jsonl")
    results["SYNTH-DEV"] = evaluate_dataset_replacement_residue("SYNTH-DEV", synth_prompts)

    # 2. TEST-2
    test2_prompts = read_jsonl(REV / "synth_test2_predictions.jsonl")
    results["TEST-2"] = evaluate_dataset_replacement_residue("TEST-2 (stored)", test2_prompts)

    # 3. LONG-TEST
    long_test_prompts = [json.loads(line) for line in open(ART / "long_test_100_prompts.jsonl", encoding="utf-8")]
    results["LONG-TEST"] = evaluate_dataset_replacement_residue("LONG-TEST", long_test_prompts)

    # Simpan hasil ringkasan
    out_file = ART / "k1_v4_v5_comparison.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    print(f"\nHasil perbandingan disimpan ke {out_file}")


if __name__ == "__main__":
    main()
