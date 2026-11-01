from __future__ import annotations

import json
import time
from typing import Any

from transformers import pipeline

from common import (
    ARTIFACTS,
    SEED,
    bootstrap_ci,
    load_sentences,
    load_split,
    match_entities,
    prf,
    timing_summary,
    token_counts,
    write_json,
)

MODEL = "cahya/bert-base-indonesian-NER"
THRESHOLDS = [0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.85, 0.9, 0.95]


def evaluate(sentences: list[dict[str, Any]], thresholds: list[float]) -> dict[str, Any]:
    ner = pipeline(
        "token-classification",
        model=MODEL,
        aggregation_strategy="simple",
        device=-1,
    )
    ner("joko widodo bertemu sri mulyani di jakarta .")

    per_threshold: dict[float, dict[str, list[dict[str, int]]]] = {
        t: {"strict": [], "partial": [], "token": []} for t in thresholds
    }
    times: list[float] = []
    raw_predictions: list[dict[str, Any]] = []

    for sentence in sentences:
        text = sentence["text_simple"]
        start = time.perf_counter()
        raw = ner(text)
        elapsed = time.perf_counter() - start
        times.append(elapsed)
        pred_all = []
        for result in raw:
            entity_type = (
                "PERSON"
                if result["entity_group"] in {"PER", "PERSON"}
                else result["entity_group"]
            )
            pred_all.append(
                {
                    "entity_type": entity_type,
                    "start": int(result["start"]),
                    "end": int(result["end"]),
                    "score": float(result["score"]),
                    "value": text[int(result["start"]) : int(result["end"])],
                }
            )
        raw_predictions.append(
            {
                "id": sentence["id"],
                "gold_person": [
                    s for s in sentence["spans_simple"] if s["entity_type"] == "PERSON"
                ],
                "pred_all": pred_all,
            }
        )

        for threshold in thresholds:
            pred = [
                p
                for p in pred_all
                if p["entity_type"] == "PERSON" and p["score"] >= threshold
            ]
            gold = sentence["spans_simple"]
            strict_matched, strict_fn, strict_fp = match_entities(gold, pred, "strict")
            partial_matched, partial_fn, partial_fp = match_entities(gold, pred, "partial")
            per_threshold[threshold]["strict"].append(
                {"tp": len(strict_matched), "fp": len(strict_fp), "fn": len(strict_fn)}
            )
            per_threshold[threshold]["partial"].append(
                {"tp": len(partial_matched), "fp": len(partial_fp), "fn": len(partial_fn)}
            )
            per_threshold[threshold]["token"].append(
                token_counts(gold, pred, sentence["offsets_simple"])
            )

    results: dict[str, Any] = {
        "engine": "transformers_pipeline_direct",
        "model": MODEL,
        "aggregation_strategy": "simple",
        "dev_sentences": len(sentences),
        "timing": timing_summary(times),
        "thresholds": {},
    }
    for threshold in thresholds:
        entry: dict[str, Any] = {}
        for scheme in ["strict", "partial", "token"]:
            stats = per_threshold[threshold][scheme]
            totals = {key: sum(s[key] for s in stats) for key in ["tp", "fp", "fn"]}
            metrics = prf(totals["tp"], totals["fp"], totals["fn"])
            metrics["bootstrap_95"] = bootstrap_ci(stats, n_boot=1000, seed=SEED)
            entry[scheme] = metrics
        results["thresholds"][str(threshold)] = entry

    strict_entries = [
        (float(t), results["thresholds"][t]["strict"]) for t in results["thresholds"]
    ]
    best_f1_threshold, best_f1 = max(
        strict_entries,
        key=lambda x: (
            x[1]["f1"],
            results["thresholds"][str(x[0])]["partial"]["f1"],
            x[1]["precision"],
        ),
    )
    best_partial_threshold, best_partial = max(
        strict_entries, key=lambda x: results["thresholds"][str(x[0])]["partial"]["f1"]
    )
    results["selection"] = {
        "best_strict_f1": {"threshold": best_f1_threshold, "metrics": best_f1},
        "best_partial_f1": {"threshold": best_partial_threshold, "metrics": best_partial},
    }

    out_path = ARTIFACTS / "dev_predictions_transformers_pipeline_direct.jsonl"
    with out_path.open("w", encoding="utf-8") as handle:
        for item in raw_predictions:
            handle.write(json.dumps(item, ensure_ascii=False) + "\n")
    results["predictions_path"] = str(out_path)
    return results


def main() -> None:
    sentences, _ = load_sentences(dedup=True)
    dev_ids, _ = load_split()
    dev_set = set(dev_ids)
    dev = [s for s in sentences if s["id"] in dev_set]

    print("running engine=transformers_pipeline_direct mode=simple", flush=True)
    result = evaluate(dev, THRESHOLDS)
    write_json(ARTIFACTS / "step2b_transformers_pipeline.json", result)
    print(
        json.dumps(
            {
                "engine": result["engine"],
                "best_strict_f1": result["selection"]["best_strict_f1"],
                "best_partial_f1": result["selection"]["best_partial_f1"],
                "timing": result["timing"],
            },
            indent=2,
        )
    )
    print(f"wrote {ARTIFACTS / 'step2b_transformers_pipeline.json'}")


if __name__ == "__main__":
    main()
