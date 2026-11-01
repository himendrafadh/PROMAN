"""Script to build, freeze, and evaluate LONG-TEST (100 prompts, 1000-3500 chars).
Protocol:
1. Seed = 2026 (new, fixed).
2. Uses unused name pool from SYNTH-DEV (not in LONG-DEV).
3. Positions: start, middle, end, segment boundary (~2400 chars).
4. Freezes dataset to long_test_100_prompts.jsonl with SHA-256 hash in final_config_v3.json.
5. Runs v3 pipeline ONCE and saves final results to long_test_results.json.
6. Strictly zero tuning after execution.
"""
from __future__ import annotations

import hashlib
import json
import os
import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "eval/ner_diagnosis")]
ART = ROOT / "eval/ner_diagnosis/artifacts"
REV = ART / "person_revision"

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

import main as api
from person_dev_experiments import read_jsonl
from person_metrics import evaluate
from test_50_long_prompts import build_50_long_prompts


def get_file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


def build_long_test_dataset(seed: int = 2026) -> list[dict]:
    # 1. Identify names used in LONG-DEV
    dev_dataset = build_50_long_prompts(seed=42)
    dev_used_names = {g["value"] for p in dev_dataset for g in p["entities"]}
    print(f"LONG-DEV used {len(dev_used_names)} distinct name values.")

    # 2. Extract pool from raw synthetic prompts
    raw_prompts = read_jsonl(ART / "synthetic_person_prompts.jsonl")
    
    unused_name_samples = []
    used_name_samples = []
    filler_sentences = []

    for p in raw_prompts:
        txt = p["text"].strip()
        gp = p.get("gold_person", [])
        if gp:
            name_val = gp[0]["value"]
            if name_val not in dev_used_names:
                unused_name_samples.append((txt, gp))
            else:
                used_name_samples.append((txt, gp))
        else:
            filler_sentences.append(txt)

    print(f"Pool for LONG-TEST: {len(unused_name_samples)} unused name samples available.")

    random.seed(seed)
    # Available pool: prefer unused, fallback to others if needed
    name_pool = list(unused_name_samples)
    random.shuffle(name_pool)

    prompts_100 = []

    for prompt_idx in range(100):
        target_len = random.randint(1000, 3500)
        num_names = random.randint(1, 3)

        # Slots: start, middle, boundary, end
        possible_slots = ["start", "middle", "boundary", "end"]
        if target_len > 2400:
            slots = random.sample(possible_slots, num_names)
        else:
            slots = random.sample(["start", "middle", "end"], num_names)

        # Sort slots by chronological order in text
        slot_order = {"start": 0, "middle": 1, "boundary": 2, "end": 3}
        slots.sort(key=lambda s: slot_order[s])

        # Pick distinct name samples from unused pool
        if len(name_pool) < num_names:
            name_pool = list(unused_name_samples) + list(used_name_samples)
            random.shuffle(name_pool)
            
        chosen_names = [name_pool.pop() for _ in range(num_names)]

        segments = []
        gold_entities = []
        current_len = 0

        for slot, (name_txt, gold_list) in zip(slots, chosen_names):
            if slot == "start":
                fill = " "
            elif slot == "middle":
                needed = int(target_len * 0.45) - current_len
                fill_parts = []
                while len(" ".join(fill_parts)) < needed:
                    fill_parts.append(random.choice(filler_sentences))
                fill = " " + " ".join(fill_parts) + " "
            elif slot == "boundary":
                needed = max(0, 2450 - current_len) if target_len > 2500 else max(0, int(target_len * 0.70) - current_len)
                fill_parts = []
                while len(" ".join(fill_parts)) < needed:
                    fill_parts.append(random.choice(filler_sentences))
                fill = " " + " ".join(fill_parts) + " "
            elif slot == "end":
                needed = max(0, int(target_len * 0.85) - current_len)
                fill_parts = []
                while len(" ".join(fill_parts)) < needed:
                    fill_parts.append(random.choice(filler_sentences))
                fill = " " + " ".join(fill_parts) + " "

            segments.append(fill)
            current_len += len(fill)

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

        remaining = target_len - current_len
        if remaining > 0:
            fill_parts = []
            while len(" ".join(fill_parts)) < remaining:
                fill_parts.append(random.choice(filler_sentences))
            tail = " " + " ".join(fill_parts)
            segments.append(tail[:remaining])

        full_text = "".join(segments)

        valid_gold = []
        for g in gold_entities:
            if full_text[g["start"] : g["end"]] == g["value"]:
                valid_gold.append(g)

        prompts_100.append({
            "id": prompt_idx,
            "target_len": target_len,
            "actual_len": len(full_text),
            "text": full_text,
            "entities": valid_gold,
        })

    return prompts_100


