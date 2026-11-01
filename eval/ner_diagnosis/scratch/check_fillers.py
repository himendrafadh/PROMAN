import json
import os
import sys
from pathlib import Path

ROOT = Path(".").resolve()
sys.path[:0] = [str(ROOT), str(ROOT / "eval/ner_diagnosis")]
ART = ROOT / "eval/ner_diagnosis/artifacts"

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

import main as api
from person_dev_experiments import read_jsonl
from test_50_long_prompts import build_50_long_prompts
from person_metrics import match_entities, _WORD_PUNCT

# Inspect filler sentences from synthetic_person_prompts.jsonl
raw = read_jsonl(ART / "synthetic_person_prompts.jsonl")
fillers = [p for p in raw if not p.get("gold_person")]
print(f"Total filler prompts without gold_person: {len(fillers)}")

# Let's inspect what's inside fillers
for idx, f in enumerate(fillers[:10]):
    print(f"Filler {idx}: {f['text']}")
