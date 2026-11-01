from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

from common import (
    ARTIFACTS,
    REPORTS,
    SEED,
    bootstrap_ci,
    build_analyzer,
    load_sentences,
    load_split,
    match_entities,
    prf,
    timing_summary,
    token_counts,
    write_json,
)

THRESHOLDS = [0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.85, 0.9, 0.95]


def evaluate(
    engine: str,
    mode: str,
    sentences: list[dict[str, Any]],
    thresholds: list[float],
    aggregation_strategy: str = "simple",
) -> dict[str, Any]:
    analyzer, language = build_analyzer(engine, aggregation_strategy=aggregation_strategy)
    warmup_text = "joko widodo bertemu sri mulyani di jakarta ."
    analyzer.analyze(text=warmup_text, entities=None, language=language, score_threshold=0.0)

    text_key = f"text_{mode}"
    offsets_key = f"offsets_{mode}"
    spans_key = f"spans_{mode}"

    per_threshold: dict[float, dict[str, list[dict[str, int]]]] = {
        t: {"strict": [], "partial": [], "token": []} for t in thresholds
    }
    times: list[float] = []
    raw_predictions: list[dict[str, Any]] = []

    for sentence in sentences:
        text = sentence[text_key]
        start = time.perf_counter()
        raw = analyzer.analyze(
            text=text,
            entities=None,
            language=language,
            score_threshold=0.0,
        )
        elapsed = time.perf_counter() - start
        times.append(elapsed)
        pred_all = [
            {
                "entity_type": r.entity_type,
                "start": r.start,
                "end": r.end,
                "score": float(r.score),
                "value": text[r.start : r.end],
            }
            for r in raw
        ]
        raw_predictions.append(
            {
                "id": sentence["id"],
                "gold_person": [
                    s for s in sentence[spans_key] if s["entity_type"] == "PERSON"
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
            gold = sentence[spans_key]
            strict_matched, strict_fn, strict_fp = match_entities(gold, pred, "strict")
            partial_matched, partial_fn, partial_fp = match_entities(gold, pred, "partial")
            per_threshold[threshold]["strict"].append(
                {"tp": len(strict_matched), "fp": len(strict_fp), "fn": len(strict_fn)}
            )
            per_threshold[threshold]["partial"].append(
                {"tp": len(partial_matched), "fp": len(partial_fp), "fn": len(partial_fn)}
            )
            per_threshold[threshold]["token"].append(
                token_counts(gold, pred, sentence[offsets_key])
            )

    results: dict[str, Any] = {
        "engine": engine,
        "mode": mode,
        "aggregation_strategy": aggregation_strategy,
        "language": language,
        "dev_sentences": len(sentences),
        "timing": timing_summary(times),
        "thresholds": {},
    }

    for threshold in thresholds:
        entry: dict[str, Any] = {}
        for scheme in ["strict", "partial", "token"]:
            stats = per_threshold[threshold][scheme]
            totals = {
                key: sum(s[key] for s in stats) for key in ["tp", "fp", "fn"]
            }
            metrics = prf(totals["tp"], totals["fp"], totals["fn"])
            metrics["bootstrap_95"] = bootstrap_ci(stats, n_boot=1000, seed=SEED)
            entry[scheme] = metrics
        results["thresholds"][str(threshold)] = entry

    strict_entries = [
        (float(t), results["thresholds"][t]["strict"]) for t in results["thresholds"]
    ]
    best_f1_threshold, best_f1 = max(
        strict_entries,
        key=lambda x: (x[1]["f1"], results["thresholds"][str(x[0])]["partial"]["f1"], x[1]["precision"]),
    )
    best_partial_threshold, best_partial = max(
        strict_entries, key=lambda x: results["thresholds"][str(x[0])]["partial"]["f1"]
    )
    target_candidates = [
        (float(t), results["thresholds"][t]["strict"])
        for t in results["thresholds"]
        if results["thresholds"][t]["strict"]["precision"] >= 0.90
    ]
    target_threshold = None
    target_metrics = None
    if target_candidates:
        target_threshold, target_metrics = max(
            target_candidates, key=lambda x: (x[1]["recall"], x[1]["f1"])
        )

    results["selection"] = {
        "best_strict_f1": {
            "threshold": best_f1_threshold,
            "metrics": best_f1,
        },
        "best_partial_f1": {
            "threshold": best_partial_threshold,
            "metrics": best_partial,
        },
        "target_precision_90": {
            "threshold": target_threshold,
            "metrics": target_metrics,
        },
    }

    out_path = ARTIFACTS / f"dev_predictions_{engine}_{mode}.jsonl"
    with out_path.open("w", encoding="utf-8") as handle:
        for item in raw_predictions:
            handle.write(json.dumps(item, ensure_ascii=False) + "\n")
    results["predictions_path"] = str(out_path)
    return results


def markdown_table(all_results: list[dict[str, Any]]) -> str:
    lines = [
        "# Step 2 - Engine Comparison (Dev Only)",
        "",
        "Test split is not used. Thresholds are selected on dev only.",
        "",
        "| Engine | Text | Selection | Threshold | Strict P | Strict R | Strict F1 | Partial P | Partial R | Partial F1 | Token F1 | Median ms | p95 ms |",
        "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for result in all_results:
        for selection_name in ["best_strict_f1", "best_partial_f1", "target_precision_90"]:
            selection = result["selection"][selection_name]
            if selection["metrics"] is None:
                continue
            threshold = selection["threshold"]
            entry = result["thresholds"][str(threshold)]
            strict = entry["strict"]
            partial = entry["partial"]
            token = entry["token"]
            lines.append(
                "| {engine} | {mode} | {selection} | {threshold:.2f} | {sp:.4f} | {sr:.4f} | {sf:.4f} | {pp:.4f} | {pr:.4f} | {pf:.4f} | {tf:.4f} | {med:.2f} | {p95:.2f} |".format(
                    engine=result["engine"],
                    mode=result["mode"],
                    selection=selection_name,
                    threshold=threshold,
                    sp=strict["precision"],
                    sr=strict["recall"],
                    sf=strict["f1"],
                    pp=partial["precision"],
                    pr=partial["recall"],
                    pf=partial["f1"],
                    tf=token["f1"],
                    med=result["timing"]["median_ms"],
                    p95=result["timing"]["p95_ms"],
                )
            )
    lines += [
        "",
        "## Raw Threshold 0.0",
        "",
        "| Engine | Text | Strict P | Strict R | Strict F1 | Partial P | Partial R | Partial F1 | Token F1 |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for result in all_results:
        entry = result["thresholds"]["0.0"]
        strict = entry["strict"]
        partial = entry["partial"]
        token = entry["token"]
        lines.append(
            "| {engine} | {mode} | {sp:.4f} | {sr:.4f} | {sf:.4f} | {pp:.4f} | {pr:.4f} | {pf:.4f} | {tf:.4f} |".format(
                engine=result["engine"],
                mode=result["mode"],
                sp=strict["precision"],
                sr=strict["recall"],
                sf=strict["f1"],
                pp=partial["precision"],
                pr=partial["recall"],
                pf=partial["f1"],
                tf=token["f1"],
            )
        )
    lines += [
        "",
        "## Timing",
        "",
        "| Engine | Text | Median ms | p95 ms | Mean ms |",
        "| --- | --- | ---: | ---: | ---: |",
    ]
    for result in all_results:
        timing = result["timing"]
        lines.append(
            f"| {result['engine']} | {result['mode']} | {timing['median_ms']:.2f} | {timing['p95_ms']:.2f} | {timing['mean_ms']:.2f} |"
        )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--engines", default="xx_ent_wiki_sm,en_core_web_lg,cahya_bert")
    parser.add_argument("--modes", default="simple,detok")
    parser.add_argument("--aggregation", default="simple")
    args = parser.parse_args()

    sentences, _ = load_sentences(dedup=True)
    dev_ids, _ = load_split()
    dev_set = set(dev_ids)
    dev = [s for s in sentences if s["id"] in dev_set]

    all_results = []
    for engine in [x.strip() for x in args.engines.split(",") if x.strip()]:
        for mode in [x.strip() for x in args.modes.split(",") if x.strip()]:
            print(f"running engine={engine} mode={mode}", flush=True)
            result = evaluate(engine, mode, dev, THRESHOLDS, args.aggregation)
            all_results.append(result)
            write_json(ARTIFACTS / f"step2_{engine}_{mode}.json", result)
            print(
                json.dumps(
                    {
                        "engine": engine,
                        "mode": mode,
                        "best_strict_f1": result["selection"]["best_strict_f1"],
                        "best_partial_f1": result["selection"]["best_partial_f1"],
                        "target_precision_90": result["selection"]["target_precision_90"],
                        "timing": result["timing"],
                    },
                    indent=2,
                ),
                flush=True,
            )

    write_json(ARTIFACTS / "step2_engine_comparison.json", all_results)
    (REPORTS / "step2_engine_comparison.md").write_text(
        markdown_table(all_results), encoding="utf-8"
    )
    print(f"wrote {ARTIFACTS / 'step2_engine_comparison.json'}")
    print(f"wrote {REPORTS / 'step2_engine_comparison.md'}")


if __name__ == "__main__":
    main()
