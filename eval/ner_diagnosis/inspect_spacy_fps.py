import os
import sys
import json
import tempfile
from pathlib import Path

os.environ.setdefault("TLDEXTRACT_CACHE", str(Path(tempfile.gettempdir()) / "tldextract"))
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "eval" / "ner_diagnosis"))

from common import build_analyzer
from person_metrics import evaluate

analyzer, lang = build_analyzer("xx_ent_wiki_sm")

long_test_path = ROOT / "eval" / "ner_diagnosis" / "artifacts" / "long_test_100_prompts.jsonl"
with open(long_test_path, "r", encoding="utf-8") as f:
    records = [json.loads(line) for line in f if line.strip()]

print(f"Loaded {len(records)} long prompts.")

# Inspect first 10 documents
fps = []
all_preds = []

for idx, r in enumerate(records[:10]):
    text = r["text"]
    raw = analyzer.analyze(text=text, entities=["PERSON"], language=lang, score_threshold=0.0)
    
    gold_spans = [(g["start"], g["end"], g["value"]) for g in r.get("gold_person", r.get("gold", []))]
    gold_ranges = range(0, len(text))
    
    for item in raw:
        val = text[item.start:item.end]
        is_tp = any(item.start <= g_end and item.end >= g_start for g_start, g_end, _ in gold_spans)
        if not is_tp:
            fps.append({
                "doc_id": r.get("id", idx),
                "start": item.start,
                "end": item.end,
                "value": val,
                "score": item.score,
                "context": text[max(0, item.start-25):min(len(text), item.end+25)].replace("\n", " ")
            })

print(f"Total False Positives found in first 10 docs: {len(fps)}")
print("\nFirst 20 False Positive Examples:")
for i, fp in enumerate(fps[:20], 1):
    print(f"{i:02d}. [{fp['value']}] (score: {fp['score']}, doc: {fp['doc_id']}) Context: '...{fp['context']}...'")

with open("reports/spacy_long_test_fps_20.json", "w", encoding="utf-8") as f:
    json.dump(fps[:20], f, indent=2)
