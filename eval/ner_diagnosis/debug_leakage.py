import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]
ART = ROOT / "eval/ner_diagnosis/artifacts"

import main as api
from person_dev_experiments import read_jsonl, post
from person_metrics import evaluate, _leaked
import person_postprocessing as pp
from check_p2_logic import experimental_postprocess

synth = read_jsonl(ART / "synthetic_person_predictions.jsonl")
config = dict(legacy=False, threshold=0.50, merge_adjacent=True, filter_lexical_mentions=True)

# Baseline
base_preds = post(synth, config, api)

# P2
pp.postprocess_person_results = experimental_postprocess
p2_preds = post(synth, config, api)

print("Investigating leakage differences:")
for i, (b, p) in enumerate(zip(base_preds, p2_preds)):
    text = b["text"]
    gold = b["gold_person"]
    leak_b = _leaked(text, gold, b["pred_all"])
    leak_p = _leaked(text, gold, p["pred_all"])
    if leak_b != leak_p:
        print(f"\nID {b['id']} (diff: base={leak_b}, p2={leak_p}):")
        print(f"  Text: {text}")
        print(f"  Gold: {gold}")
        print(f"  Base pred: {b['pred_all']}")
        print(f"  P2 pred:   {p['pred_all']}")
