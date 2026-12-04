"""Evaluation of spaCy xx_ent_wiki_sm with the exact same rule layer and dictionary filters
used by the IndoBERT pipeline.

Evaluates raw vs rule-filtered spaCy across 5 datasets:
1. DEV (eval/ner_diagnosis/artifacts/synthetic_person_prompts.jsonl)
2. TEST-2 (eval/ner_diagnosis/artifacts/synth_test2_frozen.jsonl)
3. TEST-3 (eval/ner_diagnosis/artifacts/synth_test3_500_prompts.jsonl)
4. LONG-TEST (eval/ner_diagnosis/artifacts/long_test_100_prompts.jsonl)
5. LONG-TEST-2 (eval/ner_diagnosis/artifacts/long_test2_100_prompts.jsonl)

Generates final comparative table:
- spaCy mentah
- spaCy + aturan
- IndoBERT + aturan
Outputs reports/spacy_rule_filtered_comparison.json.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "eval/ner_diagnosis")]

os.environ.setdefault("TLDEXTRACT_CACHE", str(Path(tempfile.gettempdir()) / "tldextract"))
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

from presidio_analyzer import AnalyzerEngine, RecognizerResult
from presidio_analyzer.nlp_engine import NlpEngineProvider
from person_postprocessing import postprocess_person_results
from person_metrics import evaluate
import main as api_indobert

# Build spaCy-only Presidio Analyzer
nlp_config = {
    "nlp_engine_name": "spacy",
    "models": [{"lang_code": "id", "model_name": "xx_ent_wiki_sm"}],
}
spacy_nlp_engine = NlpEngineProvider(nlp_configuration=nlp_config).create_engine()
spacy_analyzer = AnalyzerEngine(nlp_engine=spacy_nlp_engine, supported_languages=["id"], default_score_threshold=0.0)

ART = ROOT / "eval/ner_diagnosis/artifacts"

DATASETS = [
    ("DEV", ART / "synthetic_person_prompts.jsonl"),
    ("TEST-2", ART / "synth_test2_frozen.jsonl"),
    ("TEST-3", ART / "synth_test3_500_prompts.jsonl"),
    ("LONG-TEST", ART / "long_test_100_prompts.jsonl"),
    ("LONG-TEST-2", ART / "long_test2_100_prompts.jsonl"),
]


def load_dataset(path: Path) -> list[dict]:
    records = []
    with open(path, "r", encoding="utf-8") as f:
        for idx, line in enumerate(f):
            if not line.strip():
                continue
            item = json.loads(line)
            raw_gold = item.get("gold", item.get("gold_person", item.get("entities", [])))
            clean_gold = []
            for g in raw_gold:
                if isinstance(g, dict):
                    etype = g.get("type", g.get("entity_type", "PERSON"))
                    clean_gold.append({
                        "entity_type": etype,
                        "start": g["start"],
                        "end": g["end"],
                        "value": g.get("value", item["text"][g["start"]:g["end"]]),
                    })
                elif isinstance(g, (list, tuple)) and len(g) >= 4:
                    clean_gold.append({
                        "entity_type": g[2],
                        "start": g[0],
                        "end": g[1],
                        "value": g[3],
                    })
            records.append({
                "id": item.get("id", idx),
                "text": item["text"],
                "gold_person": clean_gold,
                "control": item.get("control", False),
            })
    return records


def run_evaluation():
    print("=" * 80)
    print("A6 EXPERIMENT: SPACY MENTAH VS SPACY+ATURAN VS INDOBERT+ATURAN")
    print("=" * 80)

    # Load raw spaCy results
    with open(ROOT / "reports/spacy_baseline_results.json", "r", encoding="utf-8") as f:
        spacy_raw_data = json.load(f)

    results = {}

    for name, path in DATASETS:
        print(f"\nEvaluating dataset {name} ({path.name})...")
        dataset = load_dataset(path)

        # 1. Evaluate spaCy + aturan
        spacy_rule_eval_records = []
        indobert_eval_records = []

        for row in dataset:
            text = row["text"]

            # spaCy analysis
            raw_spacy = spacy_analyzer.analyze(
                text=text,
                language="id",
                score_threshold=0.0,
            )

            # Apply same postprocessing rules and dictionary filters as IndoBERT
            filtered_spacy = postprocess_person_results(
                raw_spacy,
                text,
                api_indobert.PERSON_SCORE_THRESHOLD,
                merge_adjacent=api_indobert.PERSON_MERGE_ADJACENT,
                filter_lexical_mentions=api_indobert.PERSON_FILTER_LEXICAL_MENTIONS,
                expand_word_boundary=api_indobert.PERSON_EXPAND_WORD_BOUNDARY,
                expand_adjacent=api_indobert.PERSON_EXPAND_ADJACENT,
                tau_expand=api_indobert.PERSON_TAU_EXPAND,
                context_trigger=api_indobert.PERSON_CONTEXT_TRIGGER,
                tau_ctx=api_indobert.PERSON_TAU_CTX,
            )
            # Apply false positive word filter
            final_spacy_preds = []
            for r in filtered_spacy:
                val = text[r.start : r.end]
                if not api_indobert._is_false_positive_person(r.entity_type, val):
                    final_spacy_preds.append({
                        "entity_type": r.entity_type,
                        "start": r.start,
                        "end": r.end,
                        "score": float(r.score),
                        "value": val,
                    })

            spacy_rule_eval_records.append({
                "text": text,
                "gold_person": row["gold_person"],
                "pred_all": final_spacy_preds,
                "control": row["control"],
            })

            # IndoBERT analysis
            resp_bert = api_indobert.sanitize_prompt(api_indobert.PromptRequest(text=text))
            bert_preds = [
                {
                    "entity_type": e.entity_type,
                    "start": e.start,
                    "end": e.end,
                    "score": 1.0,
                    "value": text[e.start : e.end],
                }
                for e in resp_bert.extracted_entities
                if e.entity_type == "PERSON"
            ]
            indobert_eval_records.append({
                "text": text,
                "gold_person": row["gold_person"],
                "pred_all": bert_preds,
                "control": row["control"],
            })

        m_spacy_rule = evaluate(spacy_rule_eval_records)
        m_indobert = evaluate(indobert_eval_records)

        # Get raw spacy baseline numbers
        raw_key = name if name in spacy_raw_data else f"SYNTH-{name}"
        raw_sp = spacy_raw_data.get(raw_key, {})

        results[name] = {
            "spacy_raw": {
                "partial_recall": raw_sp.get("k2_recall", {}).get("partial_pct", 0.0),
                "partial_precision": raw_sp.get("k3_precision", {}).get("partial_pct", 0.0),
                "strict_recall": raw_sp.get("k2_recall", {}).get("strict_pct", 0.0),
                "strict_precision": raw_sp.get("k3_precision", {}).get("strict_pct", 0.0),
            },
            "spacy_rules": {
                "partial_recall": round(m_spacy_rule["partial"]["recall"] * 100.0, 2),
                "partial_precision": round(m_spacy_rule["partial"]["precision"] * 100.0, 2),
                "strict_recall": round(m_spacy_rule["strict"]["recall"] * 100.0, 2),
                "strict_precision": round(m_spacy_rule["strict"]["precision"] * 100.0, 2),
            },
            "indobert_rules": {
                "partial_recall": round(m_indobert["partial"]["recall"] * 100.0, 2),
                "partial_precision": round(m_indobert["partial"]["precision"] * 100.0, 2),
                "strict_recall": round(m_indobert["strict"]["recall"] * 100.0, 2),
                "strict_precision": round(m_indobert["strict"]["precision"] * 100.0, 2),
            },
        }

    out_file = ROOT / "reports" / "spacy_rule_filtered_comparison.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)

    print("\n" + "=" * 90)
    print("FINAL COMPARISON TABLE: SPACY MENTAH vs SPACY+ATURAN vs INDOBERT+ATURAN")
    print("=" * 90)
    print(f"{'Dataset':<12} | {'Variant':<18} | {'Partial Recall':<15} | {'Partial Prec':<15} | {'Strict Recall':<15} | {'Strict Prec':<15}")
    print("-" * 90)
    for name, r in results.items():
        sr = r["spacy_raw"]
        s_rul = r["spacy_rules"]
        ind = r["indobert_rules"]
        print(f"{name:<12} | {'spaCy mentah':<18} | {sr['partial_recall']:>6.2f}%         | {sr['partial_precision']:>6.2f}%        | {sr['strict_recall']:>6.2f}%        | {sr['strict_precision']:>6.2f}%")
        print(f"{'':<12} | {'spaCy + aturan':<18} | {s_rul['partial_recall']:>6.2f}%         | {s_rul['partial_precision']:>6.2f}%        | {s_rul['strict_recall']:>6.2f}%        | {s_rul['strict_precision']:>6.2f}%")
        print(f"{'':<12} | {'IndoBERT + aturan':<18} | {ind['partial_recall']:>6.2f}%         | {ind['partial_precision']:>6.2f}%        | {ind['strict_recall']:>6.2f}%        | {ind['strict_precision']:>6.2f}%")
        print("-" * 90)
    print(f"\nSaved report to: {out_file}")


if __name__ == "__main__":
    run_evaluation()
