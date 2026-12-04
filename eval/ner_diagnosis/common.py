from __future__ import annotations

import json
import math
import random
import re
import statistics
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
DIAG = ROOT / "eval" / "ner_diagnosis"
DATA_PATH = DIAG / "data" / "nerp_test_preprocess.txt"
ARTIFACTS = DIAG / "artifacts"
REPORTS = DIAG / "reports"

LABELS = ["PPL", "PLC", "IND", "EVT", "FNB"]
PERSON_LABELS = {"PPL", "PER", "PERSON"}
SEED = 42

NO_SPACE_BEFORE = set(".,;:!?%)]}")
NO_SPACE_AFTER = set("([{")


def parse_conll(path: Path = DATA_PATH) -> list[tuple[list[str], list[str]]]:
    sentences: list[tuple[list[str], list[str]]] = []
    tokens: list[str] = []
    tags: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            if tokens:
                sentences.append((tokens, tags))
                tokens, tags = [], []
            continue
        parts = line.split("\t")
        if len(parts) < 2:
            continue
        tokens.append(parts[0])
        tags.append(parts[1])
    if tokens:
        sentences.append((tokens, tags))
    return sentences


def detokenize(tokens: list[str]) -> tuple[str, list[tuple[int, int]]]:
    roles: list[str | None] = []
    quote_open = False
    for tok in tokens:
        if tok == '"':
            roles.append("open" if not quote_open else "close")
            quote_open = not quote_open
        else:
            roles.append(None)

    text = ""
    offsets: list[tuple[int, int]] = []
    for i, tok in enumerate(tokens):
        prev = tokens[i - 1] if i else None
        sep = " "
        if i == 0:
            sep = ""
        elif tok == '"':
            sep = "" if roles[i] == "close" else (" " if prev not in NO_SPACE_AFTER else "")
        elif prev == '"':
            sep = "" if roles[i - 1] == "open" else " "
        elif tok in NO_SPACE_BEFORE:
            sep = ""
        elif prev in NO_SPACE_AFTER:
            sep = ""
        elif tok == "'" or prev == "'":
            sep = ""
        elif tok == "-" or prev == "-":
            sep = ""
        start = len(text) + len(sep)
        text += sep + tok
        offsets.append((start, len(text)))
    return text, offsets


def token_offsets(tokens: list[str], mode: str = "simple") -> tuple[str, list[tuple[int, int]]]:
    if mode == "detok":
        return detokenize(tokens)
    text = " ".join(tokens)
    offsets: list[tuple[int, int]] = []
    cursor = 0
    for tok in tokens:
        start = cursor
        end = start + len(tok)
        offsets.append((start, end))
        cursor = end + 1
    return text, offsets


def extract_spans(
    tokens: list[str],
    tags: list[str],
    offsets: list[tuple[int, int]],
    text: str,
) -> list[dict[str, Any]]:
    spans: list[dict[str, Any]] = []
    for label in LABELS:
        current: dict[str, Any] | None = None

        def finalize(item: dict[str, Any]) -> None:
            ts = item["token_start"]
            te = item["token_end"]
            start = offsets[ts][0]
            end = offsets[te][1]
            spans.append(
                {
                    "label": label,
                    "entity_type": "PERSON" if label == "PPL" else label,
                    "token_start": ts,
                    "token_end": te,
                    "start": start,
                    "end": end,
                    "value": text[start:end],
                    "token_value": " ".join(tokens[ts : te + 1]),
                    "orphan_i": item["orphan_i"],
                }
            )

        for i, tag in enumerate(tags):
            if tag == f"B-{label}":
                if current is not None:
                    finalize(current)
                current = {"token_start": i, "token_end": i, "orphan_i": False}
            elif tag == f"I-{label}":
                if current is None:
                    current = {"token_start": i, "token_end": i, "orphan_i": True}
                else:
                    current["token_end"] = i
            elif current is not None:
                finalize(current)
                current = None
        if current is not None:
            finalize(current)
    spans.sort(key=lambda x: (x["start"], x["end"], x["label"]))
    return spans


def load_sentences(dedup: bool = True) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    raw = parse_conll()
    seen: dict[str, int] = {}
    duplicates: list[dict[str, Any]] = []
    sentences: list[dict[str, Any]] = []
    for source_index, (tokens, tags) in enumerate(raw):
        text_simple, off_simple = token_offsets(tokens, "simple")
        text_detok, off_detok = token_offsets(tokens, "detok")
        spans_simple = extract_spans(tokens, tags, off_simple, text_simple)
        spans_detok = extract_spans(tokens, tags, off_detok, text_detok)
        record = {
            "id": source_index,
            "source_index": source_index,
            "tokens": tokens,
            "tags": tags,
            "text_simple": text_simple,
            "text_detok": text_detok,
            "offsets_simple": off_simple,
            "offsets_detok": off_detok,
            "spans_simple": spans_simple,
            "spans_detok": spans_detok,
            "has_person": any(s["entity_type"] == "PERSON" for s in spans_simple),
        }
        if dedup:
            if text_simple in seen:
                duplicates.append(
                    {
                        "source_index": source_index,
                        "first_source_index": seen[text_simple],
                        "text": text_simple,
                    }
                )
                continue
            seen[text_simple] = source_index
        sentences.append(record)
    return sentences, duplicates


