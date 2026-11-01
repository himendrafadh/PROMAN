import os
import sys
from pathlib import Path

ROOT = Path(".").resolve()
sys.path[:0] = [str(ROOT), str(ROOT / "eval/ner_diagnosis")]

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

import main as api

pipe = api.nlp_engine.nlp["id"].get_pipe("hf_token_pipe").hf_pipeline
calls = []
orig_forward = pipe._forward

def tracking_forward(model_inputs):
    calls.append({
        "input_ids_shape": model_inputs.get("input_ids").shape if "input_ids" in model_inputs else None,
    })
    return orig_forward(model_inputs)

pipe._forward = tracking_forward

texts = [
    "Halo, nama saya Budi Santoso dari Jakarta.",
    "Kemarin saya bertemu Joko Widodo di Istana Negara.",
]
res = pipe(texts, batch_size=2)
print(f"Number of _forward calls with batch_size=2: {len(calls)}")
for i, c in enumerate(calls):
    print(f"  Call {i}: shape = {c['input_ids_shape']}")
