"""Offline, offset-based PERSON metrics; no models, datasets, or file I/O.

Records contain text, gold_person and pred_all, with optional control (default
False), latency_ms and offsets (token [start, end] pairs). Spans are mappings
with half-open Python character offsets start/end and entity_type; an omitted
entity_type means PERSON. Only PERSON spans enter detection metrics. pred_all
must already contain only accepted masking/privacy types, as selected by the
caller: this module neither guesses an allowlist nor applies score thresholds.

strict matches exact character boundaries. partial matches positive character
overlap, never values/substrings at other positions. Both use one-to-one maximum
cardinality bipartite matching. token is MICRO TOKEN MEMBERSHIP, not an entity
metric: union the token indices intersected by PERSON spans on each side.
token_entity instead matches entities one-to-one when their nonempty sets of
intersected token indices are exactly equal. Tokens use supplied offsets when
present (even an empty list), otherwise Unicode regex words/punctuation
(``\\w+|[^\\w\\s]``). Whitespace is not a default token.

fragment_leakage counts gold entities with at least one lexical token containing
>=3 Unicode letters and at least one character of that token outside the UNION
of pred_all spans. Lexical tokens are taken from the gold substring, independently
of supplied evaluation token offsets; punctuation and titles outside gold do not
count. A partly covered token or a fully missed eligible entity leaks. total is
all gold PERSON entities, including those with no eligible tokens (which cannot
leak). fragment_leakage_person_only applies the same rule to PERSON coverage.

K4 counts control prompts, not spans: person includes PERSON-only and both-type
prompts; total includes any pred_all; other_only excludes PERSON; both requires
PERSON and another type. Thus person - both, other_only, both are disjoint and
sum to total. Rates divide by control_total. No masked-text heuristic is used.

All detection P/R/F1 and leakage rates have percentile 95% intervals (low/high),
resampling whole records/prompts with replacement, seed 42, n_boot=1000 by default.
Counts are micro-aggregated anew in every replicate; entities/tokens are never
sampled independently. Zero denominators and empty-input CIs are zero. Timing
uses only supplied non-None latencies, already in milliseconds; absent timing
is zero. Percentiles use NumPy's default linear interpolation.
"""
from __future__ import annotations

import re
from collections import deque
from numbers import Integral
from typing import Any, Iterable, Mapping, Sequence

import numpy as np

Span = Mapping[str, Any]
_WORD_PUNCT = re.compile(r"\w+|[^\w\s]", re.UNICODE)
_MODES = ("strict", "partial", "token_entity")
_METRICS = ("strict", "partial", "token", "token_entity")


def _is_person(span: Span) -> bool:
    return span.get("entity_type", "PERSON") == "PERSON"


def _validate_pair(start: int, end: int, length: int | None = None) -> None:
    if (not isinstance(start, Integral) or not isinstance(end, Integral)
            or not 0 <= start < end or (length is not None and end > length)):
        raise ValueError("Offsets must be integer half-open spans within the text")


def _overlaps(a: Sequence[int], b: Sequence[int]) -> bool:
    return max(a[0], b[0]) < min(a[1], b[1])


def _token_indices(span: Span, offsets: Sequence[Sequence[int]]) -> frozenset[int]:
    bounds = (span["start"], span["end"])
    return frozenset(i for i, pair in enumerate(offsets) if _overlaps(bounds, pair))


def match_entities(
    gold: Iterable[Span], pred: Iterable[Span], mode: str = "strict",
    offsets: Sequence[Sequence[int]] | None = None,
) -> tuple[list[tuple[Span, Span]], list[Span], list[Span]]:
    """Return original PERSON objects, preserving input order within each result.

    Duplicate spans remain distinct entities. token_entity requires explicit
    offsets because this function has no text from which to derive tokens.
    """
    if mode not in _MODES:
        raise ValueError(f"Unknown entity matching mode: {mode}")
    if mode == "token_entity" and offsets is None:
        raise ValueError("token_entity requires token offsets")
    gold = [s for s in gold if _is_person(s)]
    pred = [s for s in pred if _is_person(s)]
    for span in gold + pred:
        _validate_pair(span["start"], span["end"])
    if offsets is not None:
        for start, end in offsets:
            _validate_pair(start, end)

    gold_keys = ([_token_indices(s, offsets) for s in gold]
                 if mode == "token_entity" else [(s["start"], s["end"]) for s in gold])
    pred_keys = ([_token_indices(s, offsets) for s in pred]
                 if mode == "token_entity" else [(s["start"], s["end"]) for s in pred])
    edges = []
    for g in gold_keys:
        edges.append([j for j, p in enumerate(pred_keys)
                      if (_overlaps(g, p) if mode == "partial" else bool(g) and g == p)])

    # Augmenting paths can reassign earlier matches; a greedy overlap choice
    # can otherwise reduce cardinality. Iteration avoids recursion depth limits.
    gold_match = [-1] * len(gold)
    pred_match = [-1] * len(pred)
    for root in range(len(gold)):
        queue = deque([root])
        seen_gold = {root}
        parent_pred: dict[int, int] = {}
        free = -1
        while queue and free == -1:
            i = queue.popleft()
            for j in edges[i]:
                if j in parent_pred:
                    continue
                parent_pred[j] = i
                owner = pred_match[j]
                if owner == -1:
                    free = j
                    break
                if owner not in seen_gold:
                    seen_gold.add(owner)
                    queue.append(owner)
        while free != -1:
            i = parent_pred[free]
            previous = gold_match[i]
            gold_match[i] = free
            pred_match[free] = i
            free = previous

    return (
        [(g, pred[gold_match[i]]) for i, g in enumerate(gold) if gold_match[i] != -1],
        [g for i, g in enumerate(gold) if gold_match[i] == -1],
        [p for j, p in enumerate(pred) if pred_match[j] == -1],
    )


