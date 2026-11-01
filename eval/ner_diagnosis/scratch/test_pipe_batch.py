import os
import sys
from pathlib import Path

ROOT = Path(".").resolve()
sys.path[:0] = [str(ROOT), str(ROOT / "eval/ner_diagnosis")]

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

import main as api

pipe = api.nlp_engine.nlp["id"].get_pipe("hf_token_pipe").hf_pipeline
texts = [
    "Halo, nama saya Budi Santoso dari Jakarta.",
    "Kemarin saya bertemu Joko Widodo di Istana Negara.",
    "Apakah Siti Rahma sudah menerima email dari PT Telkom Indonesia?",
]

print("Testing pipe with list of texts...")
res = pipe(texts)
print(f"Type of res: {type(res)}, length: {len(res)}")
for idx, r in enumerate(res):
    print(f"Segment {idx}: {[(x['word'], x['entity_group'], x['score'], x['start'], x['end']) for x in r]}")
