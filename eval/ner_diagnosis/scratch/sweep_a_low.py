import json
from pathlib import Path
import sys

SCRATCH = Path(__file__).resolve().parent
NER_DIR = SCRATCH.parent
ROOT = NER_DIR.parent.parent
sys.path[:0] = [str(ROOT), str(NER_DIR)]
ART = NER_DIR / "artifacts"

from tune_expansion_fast import extract_prompt_features, evaluate_simulation
from person_dev_experiments import read_jsonl, selected_indonlu_dev

synth_prompts = read_jsonl(ART / "synthetic_person_prompts.jsonl")
indo_prompts = selected_indonlu_dev()

synth_features = extract_prompt_features(synth_prompts, "SYNTH-DEV")
indo_features = extract_prompt_features(indo_prompts, "IndoNLU DEV")

print("\nSweeping tau_expand for Rule A alone:")
for tau in [0.10, 0.08, 0.05, 0.03, 0.02, 0.01, 0.005]:
    res = evaluate_simulation(synth_features, indo_features, apply_a=True, apply_b=False, tau_expand=tau, tau_ctx=1.0)
    s = res["synth_dev"]
    i = res["indo_dev"]
    k1_drop = 25.3937 - s["k1_leak_rate"]
    mark = "PASS" if k1_drop >= 8.0 and s["unambig_controls_fp"] <= 2 and i["strict_f1"] >= 86.18 else "FAIL"
    print(f"tau={tau:<5}: K1={s['k1_leak_rate']:.2f}% ({s['k1_leaked_count']}/508) [Drop {k1_drop:+.2f} pp], Rec={s['partial_recall']:.2f}%, Prec={s['partial_precision']:.2f}%, IndoStrict={i['strict_f1']:.2f}%, Ctrl={s['unambig_controls_fp']}/80 [{mark}]")

print("\nSweeping combinations of (tau_expand, tau_ctx):")
for tau_exp in [0.10, 0.05, 0.02]:
    for tau_c in [0.20, 0.15, 0.10, 0.08, 0.05, 0.03]:
        res = evaluate_simulation(synth_features, indo_features, apply_a=True, apply_b=True, tau_expand=tau_exp, tau_ctx=tau_c)
        s = res["synth_dev"]
        i = res["indo_dev"]
        k1_drop = 25.3937 - s["k1_leak_rate"]
        rec_pass = s["partial_recall"] >= 87.40
        prec_pass = (93.8689 - s["partial_precision"]) <= 1.5
        ctrl_pass = s["unambig_controls_fp"] <= 2
        indo_pass = i["strict_f1"] >= 86.18
        k1_pass = k1_drop >= 8.0
        all_pass = k1_pass and rec_pass and prec_pass and ctrl_pass and indo_pass
        mark = "PASS" if all_pass else "FAIL"
        print(f"tau_exp={tau_exp:<4}, tau_ctx={tau_c:<4}: K1={s['k1_leak_rate']:.2f}% ({s['k1_leaked_count']}/508) [Drop {k1_drop:+.2f} pp], Rec={s['partial_recall']:.2f}%, Prec={s['partial_precision']:.2f}%, IndoStrict={i['strict_f1']:.2f}%, Ctrl={s['unambig_controls_fp']}/80 [{mark}]")
