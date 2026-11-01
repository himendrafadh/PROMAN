"""Sweep recovery threshold for P3 on SYNTH-DEV and IndoNLU DEV."""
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

import main as api
from person_dev_experiments import read_jsonl, post, selected_indonlu_dev
from person_metrics import evaluate
from check_p2_logic import experimental_postprocess
from presidio_analyzer import RecognizerResult

# Ensure P2 postprocessing is used
import person_postprocessing as pp
pp.postprocess_person_results = experimental_postprocess

pipe = api.nlp_engine.nlp["id"].get_pipe("hf_token_pipe").hf_pipeline
model = pipe.model
tokenizer = pipe.tokenizer
id2label = model.config.id2label
per_indices = [idx for idx, label in id2label.items() if "PER" in label]
org_indices = [idx for idx, label in id2label.items() if "ORG" in label]
loc_indices = [idx for idx, label in id2label.items() if "LOC" in label or "GPE" in label]
org_loc_indices = set(org_indices + loc_indices)

def get_org_loc_and_per_probs(text: str):
    """Return org/loc spans detected by model with their max PER token prob."""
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
        tokens.append({
            "start": start,
            "end": end,
            "prob_per": per_probs[i],
            "is_org_loc": argmax_indices[i] in org_loc_indices,
        })
    
    # Form contiguous org_loc spans
    spans = []
    curr = []
    for t in tokens:
        if t["is_org_loc"]:
            if not curr:
                curr = [t]
            elif t["start"] <= curr[-1]["end"] + 1:
                curr.append(t)
            else:
                spans.append({
                    "start": curr[0]["start"],
                    "end": curr[-1]["end"],
                    "max_per_prob": max(x["prob_per"] for x in curr),
                    "mean_per_prob": float(np.mean([x["prob_per"] for x in curr])),
                })
                curr = [t]
        else:
            if curr:
                spans.append({
                    "start": curr[0]["start"],
                    "end": curr[-1]["end"],
                    "max_per_prob": max(x["prob_per"] for x in curr),
                    "mean_per_prob": float(np.mean([x["prob_per"] for x in curr])),
                })
                curr = []
    if curr:
        spans.append({
            "start": curr[0]["start"],
            "end": curr[-1]["end"],
            "max_per_prob": max(x["prob_per"] for x in curr),
            "mean_per_prob": float(np.mean([x["prob_per"] for x in curr])),
        })
    return spans

THRESHOLDS = [0.25, 0.22, 0.20, 0.18, 0.16, 0.15, 0.14, 0.13, 0.12]

