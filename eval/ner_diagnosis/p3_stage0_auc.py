"""Stage 0: Measure AUC of token PER probability for gold names labeled ORG/LOC
vs true ORG/LOC spans (non_person_entity in SYNTH-DEV and IndoNLU DEV ORG/PLC).
"""
from __future__ import annotations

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
from person_dev_experiments import selected_indonlu_dev

pipe = api.nlp_engine.nlp["id"].get_pipe("hf_token_pipe").hf_pipeline
model = pipe.model
tokenizer = pipe.tokenizer
id2label = model.config.id2label
per_indices = [idx for idx, label in id2label.items() if "PER" in label]
org_indices = [idx for idx, label in id2label.items() if "ORG" in label]
loc_indices = [idx for idx, label in id2label.items() if "LOC" in label or "GPE" in label]
org_loc_indices = set(org_indices + loc_indices)

def get_token_annotations(text: str):
    """Run model, return token-level details including offsets, prob_per, and argmax label."""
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
        lbl = id2label[argmax_indices[i]]
        tokens.append({
            "start": start,
            "end": end,
            "text": text[start:end],
            "prob_per": per_probs[i],
            "argmax_idx": argmax_indices[i],
            "argmax_label": lbl,
            "is_org_loc": argmax_indices[i] in org_loc_indices,
        })
    return tokens

def overlaps(span, token):
    return max(span["start"], token["start"]) < min(span["end"], token["end"])

