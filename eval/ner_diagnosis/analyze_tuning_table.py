"""Detailed inspection of Rule A and Rule B effects on SYNTH-DEV and IndoNLU DEV."""
import json
from pathlib import Path

ART = Path("eval/ner_diagnosis/artifacts")
with open(ART / "dev_tuning_grid_results.json", encoding="utf-8") as f:
    data = json.load(f)

base = data["baseline"]
print("=" * 80)
print(f"{'Configuration':<22} | {'K1 Rate':<8} | {'K1 Count':<8} | {'K1 Drop':<8} | {'Rec P':<7} | {'Prec P':<7} | {'Indo Strict':<11} | {'Ctrl FP'}")
print("=" * 80)
print(f"{'Baseline (v6)':<22} | {base['synth_dev']['k1_leak_rate']:<6.2f}% | {base['synth_dev']['k1_leaked_count']:>3}/508  | {'-':<8} | {base['synth_dev']['partial_recall']:<5.2f}% | {base['synth_dev']['partial_precision']:<5.2f}% | {base['indo_dev']['strict_f1']:<6.2f}%     | {base['synth_dev']['unambig_controls_fp']}/80")
print("-" * 80)

for name, res in data["grid"].items():
    s = res["synth_dev"]
    i = res["indo_dev"]
    k1_drop = base["synth_dev"]["k1_leak_rate"] - s["k1_leak_rate"]
    k1_str = f"{k1_drop:+.2f} pp"
    rec_str = f"{s['partial_recall']:.2f}%"
    prec_str = f"{s['partial_precision']:.2f}%"
    indo_str = f"{i['strict_f1']:.2f}%"
    ctrl_str = f"{s['unambig_controls_fp']}/80"
    k1_pass = k1_drop >= 8.0
    rec_pass = s["partial_recall"] >= base["synth_dev"]["partial_recall"]
    prec_pass = (base["synth_dev"]["partial_precision"] - s["partial_precision"]) <= 1.5
    indo_pass = i["strict_f1"] >= (87.18 - 1.0)
    ctrl_pass = s["unambig_controls_fp"] <= 2
    all_pass = k1_pass and rec_pass and prec_pass and indo_pass and ctrl_pass
    mark = "PASS" if all_pass else "FAIL"
    print(f"{name:<22} | {s['k1_leak_rate']:<6.2f}% | {s['k1_leaked_count']:>3}/508  | {k1_str:<8} | {rec_str:<7} | {prec_str:<7} | {indo_str:<11} | {ctrl_str} [{mark}]")