def main():
    print("Pre-computing model outputs on SYNTH-DEV and IndoNLU DEV...")
    synth_prompts = read_jsonl(ART / "synthetic_person_prompts.jsonl")
    synth_raw_max = read_jsonl(ART / "person_revision/raw_synth_dev_max.jsonl")
    indo_raw_max = read_jsonl(ART / "person_revision/raw_indonlu_dev_max.jsonl")
    
    # Extract org/loc candidates for each synth and indonlu record
    synth_org_loc = [get_org_loc_and_per_probs(r["text"]) for r in synth_prompts]
    indo_org_loc = [get_org_loc_and_per_probs(r["text"]) for r in indo_raw_max]
    print(f"Candidates extracted: {sum(len(s) for s in synth_org_loc)} in synth, {sum(len(s) for s in indo_org_loc)} in indonlu")

    config = dict(legacy=False, threshold=0.50, merge_adjacent=True, filter_lexical_mentions=True)
    
    # Baseline with P2 only (threshold=1.0, i.e. no recovery)
    # We simulate recovery by injecting candidate spans with score=max_per_prob into raw_all before post
    sweep_results = []
    
    thresholds = THRESHOLDS
    
    # Measure baseline reference for IndoNLU and SYNTH
    base_synth_records = post(synth_raw_max, config, api)
    base_indo_records = post(indo_raw_max, config, api)
    base_sm = evaluate(base_synth_records)
    base_im = evaluate(base_indo_records)
    
    print("\n--- BASELINE (P2 only, no P3 recovery) ---")
    print(f"SYNTH: strict F1={base_sm['strict']['f1']:.4f}, partial F1={base_sm['partial']['f1']:.4f}, leaked={base_sm['fragment_leakage']['leaked']}/508 ({base_sm['fragment_leakage']['rate']:.4f}), K4={base_sm['k4']['total']}/100")
    print(f"INDONLU: strict F1={base_im['strict']['f1']:.4f}, partial F1={base_im['partial']['f1']:.4f}")
    
    for thr in thresholds:
        def inject_recovered(records, org_loc_list):
            new_records = []
            for r, cands in zip(records, org_loc_list):
                raw = list(r.get("raw_all", []))
                for c in cands:
                    if c["max_per_prob"] >= thr:
                        # Recovered as PERSON; score passes threshold
                        raw.append({
                            "entity_type": "PERSON",
                            "start": c["start"],
                            "end": c["end"],
                            "score": max(c["max_per_prob"], 0.50),
                        })
                new_records.append(dict(r, raw_all=raw))
            return new_records
            
        s_injected = inject_recovered(synth_raw_max, synth_org_loc)
        i_injected = inject_recovered(indo_raw_max, indo_org_loc)
        
        s_post = post(s_injected, config, api)
        i_post = post(i_injected, config, api)
        
        sm = evaluate(s_post)
        im = evaluate(i_post)
        
        # Check gate (a): IndoNLU strict drop <= 1 pp, partial drop <= 0.5 pp
        gate_a = (im["strict"]["f1"] >= base_im["strict"]["f1"] - 0.0100000001 and
                  im["partial"]["f1"] >= base_im["partial"]["f1"] - 0.0050000001)
                  
        # Check gate (b): safe_generic + non_person_entity max 2/80 changes
        # Let's count changes on safe_generic and non_person_entity
        unambiguous_changes = 0
        for orig, cand in zip(base_synth_records, s_post):
            if orig.get("control_subtype") in ("safe_generic", "non_person_entity"):
                has_orig = bool([p for p in orig["pred_all"] if p["entity_type"] == "PERSON"])
                has_cand = bool([p for p in cand["pred_all"] if p["entity_type"] == "PERSON"])
                if has_orig != has_cand:
                    unambiguous_changes += 1
        gate_b = unambiguous_changes <= 2
        
        # Check gate (c): leaked <= baseline leaked (146)
        gate_c = sm["fragment_leakage"]["leaked"] <= base_sm["fragment_leakage"]["leaked"]
        
        accepted = gate_a and gate_b and gate_c
        
        row = {
            "threshold": thr,
            "synth_strict_f1": sm["strict"]["f1"],
            "synth_partial_f1": sm["partial"]["f1"],
            "synth_partial_recall": sm["partial"]["recall"],
            "fragment_leaked": sm["fragment_leakage"]["leaked"],
            "fragment_rate": sm["fragment_leakage"]["rate"],
            "k4_total": sm["k4"]["total"],
            "k4_person": sm["k4"]["person"],
            "unambiguous_changes": unambiguous_changes,
            "indo_strict_f1": im["strict"]["f1"],
            "indo_partial_f1": im["partial"]["f1"],
            "gate_a": gate_a,
            "gate_b": gate_b,
            "gate_c": gate_c,
            "accepted": accepted,
        }
        sweep_results.append(row)
        print(f"thr={thr:.2f} | Leaked: {row['fragment_leaked']}/508 | Strict: {row['synth_strict_f1']:.4f} | PartR: {row['synth_partial_recall']:.4f} | K4: {row['k4_total']} | UnambigChg: {unambiguous_changes}/80 | IndoStrict: {row['indo_strict_f1']:.4f} | IndoPart: {row['indo_partial_f1']:.4f} | Acc: {accepted}")

    out_file = ART / "p3_threshold_sweep.json"
    out_file.write_text(json.dumps(sweep_results, indent=2), encoding="utf-8")
    print(f"\nSweep results written to {out_file}")

if __name__ == "__main__":
    main()