def stratified_split(
    sentences: list[dict[str, Any]], seed: int = SEED, test_size: float = 0.5
) -> tuple[list[int], list[int]]:
    rng = random.Random(seed)
    groups: dict[bool, list[dict[str, Any]]] = defaultdict(list)
    for sentence in sentences:
        groups[bool(sentence["has_person"])].append(sentence)
    dev_ids: list[int] = []
    test_ids: list[int] = []
    for key in sorted(groups):
        items = sorted(groups[key], key=lambda x: x["source_index"])
        rng.shuffle(items)
        n_dev = int(round(len(items) * (1 - test_size)))
        dev_ids.extend(x["source_index"] for x in items[:n_dev])
        test_ids.extend(x["source_index"] for x in items[n_dev:])
    return sorted(dev_ids), sorted(test_ids)


def save_split(dev_ids: list[int], test_ids: list[int], seed: int = SEED) -> Path:
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    payload = {
        "seed": seed,
        "dev_ids": dev_ids,
        "test_ids": test_ids,
        "counts": {"dev": len(dev_ids), "test": len(test_ids)},
    }
    path = ARTIFACTS / "split_dev_test.json"
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return path


def load_split() -> tuple[list[int], list[int]]:
    path = ARTIFACTS / "split_dev_test.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    return payload["dev_ids"], payload["test_ids"]


def overlap(a_start: int, a_end: int, b_start: int, b_end: int) -> int:
    return max(0, min(a_end, b_end) - max(a_start, b_start))


def normalize_value(value: str) -> str:
    return re.sub(r"[^0-9a-z]+", "", value.lower())


def partial_match(gold: dict[str, Any], pred: dict[str, Any]) -> bool:
    if pred["entity_type"] != "PERSON":
        return False
    if overlap(gold["start"], gold["end"], pred["start"], pred["end"]) > 0:
        return True
    a = normalize_value(gold["value"])
    b = normalize_value(pred["value"])
    return bool(a and b and (a in b or b in a))


def match_entities(
    gold_spans: list[dict[str, Any]],
    pred_spans: list[dict[str, Any]],
    mode: str = "strict",
) -> tuple[list[tuple[dict[str, Any], dict[str, Any]]], list[dict[str, Any]], list[dict[str, Any]]]:
    gold = [s for s in gold_spans if s["entity_type"] == "PERSON"]
    pred = [s for s in pred_spans if s["entity_type"] == "PERSON"]
    used = [False] * len(pred)
    matched: list[tuple[dict[str, Any], dict[str, Any]]] = []
    unmatched_gold: list[dict[str, Any]] = []

    for g in gold:
        candidates: list[tuple[float, int, int, dict[str, Any]]] = []
        for j, p in enumerate(pred):
            if used[j]:
                continue
            if mode == "strict":
                if g["start"] == p["start"] and g["end"] == p["end"]:
                    candidates.append((1.0, 0, j, p))
            elif partial_match(g, p):
                ov = overlap(g["start"], g["end"], p["start"], p["end"])
                length_penalty = -abs((g["end"] - g["start"]) - (p["end"] - p["start"]))
                candidates.append((ov, length_penalty, j, p))
        if candidates:
            candidates.sort(key=lambda x: (x[0], x[1], -x[3]["start"]), reverse=True)
            _, _, j, p = candidates[0]
            used[j] = True
            matched.append((g, p))
        else:
            unmatched_gold.append(g)

    unmatched_pred = [p for j, p in enumerate(pred) if not used[j]]
    return matched, unmatched_gold, unmatched_pred


def prf(tp: int, fp: int, fn: int) -> dict[str, float]:
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": precision,
        "recall": recall,
        "f1": f1,
    }


def bootstrap_ci(
    sentence_stats: list[dict[str, int]], n_boot: int = 1000, seed: int = SEED
) -> dict[str, dict[str, float]]:
    rng = np.random.default_rng(seed)
    n = len(sentence_stats)
    if n == 0:
        return {k: {"low": 0.0, "high": 0.0} for k in ["precision", "recall", "f1"]}
    tp = np.array([s["tp"] for s in sentence_stats], dtype=np.int64)
    fp = np.array([s["fp"] for s in sentence_stats], dtype=np.int64)
    fn = np.array([s["fn"] for s in sentence_stats], dtype=np.int64)
    values = {"precision": [], "recall": [], "f1": []}
    for _ in range(n_boot):
        idx = rng.integers(0, n, n)
        t = int(tp[idx].sum())
        f = int(fp[idx].sum())
        g = int(fn[idx].sum())
        p = t / (t + f) if t + f else 0.0
        r = t / (t + g) if t + g else 0.0
        values["precision"].append(p)
        values["recall"].append(r)
        values["f1"].append(2 * p * r / (p + r) if p + r else 0.0)
    return {
        key: {
            "low": float(np.percentile(vals, 2.5)),
            "high": float(np.percentile(vals, 97.5)),
        }
        for key, vals in values.items()
    }


