import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import main as api
import torch

pipe, per_indices, org_loc_indices = api._get_hf_pipe_components()
calls = []
orig = pipe._forward

def debug_forward(inputs):
    calls.append({
        "sentence": inputs.get("sentence"),
        "shape": inputs["input_ids"].shape if "input_ids" in inputs else None,
        "is_tensor": isinstance(inputs, dict)
    })
    return orig(inputs)

pipe._forward = debug_forward

# Create a text with > 512 tokens (~4380 chars, ~780 tokens)
text = ("Budi Santoso pergi ke Jakarta dan bertemu Joko Widodo di Istana Merdeka. " * 60)
print(f"Text character length: {len(text)}")
tokens = pipe.tokenizer(text)
print(f"Number of tokens without truncation: {len(tokens['input_ids'])}")

doc = api.nlp_engine.nlp["id"](text)
print(f"Total _forward calls: {len(calls)}")
for i, c in enumerate(calls):
    print(f"Call {i}: shape={c['shape']}, sentence_len={len(c['sentence']) if c['sentence'] else None}")
