from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

from common import (
    ARTIFACTS,
    REPORTS,
    load_sentences,
    load_split,
    match_entities,
    prf,
    write_json,
)
from step3_error_analysis import COMMON_WORDS, load_predictions

TITLE_WORDS = set(
    """
    mayjen mayor jenderal jendral letjen irjen komjen brigjen brigadir
    akbp akp kompol kombes kombespol aiptu iptu ipda bripka briptu
    serma serka kopda praka kapolri kapolres kapolda kapolsek
    pol polisi polda polres drs dra dr prof kh ustadz ustad ustadzah
    presiden wapres menteri menko ketua wakil direktur dirjen sekretaris
    anggota koordinator bendahara bapak ibu pak bu mas mbak saudara tuan nyonya
    sdr tn ny manajer pelatih kapten komandan panglima kepala kabid kasat kanit
    tim kuasa hukum personal
    """.split()
)

KNOWN_ORG_TOKENS = {"walhi"}

EXTRA_COMMON = set(
    """
    optimis pesimis yakin ragu mengatakan menyatakan ujar kata jelas tegas
    baru lama besar kecil tinggi rendah baik buruk salah benar masih akan
    telah sudah belum bisa dapat harus ingin mau tidak bukan juga saja lagi
    pula sangat lebih paling seperti sebagai dalam luar atas bawah depan
    belakang kiri kanan sini sana situ ini itu tersebut mantan almarhum mendiang
    """.split()
)


def clean_token(token: str) -> str:
    return token.strip(".,;:!?()[]{}\"'")


def trim_span(
    text: str,
    span: dict[str, Any],
    rules: set[str],
    org_tokens: set[str],
    common_words: set[str],
    gold_person_tokens: set[str],
    token_freq: Counter[str],
) -> list[dict[str, Any]]:
    start = span["start"]
    end = span["end"]
    value = text[start:end]
    if not value:
        return []

    pieces = [value]
    if "split_compound" in rules and " - " in value:
        pieces = [p for p in value.split(" - ") if p.strip()]

    output: list[dict[str, Any]] = []
    search_from = 0
    for piece in pieces:
        idx = value.find(piece, search_from)
        if idx < 0:
            idx = value.find(piece)
        if idx < 0:
            continue
        search_from = idx + len(piece)
        piece_start = start + idx
        tokens = piece.split(" ")
        original_tokens = list(tokens)

        if "titles" in rules:
            while len(tokens) > 1 and clean_token(tokens[0]).lower() in TITLE_WORDS:
                tokens = tokens[1:]

        if "trailing_org" in rules:
            while len(tokens) > 1 and clean_token(tokens[-1]).lower() in org_tokens:
                tokens = tokens[:-1]

        if "trailing_common" in rules:
            while len(tokens) > 1:
                last = clean_token(tokens[-1]).lower()
                if last in common_words or (
                    token_freq.get(last, 0) >= 20 and last not in gold_person_tokens
                ):
                    tokens = tokens[:-1]
                else:
                    break

        if not tokens or tokens == original_tokens:
            new_start, new_end = piece_start, piece_start + len(piece)
        else:
            new_value = " ".join(tokens)
            rel = piece.find(new_value)
            if rel < 0:
                new_start, new_end = piece_start, piece_start + len(piece)
            else:
                new_start = piece_start + rel
                new_end = new_start + len(new_value)

        output.append(
            {
                "entity_type": "PERSON",
                "start": new_start,
                "end": new_end,
                "score": span["score"],
                "value": text[new_start:new_end],
            }
        )
    return output


def dedupe_predictions(preds: list[dict[str, Any]]) -> list[dict[str, Any]]:
    best: dict[tuple[int, int], dict[str, Any]] = {}
    for pred in preds:
        key = (pred["start"], pred["end"])
        if key not in best or pred["score"] > best[key]["score"]:
            best[key] = pred
    return sorted(best.values(), key=lambda x: (x["start"], x["end"]))


