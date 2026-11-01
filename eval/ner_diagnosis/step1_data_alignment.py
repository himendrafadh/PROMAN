from __future__ import annotations

import json
import random
from collections import Counter
from pathlib import Path

from common import (
    ARTIFACTS,
    LABELS,
    REPORTS,
    SEED,
    load_sentences,
    save_split,
    stratified_split,
    write_json,
)


def main() -> None:
    sentences, duplicates = load_sentences(dedup=True)
    raw, _ = load_sentences(dedup=False)
    tag_counts = Counter(tag for sentence in raw for tag in sentence["tags"])
    b_counts = {label: tag_counts[f"B-{label}"] for label in LABELS}
    i_counts = {label: tag_counts[f"I-{label}"] for label in LABELS}
    orphan_counts = {
        label: sum(
            1
            for sentence in raw
            for span in sentence["spans_simple"]
            if span["label"] == label and span["orphan_i"]
        )
        for label in LABELS
    }
    merged_counts = {
        label: sum(
            1 for sentence in raw for span in sentence["spans_simple"] if span["label"] == label
        )
        for label in LABELS
    }

    simple_mismatches = []
    detok_mismatches = []
    for sentence in raw:
        for span in sentence["spans_simple"]:
            if sentence["text_simple"][span["start"] : span["end"]] != span["token_value"]:
                simple_mismatches.append(
                    {
                        "id": sentence["id"],
                        "span": span["value"],
                        "token_value": span["token_value"],
                    }
                )
        for span in sentence["spans_detok"]:
            actual = sentence["text_detok"][span["start"] : span["end"]]
            expected = "".join(sentence["tokens"][span["token_start"] : span["token_end"] + 1])
            if actual.replace(" ", "") != expected.replace(" ", ""):
                detok_mismatches.append(
                    {
                        "id": sentence["id"],
                        "span": actual,
                        "token_value": span["token_value"],
                    }
                )

    all_tokens = [tok for sentence in raw for tok in sentence["tokens"]]
    person_sentences = sum(1 for sentence in sentences if sentence["has_person"])
    dev_ids, test_ids = stratified_split(sentences, seed=SEED)
    split_path = save_split(dev_ids, test_ids, seed=SEED)

    person_examples = [s for s in sentences if s["has_person"]]
    rng = random.Random(SEED)
    sampled = rng.sample(person_examples, min(20, len(person_examples)))
    orphan_examples = [
        sentence
        for sentence in raw
        if any(span["orphan_i"] and span["label"] == "PPL" for span in sentence["spans_simple"])
    ]

    examples = []
    for sentence in sampled:
        gold = [s for s in sentence["spans_simple"] if s["entity_type"] == "PERSON"]
        examples.append(
            {
                "id": sentence["id"],
                "text_simple": sentence["text_simple"],
                "text_detok": sentence["text_detok"],
                "gold_person": [
                    {
                        "value": s["value"],
                        "start": s["start"],
                        "end": s["end"],
                        "substring": sentence["text_simple"][s["start"] : s["end"]],
                        "token_start": s["token_start"],
                        "token_end": s["token_end"],
                        "orphan_i": s["orphan_i"],
                    }
                    for s in gold
                ],
            }
        )

    payload = {
        "raw_sentences": len(raw),
        "dedup_sentences": len(sentences),
        "duplicates_removed": len(duplicates),
        "duplicates": duplicates,
        "tag_counts": dict(sorted(tag_counts.items())),
        "b_counts": b_counts,
        "i_counts": i_counts,
        "orphan_i_counts": orphan_counts,
        "merged_span_counts": merged_counts,
        "gold_person_simple": merged_counts["PPL"],
        "gold_person_detok": merged_counts["PPL"],
        "sentences_with_person": person_sentences,
        "sentences_without_person": len(sentences) - person_sentences,
        "tokens": len(all_tokens),
        "lowercase_tokens": sum(1 for tok in all_tokens if tok == tok.lower()),
        "tokens_with_uppercase": sum(1 for tok in all_tokens if any(c.isupper() for c in tok)),
        "simple_offset_mismatches": len(simple_mismatches),
        "detok_offset_mismatches": len(detok_mismatches),
        "simple_mismatch_examples": simple_mismatches[:10],
        "detok_mismatch_examples": detok_mismatches[:10],
        "split": {
            "path": str(split_path),
            "dev": len(dev_ids),
            "test": len(test_ids),
            "dev_person_sentences": sum(
                1 for s in sentences if s["id"] in set(dev_ids) and s["has_person"]
            ),
            "test_person_sentences": sum(
                1 for s in sentences if s["id"] in set(test_ids) and s["has_person"]
            ),
        },
        "examples": examples,
        "orphan_examples": [
            {
                "id": sentence["id"],
                "text": sentence["text_simple"],
                "tokens": sentence["tokens"],
                "tags": sentence["tags"],
                "spans": [
                    {
                        "value": s["value"],
                        "start": s["start"],
                        "end": s["end"],
                        "token_start": s["token_start"],
                        "token_end": s["token_end"],
                        "orphan_i": s["orphan_i"],
                    }
                    for s in sentence["spans_simple"]
                    if s["label"] == "PPL"
                ],
            }
            for sentence in orphan_examples
        ],
    }
    write_json(ARTIFACTS / "step1_data_alignment.json", payload)

    lines = [
        "# Step 1 - Data Alignment",
        "",
        f"- Raw sentences: {len(raw)}",
        f"- Deduplicated sentences: {len(sentences)}",
        f"- Duplicates removed: {len(duplicates)}",
        f"- Tokens: {len(all_tokens)}",
        f"- Tokens with uppercase: {payload['tokens_with_uppercase']}",
        f"- B-PPL: {b_counts['PPL']}",
        f"- I-PPL: {i_counts['PPL']}",
        f"- Orphan I-PPL: {orphan_counts['PPL']}",
        f"- Merged PERSON spans: {merged_counts['PPL']}",
        f"- Sentences with PERSON: {person_sentences}",
        f"- Sentences without PERSON: {len(sentences) - person_sentences}",
        f"- Simple offset mismatches: {len(simple_mismatches)}",
        f"- Detok offset mismatches: {len(detok_mismatches)}",
        f"- Dev/test sizes: {len(dev_ids)}/{len(test_ids)}",
        f"- Dev/test PERSON sentences: {payload['split']['dev_person_sentences']}/{payload['split']['test_person_sentences']}",
        "",
        "## Tag Counts",
        "",
        "| Tag | Count |",
        "| --- | ---: |",
    ]
    for tag, count in sorted(tag_counts.items()):
        lines.append(f"| {tag} | {count} |")
    lines += ["", "## Merged Spans", "", "| Label | B | I | Orphan I | Merged |", "| --- | ---: | ---: | ---: | ---: |"]
    for label in LABELS:
        lines.append(
            f"| {label} | {b_counts[label]} | {i_counts[label]} | {orphan_counts[label]} | {merged_counts[label]} |"
        )
    lines += ["", "## Duplicate Sentences", ""]
    if duplicates:
        for item in duplicates:
            lines.append(
                f"- source {item['source_index']} duplicates source {item['first_source_index']}: {item['text']}"
            )
    else:
        lines.append("- None")
    lines += ["", "## Orphan I-PPL Examples", ""]
    for item in payload["orphan_examples"]:
        lines.append(f"- id {item['id']}: {item['text']}")
        for span in item["spans"]:
            lines.append(
                f"  - `{span['value']}` token {span['token_start']}..{span['token_end']} orphan={span['orphan_i']}"
            )
    lines += ["", "## 20 Random PERSON Examples", ""]
    for item in examples:
        lines.append(f"### id {item['id']}")
        lines.append("")
        lines.append(f"Simple: `{item['text_simple']}`")
        lines.append("")
        lines.append(f"Detok: `{item['text_detok']}`")
        lines.append("")
        for span in item["gold_person"]:
            lines.append(
                f"- `{span['substring']}` [{span['start']}:{span['end']}] tokens {span['token_start']}..{span['token_end']} orphan={span['orphan_i']}"
            )
        lines.append("")
    (REPORTS / "step1_data_alignment.md").write_text("\n".join(lines), encoding="utf-8")

    print(json.dumps({k: payload[k] for k in [
        "raw_sentences",
        "dedup_sentences",
        "duplicates_removed",
        "tokens",
        "tokens_with_uppercase",
        "b_counts",
        "i_counts",
        "orphan_i_counts",
        "merged_span_counts",
        "sentences_with_person",
        "simple_offset_mismatches",
        "detok_offset_mismatches",
        "split",
    ]}, indent=2))
    print(f"wrote {ARTIFACTS / 'step1_data_alignment.json'}")
    print(f"wrote {REPORTS / 'step1_data_alignment.md'}")


if __name__ == "__main__":
    main()
