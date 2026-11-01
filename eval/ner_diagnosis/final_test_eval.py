from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

from presidio_analyzer import RecognizerResult

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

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
from person_postprocessing import postprocess_person_results
from step3_error_analysis import (
    COMMON_WORDS,
    categorize_fn,
    categorize_fp,
    example_row,
    write_csv,
)

PERSON_SCORE_THRESHOLD = 0.64
BASELINE_ENGINE = "xx_ent_wiki_sm"
FINAL_ENGINE = "cahya_bert"


def collect_predictions(
    engine: str,
    sentences: list[dict[str, Any]],
) -> tuple[dict[int, dict[str, Any]], dict[str, float]]:
    analyzer, language = build_analyzer(engine)
    analyzer.analyze(
        text="joko widodo bertemu sri mulyani di jakarta .",
        entities=None,
        language=language,
        score_threshold=0.0,
    )
    predictions: dict[int, dict[str, Any]] = {}
    times: list[float] = []
    for sentence in sentences:
        text = sentence["text_simple"]
        start = time.perf_counter()
        raw = analyzer.analyze(
            text=text,
            entities=None,
            language=language,
            score_threshold=0.0,
        )
        times.append(time.perf_counter() - start)
        predictions[sentence["id"]] = {
            "id": sentence["id"],
            "gold_person": [
                span for span in sentence["spans_simple"] if span["entity_type"] == "PERSON"
            ],
            "pred_all": [
                {
                    "entity_type": result.entity_type,
                    "start": result.start,
                    "end": result.end,
                    "score": float(result.score),
                    "value": text[result.start : result.end],
                }
                for result in raw
            ],
        }
    return predictions, timing_summary(times)


def apply_final_postprocess(
    predictions: dict[int, dict[str, Any]],
    sentences: dict[int, dict[str, Any]],
    threshold: float,
) -> dict[int, dict[str, Any]]:
    output: dict[int, dict[str, Any]] = {}
    for sentence_id, item in predictions.items():
        text = sentences[sentence_id]["text_simple"]
        results = [
            RecognizerResult(
                entity_type=pred["entity_type"],
                start=pred["start"],
                end=pred["end"],
                score=pred["score"],
            )
            for pred in item["pred_all"]
        ]
        processed = postprocess_person_results(results, text, threshold)
        processed_preds = [
            {
                "entity_type": result.entity_type,
                "start": result.start,
                "end": result.end,
                "score": float(result.score),
                "value": text[result.start : result.end],
            }
            for result in processed
        ]
        below_threshold = [
            pred
            for pred in item["pred_all"]
            if pred["entity_type"] == "PERSON" and pred["score"] < threshold
        ]
        output[sentence_id] = {
            "id": sentence_id,
            "gold_person": item["gold_person"],
            "pred_all": processed_preds + below_threshold,
        }
    return output