def evaluate_rules(
    threshold: float,
    rules: set[str],
    sentences: dict[int, dict[str, Any]],
    predictions: dict[int, dict[str, Any]],
    org_tokens: set[str],
    common_words: set[str],
    gold_person_tokens: set[str],
    token_freq: Counter[str],
) -> dict[str, Any]:
    strict_stats = []
    partial_stats = []
    for sentence_id, item in predictions.items():
        sentence = sentences[sentence_id]
        pred_person = [
            p
            for p in item["pred_all"]
            if p["entity_type"] == "PERSON" and p["score"] >= threshold
        ]
        post: list[dict[str, Any]] = []
        for pred in pred_person:
            post.extend(
                trim_span(
                    sentence["text_simple"],
                    pred,
                    rules,
                    org_tokens,
                    common_words,
                    gold_person_tokens,
                    token_freq,
                )
            )
        post = dedupe_predictions(post)
        gold = sentence["spans_simple"]
        strict_matched, strict_fn, strict_fp = match_entities(gold, post, "strict")
        partial_matched, partial_fn, partial_fp = match_entities(gold, post, "partial")
        strict_stats.append(
            {"tp": len(strict_matched), "fp": len(strict_fp), "fn": len(strict_fn)}
        )
        partial_stats.append(
            {"tp": len(partial_matched), "fp": len(partial_fp), "fn": len(partial_fn)}
        )
    strict_totals = {k: sum(s[k] for s in strict_stats) for k in ["tp", "fp", "fn"]}
    partial_totals = {k: sum(s[k] for s in partial_stats) for k in ["tp", "fp", "fn"]}
    return {
        "threshold": threshold,
        "rules": sorted(rules),
        "strict": prf(**strict_totals),
        "partial": prf(**partial_totals),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--thresholds", default="0.5,0.6,0.7,0.8,0.85")
    args = parser.parse_args()

    sentences_list, _ = load_sentences(dedup=True)
    sentences = {s["id"]: s for s in sentences_list}
    dev_ids, _ = load_split()
    dev_set = set(dev_ids)
    predictions = load_predictions(ARTIFACTS / "dev_predictions_cahya_bert_simple.jsonl")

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

    variants = {
        "baseline": set(),
        "titles": {"titles"},
        "titles_trailing_org": {"titles", "trailing_org"},
        "titles_trailing_org_common": {"titles", "trailing_org", "trailing_common"},
        "titles_split": {"titles", "split_compound"},
        "titles_trailing_org_common_split": {
            "titles",
            "trailing_org",
            "trailing_common",
            "split_compound",
        },
    }

    results = []
    for variant, rules in variants.items():
        for threshold in [float(x) for x in args.thresholds.split(",") if x.strip()]:
            result = evaluate_rules(
                threshold,
                rules,
                sentences,
                predictions,
                org_tokens,
                common_words,
                gold_person_tokens,
                token_freq,
            )
            result["variant"] = variant
            results.append(result)
            print(
                json.dumps(
                    {
                        "variant": variant,
                        "threshold": threshold,
                        "strict": result["strict"],
                        "partial": result["partial"],
                    }
                )
            )

    write_json(ARTIFACTS / "step4_postprocessing.json", results)

    lines = [
        "# Step 4 - Candidate Postprocessing (Dev Only)",
        "",
        "Rules are tuned on dev. Raw gold spans are unchanged. Test is not used.",
        "",
        "| Variant | Threshold | Strict P | Strict R | Strict F1 | Partial P | Partial R | Partial F1 |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for result in sorted(results, key=lambda x: (x["variant"], x["threshold"])):
        lines.append(
            "| {variant} | {threshold:.2f} | {sp:.4f} | {sr:.4f} | {sf:.4f} | {pp:.4f} | {pr:.4f} | {pf:.4f} |".format(
                variant=result["variant"],
                threshold=result["threshold"],
                sp=result["strict"]["precision"],
                sr=result["strict"]["recall"],
                sf=result["strict"]["f1"],
                pp=result["partial"]["precision"],
                pr=result["partial"]["recall"],
                pf=result["partial"]["f1"],
            )
        )

    target_rows = [
        r
        for r in results
        if r["strict"]["precision"] >= 0.90 and r["strict"]["recall"] >= 0.85
    ]
    lines += ["", "## Target Candidates", ""]
    if target_rows:
        best = max(target_rows, key=lambda r: (r["strict"]["f1"], r["strict"]["recall"]))
        lines += [
            f"- Best target row: variant={best['variant']} threshold={best['threshold']:.2f}",
            f"- Strict P={best['strict']['precision']:.4f}, R={best['strict']['recall']:.4f}, F1={best['strict']['f1']:.4f}",
            f"- Partial P={best['partial']['precision']:.4f}, R={best['partial']['recall']:.4f}, F1={best['partial']['f1']:.4f}",
        ]
    else:
        lines.append("- None")
    lines += [
        "",
        "## Rule Definitions",
        "",
        "- titles: strip leading Indonesian titles/ranks from PERSON spans.",
        "- trailing_org: strip trailing tokens seen in dev non-PERSON spans.",
        "- trailing_common: strip trailing common Indonesian words.",
        "- split_compound: split `A - B` into two PERSON spans.",
    ]
    (REPORTS / "step4_postprocessing.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {ARTIFACTS / 'step4_postprocessing.json'}")
    print(f"wrote {REPORTS / 'step4_postprocessing.md'}")


if __name__ == "__main__":
    main()
