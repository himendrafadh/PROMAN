from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

from common import ARTIFACTS, REPORTS, load_sentences, load_split, match_entities, write_json
from step3_error_analysis import (
    COMMON_WORDS,
    analyze_threshold,
    example_row,
    load_predictions,
    write_csv,
)
from step4_postprocessing import (
    EXTRA_COMMON,
    KNOWN_ORG_TOKENS,
    dedupe_predictions,
    trim_span,
)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--thresholds", default="0.6,0.7")
    parser.add_argument("--examples", type=int, default=30)
    args = parser.parse_args()

    sentences_list, _ = load_sentences(dedup=True)
    sentences = {s["id"]: s for s in sentences_list}
    dev_ids, _ = load_split()
    dev_set = set(dev_ids)
    raw = load_predictions(ARTIFACTS / "dev_predictions_cahya_bert_simple.jsonl")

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
    org_tokens = {
        token.lower()
        for sentence in sentences_list
        if sentence["id"] in dev_set
        for span in sentence["spans_simple"]
        if span["entity_type"] != "PERSON"
        for token in span["token_value"].split()
        if token.lower() not in gold_person_tokens
    } | KNOWN_ORG_TOKENS
    common_words = COMMON_WORDS | EXTRA_COMMON
    rules = {"titles", "trailing_org", "trailing_common", "split_compound"}

    post_predictions: dict[int, dict[str, Any]] = {}
    for sentence_id, item in raw.items():
        text = sentences[sentence_id]["text_simple"]
        post_person: list[dict[str, Any]] = []
        for pred in item["pred_all"]:
            if pred["entity_type"] == "PERSON":
                post_person.extend(
                    trim_span(
                        text,
                        pred,
                        rules,
                        org_tokens,
                        common_words,
                        gold_person_tokens,
                        token_freq,
                    )
                )
        post_person = dedupe_predictions(post_person)
        others = [p for p in item["pred_all"] if p["entity_type"] != "PERSON"]
        post_predictions[sentence_id] = {
            "id": sentence_id,
            "gold_person": item["gold_person"],
            "pred_all": post_person + others,
        }

    all_results = []
    for threshold in [float(x) for x in args.thresholds.split(",") if x.strip()]:
        result = analyze_threshold(
            threshold,
            sentences,
            post_predictions,
            common_words,
            gold_person_tokens,
            token_freq,
        )
        all_results.append(result)
        write_json(ARTIFACTS / f"step5_postprocess_errors_{threshold:.2f}.json", result)
        write_csv(
            ARTIFACTS / f"step5_fp_{threshold:.2f}.csv",
            [example_row(item, "fp") for item in result["fp_items"]],
        )
        write_csv(
            ARTIFACTS / f"step5_fn_{threshold:.2f}.csv",
            [example_row(item, "fn") for item in result["fn_items"]],
        )
        print(
            json.dumps(
                {
                    "threshold": threshold,
                    "fp": result["fp"],
                    "fn": result["fn"],
                    "category_counts": result["category_counts"],
                },
                indent=2,
            )
        )

    write_json(ARTIFACTS / "step5_postprocess_errors.json", all_results)
    main_result = min(all_results, key=lambda x: abs(x["threshold"] - 0.6))
    lines = [
        "# Step 5 - Errors After Postprocessing (Dev Only)",
        "",
        "Rules: titles + trailing_org + trailing_common + split_compound.",
        "",
    ]
    for result in all_results:
        lines += [
            f"## Threshold {result['threshold']:.2f}",
            "",
            f"- FP: {result['fp']}",
            f"- FN: {result['fn']}",
            "",
            "### FP Categories",
            "",
            "| Category | Count |",
            "| --- | ---: |",
        ]
        for key, value in sorted(result["category_counts"]["fp"].items(), key=lambda x: -x[1]):
            lines.append(f"| {key} | {value} |")
        lines += ["", "### FN Categories", "", "| Category | Count |", "| --- | ---: |"]
        for key, value in sorted(result["category_counts"]["fn"].items(), key=lambda x: -x[1]):
            lines.append(f"| {key} | {value} |")
        lines.append("")

    for kind, title in [("fp", "False Positives"), ("fn", "False Negatives")]:
        items = main_result[f"{kind}_items"][: args.examples]
        lines += [f"## {title} - {len(items)} Examples at Threshold {main_result['threshold']:.2f}", ""]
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
    (REPORTS / "step5_postprocess_errors.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {ARTIFACTS / 'step5_postprocess_errors.json'}")
    print(f"wrote {REPORTS / 'step5_postprocess_errors.md'}")


if __name__ == "__main__":
    main()