def main():
    print("--- Running Stage 0 Evaluation for P3 ---")
    
    # 1. SYNTH-DEV
    synth_path = ART / "synthetic_person_prompts.jsonl"
    synth_prompts = [json.loads(x) for x in synth_path.read_text(encoding="utf-8").splitlines() if x.strip()]
    
    synth_pos_tokens = [] # Gold person tokens labeled ORG/LOC
    synth_pos_spans_max = []
    synth_pos_spans_mean = []
    
    synth_neg_tokens = [] # Control non_person_entity tokens labeled ORG/LOC
    synth_neg_spans_max = []
    synth_neg_spans_mean = []
    
    for i, r in enumerate(synth_prompts):
        text = r["text"]
        toks = get_token_annotations(text)
        
        if not r.get("control", False):
            # Non-control: contains gold_person
            for g in r["gold_person"]:
                g_toks = [t for t in toks if overlaps(g, t)]
                # Check if any token in gold was labeled ORG or LOC
                org_loc_toks = [t for t in g_toks if t["is_org_loc"]]
                if org_loc_toks:
                    for t in org_loc_toks:
                        synth_pos_tokens.append(t["prob_per"])
                    synth_pos_spans_max.append(max(t["prob_per"] for t in org_loc_toks))
                    synth_pos_spans_mean.append(float(np.mean([t["prob_per"] for t in org_loc_toks])))
        else:
            # Control prompt: if subtype is non_person_entity
            if r.get("control_subtype") == "non_person_entity" or r.get("subtype") == "non_person_entity":
                # Find spans labeled ORG/LOC by the model
                org_loc_toks = [t for t in toks if t["is_org_loc"]]
                if org_loc_toks:
                    for t in org_loc_toks:
                        synth_neg_tokens.append(t["prob_per"])
                    # Group contiguous org/loc tokens into spans
                    groups = []
                    curr = [org_loc_toks[0]]
                    for t in org_loc_toks[1:]:
                        if t["start"] <= curr[-1]["end"] + 1:
                            curr.append(t)
                        else:
                            groups.append(curr)
                            curr = [t]
                    if curr:
                        groups.append(curr)
                    for grp in groups:
                        synth_neg_spans_max.append(max(t["prob_per"] for t in grp))
                        synth_neg_spans_mean.append(float(np.mean([t["prob_per"] for t in grp])))
        
        if (i + 1) % 100 == 0:
            print(f"SYNTH-DEV processed: {i+1}/500")

    print(f"SYNTH-DEV: pos tokens = {len(synth_pos_tokens)}, neg tokens = {len(synth_neg_tokens)}")
    print(f"SYNTH-DEV: pos spans = {len(synth_pos_spans_max)}, neg spans = {len(synth_neg_spans_max)}")
    
    # 2. IndoNLU DEV
    # Parse full IndoNLU annotations for dev_ids to get gold IND and PLC
    dev_ids = set(json.loads((ART / "split_dev_test.json").read_text())["dev_ids"])
    indo_records = []
    block = []
    source_id = 0
    with (ROOT / "eval/ner_diagnosis/data/nerp_test_preprocess.txt").open(encoding="utf-8") as f:
        for line in f:
            if line.strip():
                block.append(line.rstrip("\n"))
            elif block:
                if source_id in dev_ids:
                    tokens = [l.split("\t")[0] for l in block]
                    tags = [l.split("\t")[1] for l in block]
                    text = " ".join(tokens)
                    offsets = []
                    cursor = 0
                    for t in tokens:
                        offsets.append((cursor, cursor + len(t)))
                        cursor += len(t) + 1
                    # Extract gold entities
                    gold_ppl, gold_ind, gold_plc = [], [], []
                    curr_ent = None
                    for t, tag, (s, e) in zip(tokens, tags, offsets):
                        if tag.startswith("B-"):
                            if curr_ent:
                                if curr_ent["type"] == "PPL": gold_ppl.append(curr_ent)
                                elif curr_ent["type"] == "IND": gold_ind.append(curr_ent)
                                elif curr_ent["type"] == "PLC": gold_plc.append(curr_ent)
                            curr_ent = {"type": tag[2:], "start": s, "end": e, "value": text[s:e]}
                        elif tag.startswith("I-") and curr_ent and tag[2:] == curr_ent["type"]:
                            curr_ent["end"] = e
                            curr_ent["value"] = text[curr_ent["start"]:e]
                        else:
                            if curr_ent:
                                if curr_ent["type"] == "PPL": gold_ppl.append(curr_ent)
                                elif curr_ent["type"] == "IND": gold_ind.append(curr_ent)
                                elif curr_ent["type"] == "PLC": gold_plc.append(curr_ent)
                                curr_ent = None
                    if curr_ent:
                        if curr_ent["type"] == "PPL": gold_ppl.append(curr_ent)
                        elif curr_ent["type"] == "IND": gold_ind.append(curr_ent)
                        elif curr_ent["type"] == "PLC": gold_plc.append(curr_ent)
                    indo_records.append({
                        "id": source_id,
                        "text": text,
                        "gold_ppl": gold_ppl,
                        "gold_ind": gold_ind,
                        "gold_plc": gold_plc,
                    })
                source_id += 1
                block = []
    
    print(f"IndoNLU DEV: {len(indo_records)} sentences loaded.")
    
    indo_pos_tokens = []
    indo_pos_spans_max = []
    indo_pos_spans_mean = []
    
    indo_neg_tokens = []
    indo_neg_spans_max = []
    indo_neg_spans_mean = []
    
    for i, r in enumerate(indo_records):
        text = r["text"]
        toks = get_token_annotations(text)
        
        # Gold person (PPL) misclassified as ORG/LOC
        for g in r["gold_ppl"]:
            g_toks = [t for t in toks if overlaps(g, t)]
            org_loc_toks = [t for t in g_toks if t["is_org_loc"]]
            if org_loc_toks:
                for t in org_loc_toks:
                    indo_pos_tokens.append(t["prob_per"])
                indo_pos_spans_max.append(max(t["prob_per"] for t in org_loc_toks))
                indo_pos_spans_mean.append(float(np.mean([t["prob_per"] for t in org_loc_toks])))
                
        # Gold IND / PLC (true organizations and locations)
        for g in r["gold_ind"] + r["gold_plc"]:
            g_toks = [t for t in toks if overlaps(g, t)]
            # We look at tokens of true ORG/LOC that model labeled ORG/LOC (or all true ORG/LOC tokens)
            org_loc_toks = [t for t in g_toks if t["is_org_loc"]]
            if org_loc_toks:
                for t in org_loc_toks:
                    indo_neg_tokens.append(t["prob_per"])
                indo_neg_spans_max.append(max(t["prob_per"] for t in org_loc_toks))
                indo_neg_spans_mean.append(float(np.mean([t["prob_per"] for t in org_loc_toks])))
                
        if (i + 1) % 100 == 0:
            print(f"IndoNLU DEV processed: {i+1}/{len(indo_records)}")

    print(f"IndoNLU DEV: pos tokens = {len(indo_pos_tokens)}, neg tokens = {len(indo_neg_tokens)}")
    print(f"IndoNLU DEV: pos spans = {len(indo_pos_spans_max)}, neg spans = {len(indo_neg_spans_max)}")

    # Calculate AUCs
    # Token-level
    all_pos_tokens = synth_pos_tokens + indo_pos_tokens
    all_neg_tokens = synth_neg_tokens + indo_neg_tokens
    y_true_tok = [1] * len(all_pos_tokens) + [0] * len(all_neg_tokens)
    y_score_tok = all_pos_tokens + all_neg_tokens
    auc_token = roc_auc_score(y_true_tok, y_score_tok)
    
    # Span-level (max)
    all_pos_spans_max = synth_pos_spans_max + indo_pos_spans_max
    all_neg_spans_max = synth_neg_spans_max + indo_neg_spans_max
    y_true_span_max = [1] * len(all_pos_spans_max) + [0] * len(all_neg_spans_max)
    y_score_span_max = all_pos_spans_max + all_neg_spans_max
    auc_span_max = roc_auc_score(y_true_span_max, y_score_span_max)

    # Span-level (mean)
    all_pos_spans_mean = synth_pos_spans_mean + indo_pos_spans_mean
    all_neg_spans_mean = synth_neg_spans_mean + indo_neg_spans_mean
    y_true_span_mean = [1] * len(all_pos_spans_mean) + [0] * len(all_neg_spans_mean)
    y_score_span_mean = all_pos_spans_mean + all_neg_spans_mean
    auc_span_mean = roc_auc_score(y_true_span_mean, y_score_span_mean)
    
    # Also separate SYNTH-DEV AUC
    if synth_pos_tokens and synth_neg_tokens:
        auc_synth_tok = roc_auc_score([1]*len(synth_pos_tokens) + [0]*len(synth_neg_tokens),
                                      synth_pos_tokens + synth_neg_tokens)
        auc_synth_span = roc_auc_score([1]*len(synth_pos_spans_max) + [0]*len(synth_neg_spans_max),
                                       synth_pos_spans_max + synth_neg_spans_max)
    else:
        auc_synth_tok, auc_synth_span = 0.0, 0.0

    # Also separate IndoNLU AUC
    if indo_pos_tokens and indo_neg_tokens:
        auc_indo_tok = roc_auc_score([1]*len(indo_pos_tokens) + [0]*len(indo_neg_tokens),
                                     indo_pos_tokens + indo_neg_tokens)
        auc_indo_span = roc_auc_score([1]*len(indo_pos_spans_max) + [0]*len(indo_neg_spans_max),
                                      indo_pos_spans_max + indo_neg_spans_max)
    else:
        auc_indo_tok, auc_indo_span = 0.0, 0.0

    print("\n================== STAGE 0 AUC RESULTS ==================")
    print(f"Token-level combined AUC:    {auc_token:.4f}")
    print(f"Span-level max combined AUC: {auc_span_max:.4f}")
    print(f"Span-level mean combined AUC:{auc_span_mean:.4f}")
    print(f"SYNTH-DEV only token AUC:    {auc_synth_tok:.4f}")
    print(f"SYNTH-DEV only span AUC:     {auc_synth_span:.4f}")
    print(f"IndoNLU DEV only token AUC:  {auc_indo_tok:.4f}")
    print(f"IndoNLU DEV only span AUC:   {auc_indo_span:.4f}")
    print("=========================================================")

    # Summary statistics
    print("\nScore distributions:")
    print(f"Pos tokens (gold name as ORG/LOC): n={len(all_pos_tokens)}, median={np.median(all_pos_tokens):.4f}, mean={np.mean(all_pos_tokens):.4f}, min={np.min(all_pos_tokens):.4f}, max={np.max(all_pos_tokens):.4f}")
    print(f"Neg tokens (true ORG/LOC):          n={len(all_neg_tokens)}, median={np.median(all_neg_tokens):.4f}, mean={np.mean(all_neg_tokens):.4f}, min={np.min(all_neg_tokens):.4f}, max={np.max(all_neg_tokens):.4f}")
    print(f"Pos spans (max):                   n={len(all_pos_spans_max)}, median={np.median(all_pos_spans_max):.4f}, mean={np.mean(all_pos_spans_max):.4f}")
    print(f"Neg spans (max):                   n={len(all_neg_spans_max)}, median={np.median(all_neg_spans_max):.4f}, mean={np.mean(all_neg_spans_max):.4f}")

    results = {
        "auc_token_combined": float(auc_token),
        "auc_span_max_combined": float(auc_span_max),
        "auc_span_mean_combined": float(auc_span_mean),
        "auc_synth_token": float(auc_synth_tok),
        "auc_synth_span_max": float(auc_synth_span),
        "auc_indo_token": float(auc_indo_tok),
        "auc_indo_span_max": float(auc_indo_span),
        "n_pos_tokens": len(all_pos_tokens),
        "n_neg_tokens": len(all_neg_tokens),
        "n_pos_spans": len(all_pos_spans_max),
        "n_neg_spans": len(all_neg_spans_max),
        "pass_gate_0_85": bool(auc_token >= 0.85 or auc_span_max >= 0.85),
    }
    
    out_file = ART / "p3_stage0_auc.json"
    out_file.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"Results saved to {out_file}")

if __name__ == "__main__":
    main()
