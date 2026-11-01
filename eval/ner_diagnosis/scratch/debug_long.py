import os
from pathlib import Path
import sys
import torch

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / "eval/ner_diagnosis")]

import main as api
from person_dev_experiments import read_jsonl

pipe, _, _ = api._get_hf_pipe_components()
ART = ROOT / "eval/ner_diagnosis/artifacts"
raw_prompts = read_jsonl(ART / "synthetic_person_prompts.jsonl")

# Pick 10 distinct natural prompts that each contain a known PERSON
selected_prompts = []
for p in raw_prompts:
    gp = p.get("gold_person")
    if gp and isinstance(gp, list) and len(gp) > 0:
        entry = gp[0]
        name = entry.get("value") if isinstance(entry, dict) else str(entry)
        if isinstance(name, str) and len(name.split()) >= 2 and len(selected_prompts) < 40:
            selected_prompts.append((p["text"], name))

print(f"Selected {len(selected_prompts)} natural prompts:")
for i, (txt, person) in enumerate(selected_prompts):
    print(f"  {i}: '{person}' in prompt (len {len(txt)})")

# Combine them into one long document separated by newlines
ft = "\n\n".join(txt for txt, _ in selected_prompts)

print("Total chars in combined doc:", len(ft))

tok = pipe.tokenizer(ft, return_overflowing_tokens=True, max_length=512, stride=64, return_offsets_mapping=True)
print("Num chunks:", len(tok["input_ids"]))
for i, ids in enumerate(tok["input_ids"]):
    offs = [o for o in tok["offset_mapping"][i] if o[1] > 0]
    print(f"  Chunk {i}: tokens={len(ids)}, span=({offs[0][0]}-{offs[-1][1]})")

resp = api.sanitize_prompt(api.PromptRequest(text=ft))
print("\n--- Masking Evaluation ---")
all_passed = True
for i, (txt, person) in enumerate(selected_prompts):
    pos = ft.find(person)
    masked = person not in resp.masked_text
    print(f"  Prompt {i}: '{person}' at char {pos} -> masked: {masked}")
    if not masked:
        all_passed = False

print("\nAll persons masked?", all_passed)



