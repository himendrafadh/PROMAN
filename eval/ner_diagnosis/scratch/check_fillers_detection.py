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

raw = read_jsonl(ART / "synthetic_person_prompts.jsonl")
fillers = [p for p in raw if not p.get("gold_person")]

detected_in_fillers = []
for idx, f in enumerate(fillers):
    resp = api.sanitize_prompt(api.PromptRequest(text=f["text"]))
    persons = [e for e in resp.extracted_entities if e.entity_type == "PERSON"]
    if persons:
        detected_in_fillers.append((idx, f["text"], [p.entity_value for p in persons]))

print(f"Total fillers tested: {len(fillers)}")
print(f"Fillers where PERSON was detected: {len(detected_in_fillers)}")
for idx, text, p_vals in detected_in_fillers:
    print(f"[{idx}] Text: {repr(text)} -> Detected PERSON: {p_vals}")
