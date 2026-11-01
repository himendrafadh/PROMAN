from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from common import (
    ARTIFACTS,
    REPORTS,
    load_sentences,
    load_split,
    match_entities,
    overlap,
    write_json,
)

COMMON_WORDS = set(
    """
    saya kami kita anda kamu dia mereka ia aku engkau kalian bapak ibu pak bu mas mbak saudara tuan nyonya
    presiden wakil menteri ketua anggota direktur jenderal jendral polisi guru dokter perawat artis aktor aktris
    pemain pelatih kiper penjaga penyerang gelandang bek kapten manajer
    orang warga masyarakat rakyat anak istri suami putra putri ayah kakak adik teman
    raja ratu pangeran tuhan allah nabi rasul
    kota kabupaten provinsi negara pulau sungai gunung
    hari bulan tahun minggu jam
    """.split()
)


def load_predictions(path: Path) -> dict[int, dict[str, Any]]:
    predictions: dict[int, dict[str, Any]] = {}
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            item = json.loads(line)
            predictions[item["id"]] = item
    return predictions


def person_predictions(pred_all: list[dict[str, Any]], threshold: float) -> list[dict[str, Any]]:
    return [
        p
        for p in pred_all
        if p["entity_type"] == "PERSON" and p["score"] >= threshold
    ]


def best_overlap(span: dict[str, Any], spans: list[dict[str, Any]]) -> tuple[int, dict[str, Any] | None]:
    best = (0, None)
    for other in spans:
        ov = overlap(span["start"], span["end"], other["start"], other["end"])
        if ov > best[0]:
            best = (ov, other)
    return best


def same_value(a: dict[str, Any], b: dict[str, Any]) -> bool:
    return re.sub(r"[^0-9a-z]+", "", a["value"].lower()) == re.sub(
        r"[^0-9a-z]+", "", b["value"].lower()
    )


def categorize_fp(
    pred: dict[str, Any],
    all_pred_person: list[dict[str, Any]],
    gold_all: list[dict[str, Any]],
    common_words: set[str],
    gold_person_tokens: set[str],
    token_freq: Counter[str],
) -> tuple[str, dict[str, Any]]:
    duplicates = [
        p
        for p in all_pred_person
        if p is not pred
        and (
            (p["start"] == pred["start"] and p["end"] == pred["end"])
            or (overlap(p["start"], p["end"], pred["start"], pred["end"]) > 0 and same_value(p, pred))
        )
    ]
    if duplicates:
        return "duplicate", {"duplicate_of": duplicates[0]}

    ov, gold = best_overlap(pred, gold_all)
    if ov > 0 and gold is not None and gold["entity_type"] != "PERSON":
        return "gold_other_type", {"gold": gold}

    gold_person = [s for s in gold_all if s["entity_type"] == "PERSON"]
    ov, gold = best_overlap(pred, gold_person)
    if ov > 0 and gold is not None:
        if pred["start"] <= gold["start"] and pred["end"] >= gold["end"]:
            subtype = "boundary_too_long"
        elif pred["start"] >= gold["start"] and pred["end"] <= gold["end"]:
            subtype = "boundary_too_short"
        else:
            subtype = "boundary_partial"
        return subtype, {"gold": gold, "overlap": ov}

    value = pred["value"].strip().lower()
    single_token = " " not in value
    if value in common_words or (
        single_token
        and token_freq.get(value, 0) >= 20
        and value not in gold_person_tokens
    ):
        return "common_word", {"token_freq": token_freq.get(value, 0)}

    if len(value) <= 2 or not re.search(r"[0-9a-z]", value):
        return "subword_fragment", {}

    return "no_gold_entity", {}


def categorize_fn(
    gold: dict[str, Any],
    pred_all: list[dict[str, Any]],
    threshold: float,
) -> tuple[str, dict[str, Any]]:
    raw_person = [
        p
        for p in pred_all
        if p["entity_type"] == "PERSON"
        and overlap(gold["start"], gold["end"], p["start"], p["end"]) > 0
    ]
    if raw_person:
        best = max(raw_person, key=lambda p: (p["score"], overlap(gold["start"], gold["end"], p["start"], p["end"])))
        if best["score"] < threshold:
            return "below_threshold", {"best": best}
        return "boundary_error", {"best": best}

    raw_other = [
        p
        for p in pred_all
        if p["entity_type"] != "PERSON"
        and overlap(gold["start"], gold["end"], p["start"], p["end"]) > 0
    ]
    if raw_other:
        best = max(raw_other, key=lambda p: p["score"])
        return "detected_other_type", {"best": best}

    if gold.get("orphan_i"):
        return "not_detected_orphan", {}
    return "not_detected", {}


