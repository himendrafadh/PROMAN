import os
import sys
from pathlib import Path

ROOT = Path(".").resolve()
sys.path[:0] = [str(ROOT), str(ROOT / "eval/ner_diagnosis")]

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

import torch
import main as api

pipe = api.nlp_engine.nlp["id"].get_pipe("hf_token_pipe").hf_pipeline
tokenizer = pipe.tokenizer
model = pipe.model
id2label = model.config.id2label

text = "Halo, nama saya Budi Santoso dari Jakarta dan bekerja di Bank Mandiri."

# Standard pipe
pipe_res = pipe(text)
print("Standard pipe:", [(r['word'], r['entity_group'], r['score'], r['start'], r['end']) for r in pipe_res])

# Direct single forward pass
inputs = tokenizer(text, return_offsets_mapping=True, return_tensors="pt")
with torch.inference_mode():
    outputs = model(input_ids=inputs["input_ids"], attention_mask=inputs["attention_mask"])

logits = outputs.logits[0]
probs = torch.softmax(logits, dim=-1)
max_probs, preds = probs.max(dim=-1)
offsets = inputs["offset_mapping"][0].tolist()

extracted = []
for i, (s, e) in enumerate(offsets):
    if s == e:
        continue
    label = id2label[preds[i].item()]
    prob = max_probs[i].item()
    if label != "O":
        extracted.append((text[s:e], label, prob, s, e))

print("Direct logits:", extracted)
