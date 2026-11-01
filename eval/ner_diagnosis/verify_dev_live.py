"""Full verification of main.sanitize_prompt on SYNTH-DEV and IndoNLU DEV."""
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]
ART = ROOT / "eval/ner_diagnosis/artifacts"

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

import torch
torch.set_num_threads(2)

import main as api
from person_dev_experiments import read_jsonl, selected_indonlu_dev
from person_metrics import evaluate

def evaluate_set(records, name):
    output = []
    latencies = []
    for i, r in enumerate(records):
        t0 = time.perf_counter()
        resp = api.sanitize_prompt(api.PromptRequest(text=r["text"]))
        elapsed = (time.perf_counter() - t0) * 1000
        latencies.append(elapsed)
        preds = [
            dict(entity_type=e.entity_type, start=e.start, end=e.end, score=e.score, value=r["text"][e.start:e.end])
            for e in resp.extracted_entities
        ]
        output.append(dict(r, pred_all=preds, latency_ms=elapsed))
        if (i + 1) % 100 == 0:
            print(f"{name}: {i+1}/{len(records)}")
    metrics = evaluate(output)
    metrics["latency_median"] = float(torch.median(torch.tensor(latencies)).item())
    metrics["latency_p95"] = float(torch.quantile(torch.tensor(latencies), 0.95).item())
    return output, metrics

def main():
    print("Evaluating SYNTH-DEV live with main.sanitize_prompt...")
    synth_prompts = read_jsonl(ART / "synthetic_person_prompts.jsonl")
    s_out, s_metrics = evaluate_set(synth_prompts, "SYNTH-DEV")
    
    print("\nEvaluating IndoNLU DEV live with main.sanitize_prompt...")
    indo_records = selected_indonlu_dev()
    i_out, i_metrics = evaluate_set(indo_records, "IndoNLU-DEV")
    
    print("\n================== FULL DEV VERIFICATION ==================")
    print("SYNTH-DEV:")
    print(f"  Strict:   P={s_metrics['strict']['precision']:.4f}, R={s_metrics['strict']['recall']:.4f}, F1={s_metrics['strict']['f1']:.4f}")
    print(f"  Partial:  P={s_metrics['partial']['precision']:.4f}, R={s_metrics['partial']['recall']:.4f}, F1={s_metrics['partial']['f1']:.4f}")
    print(f"  Leakage:  {s_metrics['fragment_leakage']['leaked']}/{s_metrics['fragment_leakage']['total']} ({s_metrics['fragment_leakage']['rate']:.4f})")
    print(f"  K4:       {s_metrics['k4']['person']}/{s_metrics['k4']['control_total']} (total={s_metrics['k4']['total']})")
    print(f"  Latency:  median={s_metrics['latency_median']:.2f}ms, p95={s_metrics['latency_p95']:.2f}ms")
    
    print("\nIndoNLU DEV:")
    print(f"  Strict:   P={i_metrics['strict']['precision']:.4f}, R={i_metrics['strict']['recall']:.4f}, F1={i_metrics['strict']['f1']:.4f}")
    print(f"  Partial:  P={i_metrics['partial']['precision']:.4f}, R={i_metrics['partial']['recall']:.4f}, F1={i_metrics['partial']['f1']:.4f}")
    print(f"  Latency:  median={i_metrics['latency_median']:.2f}ms, p95={i_metrics['latency_p95']:.2f}ms")
    print("===========================================================")
    
    # Check unambiguous controls on SYNTH-DEV
    safe_generic_fp = sum(bool(r["pred_all"]) for r in s_out if r.get("control_subtype") == "safe_generic")
    non_person_fp = sum(bool(r["pred_all"]) for r in s_out if r.get("control_subtype") == "non_person_entity")
    common_word_fp = sum(bool(r["pred_all"]) for r in s_out if r.get("control_subtype") == "common_word")
    print(f"Controls breakdown: safe_generic={safe_generic_fp}/60, non_person_entity={non_person_fp}/20, common_word={common_word_fp}/20")
    print(f"Unambiguous controls FP (safe_generic + non_person_entity): {safe_generic_fp + non_person_fp}/80")

    # Gate verification
    gate_a_strict = i_metrics['strict']['f1'] >= 0.889908 - 0.0100000001
    gate_a_part = i_metrics['partial']['f1'] >= 0.914373 - 0.0050000001
    gate_b = (safe_generic_fp + non_person_fp) <= 2
    gate_c = s_metrics['fragment_leakage']['leaked'] <= 146
    
    print(f"\nGATES CHECK:")
    print(f"  Gate (a) IndoNLU strict drop <= 1 pp: {gate_a_strict} ({i_metrics['strict']['f1']:.4f} vs 0.8899)")
    print(f"  Gate (a) IndoNLU partial drop <= 0.5 pp: {gate_a_part} ({i_metrics['partial']['f1']:.4f} vs 0.9144)")
    print(f"  Gate (b) Unambiguous controls <= 2/80: {gate_b} ({safe_generic_fp + non_person_fp}/80)")
    print(f"  Gate (c) Leakage <= 146: {gate_c} ({s_metrics['fragment_leakage']['leaked']}/508)")
    assert gate_a_strict and gate_a_part and gate_b and gate_c, "GATE FAILURE!"
    print("\nALL GATES PASSED SUCCESSFULLY!")

if __name__ == "__main__":
    main()