def _union(spans: Iterable[Span]) -> list[tuple[int, int]]:
    merged: list[tuple[int, int]] = []
    for start, end in sorted((s["start"], s["end"]) for s in spans):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return merged


def _leaked(text: str, gold: Sequence[Span], predictions: Sequence[Span]) -> int:
    coverage = _union(predictions)
    leaked = 0
    for span in gold:
        for token in _WORD_PUNCT.finditer(text[span["start"]:span["end"]]):
            if sum(char.isalpha() for char in token.group()) < 3:
                continue
            start, end = span["start"] + token.start(), span["start"] + token.end()
            if not any(left <= start and end <= right for left, right in coverage):
                leaked += 1
                break
    return leaked


def _prf(counts: np.ndarray) -> np.ndarray:
    tp, fp, fn = np.moveaxis(np.asarray(counts, dtype=float), -1, 0)
    denominators = np.stack((tp + fp, tp + fn, 2 * tp + fp + fn), axis=-1)
    numerators = np.stack((tp, tp, 2 * tp), axis=-1)
    return np.divide(numerators, denominators, out=np.zeros_like(numerators),
                     where=denominators != 0)


def _interval(values: np.ndarray) -> dict[str, float]:
    low, high = np.percentile(values, [2.5, 97.5])
    return {"low": float(low), "high": float(high)}


def evaluate(records: Iterable[Mapping[str, Any]], n_boot: int = 1000) -> dict[str, Any]:
    """Evaluate in-memory prompts without mutating inputs or reading any data."""
    if not isinstance(n_boot, Integral) or isinstance(n_boot, bool) or n_boot <= 0:
        raise ValueError("n_boot must be a positive integer")
    records = list(records)
    # Four detection triples, then (leaked, total) for each coverage definition.
    rows = np.zeros((len(records), 16), dtype=np.int64)
    k4 = dict(control_total=0, person=0, total=0, other_only=0, both=0)
    latencies = []
    for i, record in enumerate(records):
        text = record["text"]
        gold = [s for s in record["gold_person"] if _is_person(s)]
        pred_all = list(record["pred_all"])
        pred_person = [s for s in pred_all if _is_person(s)]
        for span in gold + pred_all:
            _validate_pair(span["start"], span["end"], len(text))
        offsets = record.get("offsets")
        if offsets is None:
            offsets = [m.span() for m in _WORD_PUNCT.finditer(text)]
        else:
            offsets = list(offsets)
        for start, end in offsets:
            _validate_pair(start, end, len(text))

        for j, mode in enumerate(_METRICS):
            if mode == "token":
                g = set().union(*(_token_indices(s, offsets) for s in gold))
                p = set().union(*(_token_indices(s, offsets) for s in pred_person))
                counts = (len(g & p), len(p - g), len(g - p))
            else:
                matched, missed, extra = match_entities(gold, pred_person, mode, offsets)
                counts = (len(matched), len(extra), len(missed))
            rows[i, 3 * j:3 * j + 3] = counts
        rows[i, 12:] = (_leaked(text, gold, pred_all), len(gold),
                        _leaked(text, gold, pred_person), len(gold))

        if record.get("control", False):
            person = bool(pred_person)
            other = any(not _is_person(s) for s in pred_all)
            k4["control_total"] += 1
            k4["person"] += int(person)
            k4["total"] += int(bool(pred_all))
            k4["other_only"] += int(other and not person)
            k4["both"] += int(person and other)
        latency = record.get("latency_ms")
        if latency is not None:
            latency = float(latency)
            if not np.isfinite(latency) or latency < 0:
                raise ValueError("latency_ms must be finite and nonnegative")
            latencies.append(latency)

    totals = rows.sum(axis=0)
    samples = np.zeros((n_boot, 16), dtype=np.int64)
    if records:
        rng = np.random.default_rng(42)
        for b in range(n_boot):
            indices = rng.integers(0, len(records), len(records))
            samples[b] = rows[indices].sum(axis=0)
    result: dict[str, Any] = {}
    for j, mode in enumerate(_METRICS):
        counts = totals[3 * j:3 * j + 3]
        scores = _prf(counts)
        boot = _prf(samples[:, 3 * j:3 * j + 3])
        result[mode] = {**dict(zip(("tp", "fp", "fn"), map(int, counts))),
                        **dict(zip(("precision", "recall", "f1"), map(float, scores))),
                        "bootstrap_95": {name: _interval(boot[:, k])
                                         for k, name in enumerate(("precision", "recall", "f1"))}}
    for name, j in (("fragment_leakage", 12), ("fragment_leakage_person_only", 14)):
        leaked, total = map(int, totals[j:j + 2])
        rates = np.divide(samples[:, j], samples[:, j + 1],
                          out=np.zeros(n_boot), where=samples[:, j + 1] != 0)
        result[name] = {"leaked": leaked, "total": total,
                        "rate": leaked / total if total else 0.0,
                        "bootstrap_95": _interval(rates)}
    controls = k4["control_total"]
    result["k4"] = {**k4, "person_rate": k4["person"] / controls if controls else 0.0,
                    "total_rate": k4["total"] / controls if controls else 0.0}
    result["timing"] = {"median_ms": float(np.median(latencies)) if latencies else 0.0,
                        "p95_ms": float(np.percentile(latencies, 95)) if latencies else 0.0}
    return result