def analyze_threshold(
    threshold: float,
    sentences: dict[int, dict[str, Any]],
    predictions: dict[int, dict[str, Any]],
    common_words: set[str],
    gold_person_tokens: set[str],
    token_freq: Counter[str],
) -> dict[str, Any]:
    fp_items: list[dict[str, Any]] = []
    fn_items: list[dict[str, Any]] = []
    category_counts = {
        "fp": Counter(),
        "fn": Counter(),
        "fp_subtype": Counter(),
        "fn_subtype": Counter(),
    }

    for sentence_id, item in predictions.items():
        sentence = sentences[sentence_id]
        gold_all = sentence["spans_simple"]
        pred_all = item["pred_all"]
        pred_person = person_predictions(pred_all, threshold)
        matched, unmatched_gold, unmatched_pred = match_entities(gold_all, pred_person, "strict")

        for pred in unmatched_pred:
            category, details = categorize_fp(
                pred,
                pred_person,
                gold_all,
                common_words,
                gold_person_tokens,
                token_freq,
            )
            category_counts["fp"][category] += 1
            if category.startswith("boundary_"):
                category_counts["fp_subtype"][category] += 1
            fp_items.append(
                {
                    "id": sentence_id,
                    "text": sentence["text_simple"],
                    "pred": pred,
                    "gold_all": gold_all,
                    "category": category,
                    "details": details,
                }
            )

        for gold in unmatched_gold:
            category, details = categorize_fn(gold, pred_all, threshold)
            category_counts["fn"][category] += 1
            fn_items.append(
                {
                    "id": sentence_id,
                    "text": sentence["text_simple"],
                    "gold": gold,
                    "pred_person": pred_person,
                    "pred_all": pred_all,
                    "category": category,
                    "details": details,
                }
            )

    return {
        "threshold": threshold,
        "fp": len(fp_items),
        "fn": len(fn_items),
        "category_counts": {
            key: dict(value) for key, value in category_counts.items()
        },
        "fp_items": fp_items,
        "fn_items": fn_items,
    }


def example_row(item: dict[str, Any], kind: str) -> dict[str, Any]:
    if kind == "fp":
        pred = item["pred"]
        gold = item["details"].get("gold")
        return {
            "id": item["id"],
            "category": item["category"],
            "pred_value": pred["value"],
            "pred_start": pred["start"],
            "pred_end": pred["end"],
            "pred_score": round(pred["score"], 4),
            "gold_value": gold["value"] if gold else "",
            "gold_type": gold["entity_type"] if gold else "",
            "gold_start": gold["start"] if gold else "",
            "gold_end": gold["end"] if gold else "",
            "text": item["text"],
        }
    gold = item["gold"]
    best = item["details"].get("best")
    return {
        "id": item["id"],
        "category": item["category"],
        "gold_value": gold["value"],
        "gold_start": gold["start"],
        "gold_end": gold["end"],
        "gold_orphan_i": gold.get("orphan_i", False),
        "best_pred_value": best["value"] if best else "",
        "best_pred_type": best["entity_type"] if best else "",
        "best_pred_score": round(best["score"], 4) if best else "",
        "text": item["text"],
    }


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--thresholds", default="0.6,0.8")
    parser.add_argument("--examples", type=int, default=30)
    args = parser.parse_args()

    sentences_list, _ = load_sentences(dedup=True)
    sentences = {s["id"]: s for s in sentences_list}
    dev_ids, _ = load_split()
    dev_set = set(dev_ids)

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

    predictions = load_predictions(ARTIFACTS / "dev_predictions_cahya_bert_simple.jsonl")
    all_results = []
    for threshold in [float(x) for x in args.thresholds.split(",") if x.strip()]:
        result = analyze_threshold(
            threshold,
            sentences,
            predictions,
            COMMON_WORDS,
            gold_person_tokens,
            token_freq,
        )
        all_results.append(result)
        write_json(ARTIFACTS / f"step3_error_analysis_{threshold:.2f}.json", result)
        write_csv(
            ARTIFACTS / f"step3_fp_{threshold:.2f}.csv",
            [example_row(item, "fp") for item in result["fp_items"]],
        )
        write_csv(
            ARTIFACTS / f"step3_fn_{threshold:.2f}.csv",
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

    write_json(ARTIFACTS / "step3_error_analysis.json", all_results)

    main_result = min(all_results, key=lambda x: abs(x["threshold"] - 0.6))
    lines = [
        "# Step 3 - Error Analysis (Dev Only)",
        "",
        "Engine: cahya/bert-base-indonesian-NER, simple text, strict matching.",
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
        lines += [
            "",
            "### FN Categories",
            "",
            "| Category | Count |",
            "| --- | ---: |",
        ]
        for key, value in sorted(result["category_counts"]["fn"].items(), key=lambda x: -x[1]):
            lines.append(f"| {key} | {value} |")
        lines.append("")

    for kind, title in [("fp", "False Positives"), ("fn", "False Negatives")]:
        items = main_result[f"{kind}_items"][: args.examples]
        lines += [
            f"## {title} - 30 Examples at Threshold {main_result['threshold']:.2f}",
            "",
        ]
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

    (REPORTS / "step3_error_analysis.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {ARTIFACTS / 'step3_error_analysis.json'}")
    print(f"wrote {REPORTS / 'step3_error_analysis.md'}")


if __name__ == "__main__":
    main()