def evaluate(
    predictions: dict[int, dict[str, Any]],
    sentences: dict[int, dict[str, Any]],
    threshold: float,
    postprocess: bool,
) -> dict[str, Any]:
    strict_stats = []
    partial_stats = []
    token_stats = []
    fp_items = []
    fn_items = []
    common_words = COMMON_WORDS
    dev_ids, _ = load_split()
    dev_set = set(dev_ids)
    sentences_list = list(sentences.values())
    token_freq: Counter[str] = Counter(
        token.lower()
        for sentence in sentences_list
        if sentence["id"] in dev_set
        for token in sentence["tokens"]
    )
    gold_person_tokens = {
        token.lower()
        for sentence in sentences_list
        if sentence["id"] in dev_set
        for span in sentence["spans_simple"]
        if span["entity_type"] == "PERSON"
        for token in span["token_value"].split()
    }

    for sentence_id, item in predictions.items():
        sentence = sentences[sentence_id]
        pred_all = item["pred_all"]
        if postprocess:
            pred_person = [
                p
                for p in pred_all
                if p["entity_type"] == "PERSON" and p["score"] >= threshold
            ]
        else:
            pred_person = [
                p
                for p in pred_all
                if p["entity_type"] == "PERSON" and p["score"] >= threshold
            ]
        gold = sentence["spans_simple"]
        strict_matched, strict_fn, strict_fp = match_entities(gold, pred_person, "strict")
        partial_matched, partial_fn, partial_fp = match_entities(gold, pred_person, "partial")
        strict_stats.append(
            {"tp": len(strict_matched), "fp": len(strict_fp), "fn": len(strict_fn)}
        )
        partial_stats.append(
            {"tp": len(partial_matched), "fp": len(partial_fp), "fn": len(partial_fn)}
        )
        token_stats.append(token_counts(gold, pred_person, sentence["offsets_simple"]))

        for pred in strict_fp:
            category, details = categorize_fp(
                pred,
                pred_person,
                gold,
                common_words,
                gold_person_tokens,
                token_freq,
            )
            fp_items.append(
                {
                    "id": sentence_id,
                    "text": sentence["text_simple"],
                    "pred": pred,
                    "gold_all": gold,
                    "category": category,
                    "details": details,
                }
            )
        for gold_span in strict_fn:
            category, details = categorize_fn(gold_span, pred_all, threshold)
            fn_items.append(
                {
                    "id": sentence_id,
                    "text": sentence["text_simple"],
                    "gold": gold_span,
                    "pred_person": pred_person,
                    "pred_all": pred_all,
                    "category": category,
                    "details": details,
                }
            )

    strict_totals = {k: sum(s[k] for s in strict_stats) for k in ["tp", "fp", "fn"]}
    partial_totals = {k: sum(s[k] for s in partial_stats) for k in ["tp", "fp", "fn"]}
    token_totals = {k: sum(s[k] for s in token_stats) for k in ["tp", "fp", "fn"]}
    return {
        "threshold": threshold,
        "postprocess": postprocess,
        "strict": {
            **prf(**strict_totals),
            "bootstrap_95": bootstrap_ci(strict_stats, n_boot=1000, seed=SEED),
        },
        "partial": {
            **prf(**partial_totals),
            "bootstrap_95": bootstrap_ci(partial_stats, n_boot=1000, seed=SEED),
        },
        "token": {
            **prf(**token_totals),
            "bootstrap_95": bootstrap_ci(token_stats, n_boot=1000, seed=SEED),
        },
        "fp_items": fp_items,
        "fn_items": fn_items,
        "fp_categories": dict(Counter(item["category"] for item in fp_items)),
        "fn_categories": dict(Counter(item["category"] for item in fn_items)),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=["dev", "test"], default="test")
    parser.add_argument("--examples", type=int, default=30)
    args = parser.parse_args()

    sentences_list, _ = load_sentences(dedup=True)
    sentences = {s["id"]: s for s in sentences_list}
    dev_ids, test_ids = load_split()
    ids = dev_ids if args.split == "dev" else test_ids
    selected = [sentences[i] for i in ids]

    print(f"running baseline={BASELINE_ENGINE} split={args.split}", flush=True)
    baseline_predictions, baseline_timing = collect_predictions(BASELINE_ENGINE, selected)
    print(f"running final={FINAL_ENGINE} split={args.split}", flush=True)
    final_predictions, final_timing = collect_predictions(FINAL_ENGINE, selected)
    final_processed = apply_final_postprocess(
        final_predictions, sentences, PERSON_SCORE_THRESHOLD
    )

    baseline_eval = evaluate(
        baseline_predictions, sentences, threshold=0.0, postprocess=False
    )
    final_eval = evaluate(
        final_processed, sentences, threshold=PERSON_SCORE_THRESHOLD, postprocess=True
    )
    baseline_eval["timing"] = baseline_timing
    final_eval["timing"] = final_timing
    baseline_eval["engine"] = BASELINE_ENGINE
    final_eval["engine"] = FINAL_ENGINE
    baseline_eval["split"] = args.split
    final_eval["split"] = args.split

    payload = {
        "split": args.split,
        "seed": SEED,
        "sentences": len(selected),
        "gold_person": sum(
            1
            for sentence in selected
            for span in sentence["spans_simple"]
            if span["entity_type"] == "PERSON"
        ),
        "person_score_threshold": PERSON_SCORE_THRESHOLD,
        "baseline": baseline_eval,
        "final": final_eval,
    }
    write_json(ARTIFACTS / f"final_{args.split}_metrics.json", payload)
    write_csv(
        ARTIFACTS / f"final_{args.split}_fp.csv",
        [example_row(item, "fp") for item in final_eval["fp_items"]],
    )
    write_csv(
        ARTIFACTS / f"final_{args.split}_fn.csv",
        [example_row(item, "fn") for item in final_eval["fn_items"]],
    )

    with (ARTIFACTS / f"final_{args.split}_predictions.jsonl").open(
        "w", encoding="utf-8"
    ) as handle:
        for item in final_processed.values():
            handle.write(json.dumps(item, ensure_ascii=False) + "\n")

    lines = [
        f"# Final Evaluation - {args.split.capitalize()} Split",
        "",
        f"- Sentences: {payload['sentences']}",
        f"- Gold PERSON spans: {payload['gold_person']}",
        f"- Baseline: {BASELINE_ENGINE} (threshold 0.0)",
        f"- Final: {FINAL_ENGINE} + postprocessing (threshold {PERSON_SCORE_THRESHOLD})",
        "",
        "| Pipeline | Scheme | TP | FP | FN | Precision | Recall | F1 | 95% CI P | 95% CI R | 95% CI F1 |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- | --- |",
    ]
    for name, result in [("Baseline", baseline_eval), ("Final", final_eval)]:
        for scheme in ["strict", "partial", "token"]:
            metrics = result[scheme]
            ci = metrics["bootstrap_95"]
            lines.append(
                "| {name} | {scheme} | {tp} | {fp} | {fn} | {p:.4f} | {r:.4f} | {f:.4f} | {pl:.4f}-{ph:.4f} | {rl:.4f}-{rh:.4f} | {fl:.4f}-{fh:.4f} |".format(
                    name=name,
                    scheme=scheme,
                    tp=metrics["tp"],
                    fp=metrics["fp"],
                    fn=metrics["fn"],
                    p=metrics["precision"],
                    r=metrics["recall"],
                    f=metrics["f1"],
                    pl=ci["precision"]["low"],
                    ph=ci["precision"]["high"],
                    rl=ci["recall"]["low"],
                    rh=ci["recall"]["high"],
                    fl=ci["f1"]["low"],
                    fh=ci["f1"]["high"],
                )
            )
    lines += [
        "",
        "## Timing",
        "",
        "| Pipeline | Median ms | p95 ms | Mean ms |",
        "| --- | ---: | ---: | ---: |",
        f"| Baseline | {baseline_timing['median_ms']:.2f} | {baseline_timing['p95_ms']:.2f} | {baseline_timing['mean_ms']:.2f} |",
        f"| Final | {final_timing['median_ms']:.2f} | {final_timing['p95_ms']:.2f} | {final_timing['mean_ms']:.2f} |",
        "",
        "## Final Error Categories",
        "",
        "### FP",
        "",
        "| Category | Count |",
        "| --- | ---: |",
    ]
    for key, value in sorted(final_eval["fp_categories"].items(), key=lambda x: -x[1]):
        lines.append(f"| {key} | {value} |")
    lines += ["", "### FN", "", "| Category | Count |", "| --- | ---: |"]
    for key, value in sorted(final_eval["fn_categories"].items(), key=lambda x: -x[1]):
        lines.append(f"| {key} | {value} |")

    for kind, title in [("fp", "False Positives"), ("fn", "False Negatives")]:
        items = final_eval[f"{kind}_items"][: args.examples]
        lines += [f"", f"## {title} - {len(items)} Examples", ""]
        for item in items:
            if kind == "fp":
                pred = item["pred"]
                gold = item["details"].get("gold")
                lines += [
                    f"### id {item['id']} - {item['category']}",
                    "",
                    f"Text: `{item['text']}`",
                    "",
                    f"Pred: `{pred['value']}` [{pred['start']}:{pred['end']}] score={pred['score']:.4f}",
                ]
                if gold:
                    lines.append(
                        f"Gold overlap: `{gold['value']}` type={gold['entity_type']} [{gold['start']}:{gold['end']}]"
                    )
                lines.append("")
            else:
                gold = item["gold"]
                best = item["details"].get("best")
                lines += [
                    f"### id {item['id']} - {item['category']}",
                    "",
                    f"Text: `{item['text']}`",
                    "",
                    f"Gold: `{gold['value']}` [{gold['start']}:{gold['end']}] orphan_i={gold.get('orphan_i', False)}",
                ]
                if best:
                    lines.append(
                        f"Best raw pred: `{best['value']}` type={best['entity_type']} score={best['score']:.4f} [{best['start']}:{best['end']}]"
                    )
                lines.append("")

    (REPORTS / f"final_{args.split}_report.md").write_text(
        "\n".join(lines), encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "split": args.split,
                "baseline_strict": baseline_eval["strict"],
                "final_strict": final_eval["strict"],
                "final_partial": final_eval["partial"],
                "final_token": final_eval["token"],
                "timing": final_timing,
            },
            indent=2,
        )
    )
    print(f"wrote {ARTIFACTS / f'final_{args.split}_metrics.json'}")
    print(f"wrote {REPORTS / f'final_{args.split}_report.md'}")


if __name__ == "__main__":
    main()
