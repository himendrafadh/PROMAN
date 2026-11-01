"""Stage 0 AUC calculation for P3: token PER probability on DEV.
No backend changes. Only measures separation between gold names labeled ORG/LOC
vs true ORG/LOC spans (non_person_entity in SYNTH-DEV and IndoNLU DEV ORG/PLC).
"""
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]
ART = ROOT / "eval/ner_diagnosis/artifacts"

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

import torch
torch.set_num_threads(2)
import numpy as np
from sklearn.metrics import roc_auc_score

import main as api

pipe = api.nlp_engine.nlp["id"].get_pipe("hf_token_pipe").hf_pipeline
model = pipe.model
tokenizer = pipe.tokenizer
id2label = model.config.id2label

# Identify PER label indices
per_indices = [idx for idx, label in id2label.items() if "PER" in label]
print(f"PER label indices: {per_indices} -> {[id2label[i] for i in per_indices]}")

def get_token_probs(text: str):
    """Return list of dict(start, end, text, prob_per, argmax_label, max_score) for each non-special token."""
    inputs = tokenizer(text, return_offsets_mapping=True, return_tensors="pt")
    offsets = inputs["offset_mapping"][0].tolist()
    with torch.no_grad():
        outputs = model(input_ids=inputs["input_ids"], attention_mask=inputs["attention_mask"])
        logits = outputs.logits[0]
        probs = torch.softmax(logits, dim=-1)
    
    per_probs = probs[:, per_indices].sum(dim=-1).tolist()
    argmax_indices = logits.argmax(dim=-1).tolist()
    
    tokens = []
    for i, (start, end) in enumerate(offsets):
        if start == end:
            continue
        tok_str = text[start:end]
        lbl = id2label[argmax_indices[i]]
        tokens.append({
            "start": start,
            "end": end,
            "text": tok_str,
            "prob_per": per_probs[i],
            "argmax_label": lbl,
            "score": probs[i, argmax_indices[i]].item()
        })
    return tokens

# Test on a simple sentence
test_toks = get_token_probs("Budi bekerja di Google Jakarta.")
print("Sample tokens:")
for t in test_toks:
    print(f"  [{t['start']}:{t['end']}] {t['text']} -> argmax={t['argmax_label']}, prob_per={t['prob_per']:.4f}")