def span_token_indices(span: dict[str, Any], offsets: list[tuple[int, int]]) -> set[int]:
    return {
        i
        for i, (start, end) in enumerate(offsets)
        if overlap(span["start"], span["end"], start, end) > 0
    }


def token_counts(
    gold_spans: list[dict[str, Any]],
    pred_spans: list[dict[str, Any]],
    offsets: list[tuple[int, int]],
) -> dict[str, int]:
    gold_tokens: set[int] = set()
    pred_tokens: set[int] = set()
    for span in gold_spans:
        if span["entity_type"] == "PERSON":
            gold_tokens |= span_token_indices(span, offsets)
    for span in pred_spans:
        if span["entity_type"] == "PERSON":
            pred_tokens |= span_token_indices(span, offsets)
    return {
        "tp": len(gold_tokens & pred_tokens),
        "fp": len(pred_tokens - gold_tokens),
        "fn": len(gold_tokens - pred_tokens),
    }


def analyze_text(
    analyzer: Any, text: str, language: str, threshold: float = 0.0
) -> list[dict[str, Any]]:
    results = analyzer.analyze(
        text=text,
        entities=None,
        language=language,
        score_threshold=threshold,
    )
    return [
        {
            "entity_type": r.entity_type,
            "start": r.start,
            "end": r.end,
            "score": float(r.score),
            "value": text[r.start : r.end],
        }
        for r in results
    ]


def build_analyzer(
    engine: str,
    aggregation_strategy: str = "simple",
    lang_code: str | None = None,
    model_name: str | None = None,
) -> tuple[Any, str]:
    from presidio_analyzer import AnalyzerEngine
    from presidio_analyzer.nlp_engine import NlpEngineProvider, TransformersNlpEngine
    from presidio_analyzer.nlp_engine.ner_model_configuration import (
        NerModelConfiguration,
    )

    specs: dict[str, dict[str, str]] = {
        "xx_ent_wiki_sm": {"kind": "spacy", "lang": "id", "model": "xx_ent_wiki_sm"},
        "en_core_web_lg": {"kind": "spacy", "lang": "en", "model": "en_core_web_lg"},
        "cahya_bert": {
            "kind": "transformers",
            "lang": "id",
            "spacy": "xx_ent_wiki_sm",
            "model": "cahya/bert-base-indonesian-NER",
        },
    }
    spec = dict(specs[engine])
    if lang_code:
        spec["lang"] = lang_code
    if model_name:
        spec["model"] = model_name
    lang = spec["lang"]

    if spec["kind"] == "spacy":
        config = {
            "nlp_engine_name": "spacy",
            "models": [{"lang_code": lang, "model_name": spec["model"]}],
        }
        nlp_engine = NlpEngineProvider(nlp_configuration=config).create_engine()
    else:
        models = [
            {
                "lang_code": lang,
                "model_name": {
                    "spacy": spec["spacy"],
                    "transformers": spec["model"],
                },
            }
        ]
        ner_config = NerModelConfiguration(
            aggregation_strategy=aggregation_strategy,
            model_to_presidio_entity_mapping={
                "PER": "PERSON",
                "PERSON": "PERSON",
                "LOC": "LOCATION",
                "GPE": "LOCATION",
                "ORG": "ORGANIZATION",
            },
        )
        nlp_engine = TransformersNlpEngine(
            models=models, ner_model_configuration=ner_config
        )
        nlp_engine.load()

    from presidio_analyzer.recognizer_registry.recognizers_loader_utils import RecognizerListLoader
    _orig_get_cls = RecognizerListLoader.get_existing_recognizer_cls
    def _safe_get_cls(recognizer_name: str):
        all_existing = RecognizerListLoader.get_all_existing_recognizers()
        for r in all_existing:
            if r.__name__ == recognizer_name and r.__module__.startswith("presidio_analyzer"):
                return r
        return _orig_get_cls(recognizer_name)
    RecognizerListLoader.get_existing_recognizer_cls = staticmethod(_safe_get_cls)

    analyzer = AnalyzerEngine(
        nlp_engine=nlp_engine,
        supported_languages=[lang],
        default_score_threshold=0.0,
    )
    return analyzer, lang


def timing_summary(values: list[float]) -> dict[str, float]:
    if not values:
        return {"median_ms": 0.0, "p95_ms": 0.0, "mean_ms": 0.0}
    return {
        "median_ms": statistics.median(values) * 1000,
        "p95_ms": float(np.percentile(values, 95)) * 1000,
        "mean_ms": statistics.mean(values) * 1000,
    }


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
