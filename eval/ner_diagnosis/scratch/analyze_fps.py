import json
import os
import sys
from pathlib import Path
from collections import Counter

ROOT = Path(".").resolve()
sys.path[:0] = [str(ROOT), str(ROOT / "eval/ner_diagnosis")]
ART = ROOT / "eval/ner_diagnosis/artifacts"

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

import main as api
from test_50_long_prompts import build_50_long_prompts
from person_metrics import match_entities

print("=" * 70)
print("ANALISIS KELENGKAPAN GOLD & IDENTIFIKASI NAMA TAK BERLABEL PADA FP")
print("=" * 70)

# 1. Analyze LONG-DEV
dataset_dev = build_50_long_prompts(seed=42)
records_dev = []
for item in dataset_dev:
    resp = api.sanitize_prompt(api.PromptRequest(text=item["text"]))
    preds = [
        {"entity_type": e.entity_type, "start": e.start, "end": e.end, "value": item["text"][e.start:e.end]}
        for e in resp.extracted_entities if e.entity_type == "PERSON"
    ]
    records_dev.append({"id": item["id"], "text": item["text"], "gold": item["entities"], "preds": preds})

fp_list_dev = []
for r in records_dev:
    text = r["text"]
    matched, missed, extra = match_entities(r["gold"], r["preds"], mode="partial")
    for p in extra:
        val = text[p["start"]:p["end"]]
        ctx = text[max(0, p["start"]-25):min(len(text), p["end"]+25)]
        fp_list_dev.append({"id": r["id"], "value": val, "context": ctx})

print(f"\nTotal FP pada LONG-DEV (partial match): {len(fp_list_dev)}")
dev_fp_counts = Counter(f["value"].lower() for f in fp_list_dev)
print("Top 15 nilai FP paling sering pada LONG-DEV:")
for val, count in dev_fp_counts.most_common(15):
    print(f"  {repr(val):<20}: {count} kali")

# 2. Analyze LONG-TEST
test_file = ART / "long_test_100_prompts.jsonl"
dataset_test = [json.loads(line) for line in test_file.read_text(encoding="utf-8").splitlines() if line]
records_test = []
for item in dataset_test:
    resp = api.sanitize_prompt(api.PromptRequest(text=item["text"]))
    preds = [
        {"entity_type": e.entity_type, "start": e.start, "end": e.end, "value": item["text"][e.start:e.end]}
        for e in resp.extracted_entities if e.entity_type == "PERSON"
    ]
    records_test.append({"id": item["id"], "text": item["text"], "gold": item["entities"], "preds": preds})

fp_list_test = []
for r in records_test:
    text = r["text"]
    matched, missed, extra = match_entities(r["gold"], r["preds"], mode="partial")
    for p in extra:
        val = text[p["start"]:p["end"]]
        ctx = text[max(0, p["start"]-25):min(len(text), p["end"]+25)]
        fp_list_test.append({"id": r["id"], "value": val, "context": ctx})

print(f"\nTotal FP pada LONG-TEST (partial match): {len(fp_list_test)}")
test_fp_counts = Counter(f["value"].lower() for f in fp_list_test)
print("Top 20 nilai FP paling sering pada LONG-TEST:")
for val, count in test_fp_counts.most_common(20):
    print(f"  {repr(val):<20}: {count} kali")

# Save detailed analysis
out_path = ART / "long_prompt_fp_gold_analysis.json"
payload = {
    "long_dev": {
        "total_fps": len(fp_list_dev),
        "fp_counts": dev_fp_counts.most_common(),
        "fp_samples": fp_list_dev[:30],
    },
    "long_test": {
        "total_fps": len(fp_list_test),
        "fp_counts": test_fp_counts.most_common(),
        "fp_samples": fp_list_test[:30],
    }
}
with open(out_path, "w", encoding="utf-8") as f:
    json.dump(payload, f, indent=2)
print(f"\nHasil analisis FP disimpan ke: {out_path}")
