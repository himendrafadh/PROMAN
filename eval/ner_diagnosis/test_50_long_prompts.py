"""Evaluation of 50 long prompts (1000-3500 chars) from SYNTH-DEV.
Constructed with 1-3 names in start, middle, and chunk-boundary positions (fixed seed=42).
Compares Jalur Baru v2 (chunk-aware single request) vs Jalur Lama (per potongan teks).
Reports partial recall and fragment leakage strictly without post-hoc tuning.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "eval/ner_diagnosis")]
ART = ROOT / "eval/ner_diagnosis/artifacts"

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

import main as api
from person_dev_experiments import read_jsonl
from person_metrics import evaluate


def build_50_long_prompts(seed: int = 42) -> list[dict]:
    random.seed(seed)
    raw_prompts = read_jsonl(ART / "synthetic_person_prompts.jsonl")

    # Pool of name-containing sentences
    name_samples = []
    filler_sentences = []

    for p in raw_prompts:
        txt = p["text"].strip()
        gp = p.get("gold_person", [])
        if gp:
            name_samples.append((txt, gp))
        else:
            filler_sentences.append(txt)

    prompts_50 = []
    for prompt_idx in range(50):
        target_len = random.randint(1000, 3500)
        num_names = random.randint(1, 3)

        # Decide slots for names: 'start', 'middle', 'boundary' (if target_len > 2400)
        slots = ["start", "middle", "boundary"][:num_names]
        if num_names == 1:
            slots = [random.choice(["start", "middle", "boundary"] if target_len > 2400 else ["start", "middle"])]

        # Pick distinct name samples
        chosen_names = random.sample(name_samples, num_names)

        # Build segments
        segments = []
        gold_entities = []
        current_len = 0

        # Create structured text with names at designated positions
        for slot, (name_txt, gold_list) in zip(slots, chosen_names):
            # Fill with filler sentences until slot position
            if slot == "start":
                # Put name near the very beginning
                fill = " "
            elif slot == "middle":
                needed = int(target_len * 0.45) - current_len
                fill_parts = []
                while len(" ".join(fill_parts)) < needed:
                    fill_parts.append(random.choice(filler_sentences))
                fill = " " + " ".join(fill_parts) + " "
            elif slot == "boundary":
                needed = max(0, 2450 - current_len) if target_len > 2500 else max(0, int(target_len * 0.75) - current_len)
                fill_parts = []
                while len(" ".join(fill_parts)) < needed:
                    fill_parts.append(random.choice(filler_sentences))
                fill = " " + " ".join(fill_parts) + " "

            segments.append(fill)
            current_len += len(fill)

            # Record gold entities with adjusted offsets
            name_start_offset = current_len
            segments.append(name_txt)
            for g in gold_list:
                val = g["value"]
                rel_pos = name_txt.find(val)
                if rel_pos != -1:
                    gold_entities.append({
                        "type": "PERSON",
                        "start": name_start_offset + rel_pos,
                        "end": name_start_offset + rel_pos + len(val),
                        "value": val,
                        "slot": slot,
                    })
            current_len += len(name_txt)

        # Fill remaining space up to target_len
        remaining = target_len - current_len
        if remaining > 0:
            fill_parts = []
            while len(" ".join(fill_parts)) < remaining:
                fill_parts.append(random.choice(filler_sentences))
            tail = " " + " ".join(fill_parts)
            segments.append(tail[:remaining])

        full_text = "".join(segments)

        # Verify all gold entity values match text slices exactly
        valid_gold = []
        for g in gold_entities:
            if full_text[g["start"] : g["end"]] == g["value"]:
                valid_gold.append(g)

        prompts_50.append({
            "id": prompt_idx,
            "target_len": target_len,
            "actual_len": len(full_text),
            "text": full_text,
            "entities": valid_gold,
        })

    return prompts_50


def evaluate_new_pipeline(dataset: list[dict]) -> tuple[list[dict], dict]:
    """Jalur Baru v2: Full text directly through sanitize_prompt."""
    records = []
    for item in dataset:
        resp = api.sanitize_prompt(api.PromptRequest(text=item["text"]))
        pred_all = [
            {
                "entity_type": e.entity_type,
                "start": e.start,
                "end": e.end,
                "score": e.score,
                "value": item["text"][e.start : e.end],
            }
            for e in resp.extracted_entities
            if e.entity_type == "PERSON"
        ]
        records.append({
            "id": item["id"],
            "text": item["text"],
            "gold_person": item["entities"],
            "pred_all": pred_all,
            "masked_text": resp.masked_text,
        })
    metrics = evaluate(records)
    return records, metrics


def evaluate_old_chunked_pipeline(dataset: list[dict]) -> tuple[list[dict], dict]:
    """Jalur Lama: Process per potongan teks pendek (slice <= 500 chars) then merge offsets."""
    records = []
    for item in dataset:
        full_text = item["text"]
        pred_all = []
        masked_chunks = []

        # Split into chunks around sentence boundaries <= 500 characters
        chunk_size = 500
        start_idx = 0
        while start_idx < len(full_text):
            end_idx = min(start_idx + chunk_size, len(full_text))
            # Try to break at whitespace or sentence end if not at EOF
            if end_idx < len(full_text):
                space_pos = full_text.rfind(" ", start_idx, end_idx)
                if space_pos != -1 and space_pos > start_idx + 100:
                    end_idx = space_pos + 1
            chunk_txt = full_text[start_idx:end_idx]

            resp = api.sanitize_prompt(api.PromptRequest(text=chunk_txt))
            for e in resp.extracted_entities:
                if e.entity_type == "PERSON":
                    pred_all.append({
                        "entity_type": e.entity_type,
                        "start": start_idx + e.start,
                        "end": start_idx + e.end,
                        "score": e.score,
                        "value": chunk_txt[e.start : e.end],
                    })
            masked_chunks.append(resp.masked_text)
            start_idx = end_idx

        # Deduplicate overlapping spans if any
        sorted_preds = sorted(pred_all, key=lambda x: (x["start"], x["end"]))
        dedup_preds = []
        for p in sorted_preds:
            if not dedup_preds or p["start"] >= dedup_preds[-1]["end"]:
                dedup_preds.append(p)

        records.append({
            "id": item["id"],
            "text": item["text"],
            "gold_person": item["entities"],
            "pred_all": dedup_preds,
            "masked_text": "".join(masked_chunks),
        })
    metrics = evaluate(records)
    return records, metrics


def main():
    print("=" * 70)
    print("3. UJI 50 PROMPT PANJANG (1000-3500 KARAKTER) DARI SYNTH-DEV")
    print("=" * 70)

    dataset = build_50_long_prompts(seed=42)
    total_gold = sum(len(p["entities"]) for p in dataset)
    lens = [p["actual_len"] for p in dataset]
    print(f"Dibangun 50 prompt panjang dari SYNTH-DEV (seed=42).")
    print(f"  Rentang panjang: min={min(lens)}, max={max(lens)}, rata-rata={sum(lens)/len(lens):.1f} karakter.")
    print(f"  Total entitas gold PERSON: {total_gold} nama (1-3 nama per prompt).")

    # Evaluate Jalur Baru v2
    print("\n[1] Menjalankan Jalur Baru v2 (Single Request, Chunk-Aware)...")
    rec_new, metrics_new = evaluate_new_pipeline(dataset)

    # Evaluate Jalur Lama
    print("\n[2] Menjalankan Jalur Lama (Per Potongan Teks <=500 chars)...")
    rec_old, metrics_old = evaluate_old_chunked_pipeline(dataset)

    # Compare
    new_partial_r = metrics_new["partial"]["recall"] * 100.0
    old_partial_r = metrics_old["partial"]["recall"] * 100.0
    new_leak = metrics_new["fragment_leakage"]["leaked"]
    old_leak = metrics_old["fragment_leakage"]["leaked"]
    leak_total = metrics_new["fragment_leakage"]["total"]

    print("\n" + "=" * 70)
    print("HASIL KOMPARASI: JALUR BARU v2 VS JALUR LAMA (PER POTONGAN TEKS)")
    print("=" * 70)
    print(f"Metrik Evaluasi               | Jalur Baru v2 (Chunk-Aware) | Jalur Lama (Per Potongan) | Delta")
    print(f"------------------------------|-----------------------------|---------------------------|-------")
    print(f"Partial Recall                | {new_partial_r:6.2f}%                     | {old_partial_r:6.2f}%                   | {new_partial_r - old_partial_r:+5.2f} pp")
    print(f"Strict Recall                 | {metrics_new['strict']['recall']*100:6.2f}%                     | {metrics_old['strict']['recall']*100:6.2f}%                   | {metrics_new['strict']['recall']*100 - metrics_old['strict']['recall']*100:+5.2f} pp")
    print(f"Partial F1                    | {metrics_new['partial']['f1']*100:6.2f}%                     | {metrics_old['partial']['f1']*100:6.2f}%                   | {metrics_new['partial']['f1']*100 - metrics_old['partial']['f1']*100:+5.2f} pp")
    print(f"Kebocoran Fragmen (Leaked)    | {new_leak:3d} / {leak_total:3d} ({new_leak/leak_total*100:5.2f}%)       | {old_leak:3d} / {leak_total:3d} ({old_leak/leak_total*100:5.2f}%)     | {new_leak - old_leak:+3d}")

    # Save summary artifact
    out_file = ART / "long_prompts_50_comparison.json"
    summary = {
        "num_prompts": len(dataset),
        "total_gold_entities": total_gold,
        "seed": 42,
        "length_stats": {"min": min(lens), "max": max(lens), "mean": sum(lens)/len(lens)},
        "jalur_baru_v2": {
            "partial_recall": metrics_new["partial"]["recall"],
            "strict_recall": metrics_new["strict"]["recall"],
            "partial_f1": metrics_new["partial"]["f1"],
            "fragment_leakage": metrics_new["fragment_leakage"],
        },
        "jalur_lama_chunked": {
            "partial_recall": metrics_old["partial"]["recall"],
            "strict_recall": metrics_old["strict"]["recall"],
            "partial_f1": metrics_old["partial"]["f1"],
            "fragment_leakage": metrics_old["fragment_leakage"],
        },
    }
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    print(f"\nHasil perbandingan 50 prompt panjang disimpan ke: {out_file}")


if __name__ == "__main__":
    main()