def main():
    print("=" * 70)
    print("BUILD & FREEZE LONG-TEST (100 PROMPTS, SEED=2026)")
    print("=" * 70)

    # 1. Build dataset
    long_test = build_long_test_dataset(seed=2026)
    total_gold = sum(len(p["entities"]) for p in long_test)
    lens = [p["actual_len"] for p in long_test]

    print(f"Built 100 prompts for LONG-TEST.")
    print(f"  Length: min={min(lens)}, max={max(lens)}, mean={sum(lens)/len(lens):.1f} chars.")
    print(f"  Total gold PERSON entities: {total_gold} (avg {total_gold/len(long_test):.2f}/prompt).")

    # 2. Save and freeze dataset file
    dataset_file = ART / "long_test_100_prompts.jsonl"
    with open(dataset_file, "w", encoding="utf-8") as f:
        for p in long_test:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")

    dataset_hash = get_file_sha256(dataset_file)
    print(f"LONG-TEST dataset saved to: {dataset_file.name} (SHA-256: {dataset_hash})")

    # 3. Compute and freeze configuration hash
    main_py_hash = get_file_sha256(ROOT / "main.py")
    seg_py_hash = get_file_sha256(ROOT / "prompt_segmentation.py")
    post_py_hash = get_file_sha256(ROOT / "person_postprocessing.py")

    config_v3 = {
        "architecture_version": "v3",
        "long_prompt_strategy": "sentence_segmentation_with_1sentence_overlap",
        "parameters": {
            "max_segment_size": api.MAX_SEGMENT_SIZE,
            "long_prompt_char_threshold": api.LONG_PROMPT_CHAR_THRESHOLD,
            "person_score_threshold": api.PERSON_SCORE_THRESHOLD,
            "person_recovery_threshold": api.PERSON_RECOVERY_THRESHOLD,
            "merge_adjacent": api.PERSON_MERGE_ADJACENT,
            "filter_lexical_mentions": api.PERSON_FILTER_LEXICAL_MENTIONS,
        },
        "file_hashes": {
            "main_py": main_py_hash,
            "prompt_segmentation_py": seg_py_hash,
            "person_postprocessing_py": post_py_hash,
        },
        "long_test_dataset": {
            "file": "long_test_100_prompts.jsonl",
            "seed": 2026,
            "num_prompts": len(long_test),
            "total_gold_entities": total_gold,
            "sha256": dataset_hash,
        }
    }

    config_path = REV / "final_config_v3.json"
    with open(config_path, "w", encoding="utf-8") as f:
        json.dump(config_v3, f, indent=2)
    print(f"Konfigurasi v3 dibekukan di: {config_path}")

    # 4. Run LONG-TEST evaluation EXACTLY ONCE
    print("\n" + "=" * 70)
    print("MENJALANKAN EVALUASI LONG-TEST SATU KALI (STRICTLY NO TUNING AFTER)")
    print("=" * 70)

    t0 = time.perf_counter()
    eval_records = []

    for i, item in enumerate(long_test):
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
        eval_records.append({
            "id": item["id"],
            "text": item["text"],
            "gold_person": item["entities"],
            "pred_all": pred_all,
            "masked_text": resp.masked_text,
        })
        if (i + 1) % 20 == 0:
            print(f"  Processed {i + 1}/100 prompts...")

    eval_duration = time.perf_counter() - t0
    metrics = evaluate(eval_records)

    pr = metrics["partial"]["recall"] * 100
    sr = metrics["strict"]["recall"] * 100
    pp = metrics["partial"]["precision"] * 100
    sp = metrics["strict"]["precision"] * 100
    pf = metrics["partial"]["f1"] * 100
    sf = metrics["strict"]["f1"] * 100
    leaked = metrics["fragment_leakage"]["leaked"]
    total_l = metrics["fragment_leakage"]["total"]

    print("\n" + "=" * 70)
    print("HASIL AKHIR LONG-TEST (100 PROMPT, 1000-3500 KARAKTER)")
    print("=" * 70)
    print(f"Durasi Evaluasi:      {eval_duration:.2f}s ({eval_duration/len(long_test)*1000:.1f} ms/prompt)")
    print(f"Partial Recall:       {pr:.2f}% (TP={metrics['partial']['tp']}, FN={metrics['partial']['fn']})")
    print(f"Strict Recall:        {sr:.2f}% (TP={metrics['strict']['tp']}, FN={metrics['strict']['fn']})")
    print(f"Partial Precision:    {pp:.2f}% (FP={metrics['partial']['fp']})")
    print(f"Strict Precision:     {sp:.2f}% (FP={metrics['strict']['fp']})")
    print(f"Partial F1:           {pf:.2f}%")
    print(f"Strict F1:            {sf:.2f}%")
    print(f"Kebocoran Fragmen:    {leaked} / {total_l} ({leaked/total_l*100:.2f}%)")
    print("=" * 70)

    # Save results artifact
    out_results = ART / "long_test_results.json"
    results_payload = {
        "dataset_hash": dataset_hash,
        "config_v3_file": str(config_path),
        "duration_seconds": eval_duration,
        "metrics": metrics,
    }
    with open(out_results, "w", encoding="utf-8") as f:
        json.dump(results_payload, f, indent=2)
    print(f"Hasil evaluasi LONG-TEST disimpan ke: {out_results}")


if __name__ == "__main__":
    main()
