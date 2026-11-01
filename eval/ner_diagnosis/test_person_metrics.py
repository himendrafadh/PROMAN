"""In-memory synthetic unit tests only; never open an evaluation dataset."""
from __future__ import annotations

import copy
import itertools
import unittest

import numpy as np

from person_metrics import evaluate, match_entities


def span(start, end, entity_type="PERSON", **extra):
    return {"start": start, "end": end, "entity_type": entity_type, **extra}


def record(text, gold=(), pred=(), **extra):
    return {"text": text, "gold_person": list(gold), "pred_all": list(pred), **extra}


class MatchingTests(unittest.TestCase):
    def test_same_value_at_different_positions_is_not_a_match(self):
        gold = span(0, 3, value="Ana")
        pred = span(4, 7, value="Ana")
        for mode in ("strict", "partial", "token_entity"):
            with self.subTest(mode=mode):
                self.assertEqual(match_entities([gold], [pred], mode, [(0, 3), (4, 7)]),
                                 ([], [gold], [pred]))

    def test_substring_elsewhere_and_touching_boundaries_do_not_match(self):
        for pred in (span(10, 13, value="Ana"), span(3, 6, value="Ana")):
            self.assertEqual(match_entities([span(0, 3, value="Ana")], [pred], "partial")[0], [])

    def test_strict_uses_offsets_not_values(self):
        gold, pred = span(0, 3, value="ignored"), span(0, 3, value="different")
        self.assertEqual(match_entities([gold], [pred])[0], [(gold, pred)])

    def test_partial_reassigns_to_maximize_cardinality(self):
        gold = [span(0, 6), span(6, 9)]
        pred = [span(0, 9), span(0, 2)]
        matched, missed, extra = match_entities(gold, pred, "partial")
        self.assertEqual(matched, [(gold[0], pred[1]), (gold[1], pred[0])])
        self.assertEqual((missed, extra), ([], []))
        for gs in itertools.permutations(gold):
            for ps in itertools.permutations(pred):
                self.assertEqual(len(match_entities(gs, ps, "partial")[0]), 2)

    def test_partial_cardinality_agrees_with_exhaustive_small_graphs(self):
        intervals = [(0, 2), (1, 4), (3, 5), (5, 7)]
        for gold_bounds in itertools.combinations(intervals, 3):
            for pred_bounds in itertools.combinations(intervals, 3):
                gold = [span(*bounds) for bounds in gold_bounds]
                pred = [span(*bounds) for bounds in pred_bounds]
                expected = max(sum(max(g[0], p[0]) < min(g[1], p[1])
                                   for g, p in zip(gold_bounds, permutation))
                               for permutation in itertools.permutations(pred_bounds))
                self.assertEqual(len(match_entities(gold, pred, "partial")[0]), expected)

    def test_duplicates_are_distinct_and_objects_are_preserved(self):
        gold = [span(0, 3), span(0, 3), span(5, 8)]
        pred = [span(0, 3), span(5, 8), span(5, 8)]
        for mode in ("strict", "partial", "token_entity"):
            matched, missed, extra = match_entities(gold, pred, mode, [(0, 3), (5, 8)])
            self.assertEqual(len(matched), 2)
            self.assertIs(matched[0][0], gold[0])
            self.assertIs(missed[0], gold[1])
            self.assertIs(extra[0], pred[2])

    def test_only_person_spans_are_matched(self):
        gold = [span(0, 3), span(4, 7, "LOCATION")]
        pred = [span(0, 3, "ORGANIZATION"), span(4, 7)]
        self.assertEqual(match_entities(gold, pred), ([], [gold[0]], [pred[1]]))

    def test_token_entity_requires_equal_nonempty_token_sets(self):
        offsets = [(0, 4), (5, 8)]
        gold, pred = span(0, 4), span(1, 3)
        self.assertEqual(match_entities([gold], [pred], "strict")[0], [])
        self.assertEqual(match_entities([gold], [pred], "token_entity", offsets)[0],
                         [(gold, pred)])
        self.assertEqual(match_entities([span(0, 8)], [pred], "token_entity", offsets)[0], [])
        self.assertEqual(match_entities([span(4, 5)], [span(4, 5)], "token_entity", offsets)[0], [])
        self.assertEqual(match_entities([gold], [pred], "token_entity", [])[0], [])

    def test_invalid_mode_and_missing_token_offsets(self):
        with self.assertRaises(ValueError):
            match_entities([], [], "token")
        with self.assertRaises(ValueError):
            match_entities([], [], "token_entity")


class EvaluationTests(unittest.TestCase):
    def test_token_membership_is_not_entity_matching(self):
        result = evaluate([record("Ana Budi", [span(0, 8)], [span(0, 3), span(4, 8)])])
        self.assertEqual([result["token"][k] for k in ("tp", "fp", "fn")], [2, 0, 0])
        self.assertEqual([result["token_entity"][k] for k in ("tp", "fp", "fn")], [0, 2, 1])
        self.assertEqual([result["partial"][k] for k in ("tp", "fp", "fn")], [1, 1, 0])
        self.assertEqual([result["strict"][k] for k in ("tp", "fp", "fn")], [0, 2, 1])
        self.assertEqual(result["fragment_leakage"]["leaked"], 0)

    def test_micro_counts_not_mean_of_prompt_scores(self):
        result = evaluate([record("Ana", [span(0, 3)], [span(0, 3)]),
                           record("Budi Eka", [span(0, 4), span(5, 8)], [])])
        for mode in ("strict", "partial", "token", "token_entity"):
            self.assertEqual([result[mode][k] for k in ("tp", "fp", "fn")], [1, 0, 2])
            self.assertEqual(result[mode]["precision"], 1.0)
            self.assertEqual(result[mode]["recall"], 1 / 3)
            self.assertEqual(result[mode]["f1"], 0.5)

    def test_unicode_word_and_punctuation_tokens(self):
        result = evaluate([record("Éva, 李小龙!", [span(0, 3), span(5, 8)],
                                  [span(0, 4), span(5, 8)])])
        self.assertEqual([result["token"][k] for k in ("tp", "fp", "fn")], [2, 1, 0])

    def test_supplied_offsets_override_default_tokenization(self):
        item = record("Ana-Budi", [span(0, 8)], [span(0, 3)], offsets=[[0, 8]])
        result = evaluate([item])
        self.assertEqual(result["token"]["f1"], 1.0)
        self.assertEqual(result["token_entity"]["f1"], 1.0)
        self.assertEqual(result["strict"]["f1"], 0.0)
        # Supplied membership tokens do not redefine lexical leakage tokens.
        self.assertEqual(result["fragment_leakage"]["leaked"], 1)
        item["offsets"] = []
        result = evaluate([item])
        self.assertEqual([result["token"][k] for k in ("tp", "fp", "fn")], [0, 0, 0])
        self.assertEqual(result["token_entity"]["tp"], 0)

    def test_token_membership_deduplicates_overlapping_entities(self):
        result = evaluate([record("Ana", [span(0, 3), span(0, 3)],
                                  [span(0, 3), span(1, 3)])])
        self.assertEqual(result["token"]["tp"], 1)
        self.assertEqual(result["token_entity"]["tp"], 2)

    def test_all_type_union_coverage_including_adjacent_and_overlapping_spans(self):
        for predictions in ([span(0, 2), span(2, 4, "LOCATION")],
                            [span(0, 3), span(2, 4, "ORGANIZATION")]):
            result = evaluate([record("Budi", [span(0, 4)], predictions)])
            self.assertEqual(result["fragment_leakage"]["leaked"], 0)
            self.assertEqual(result["fragment_leakage_person_only"]["leaked"], 1)

    def test_partially_uncovered_token_and_union_gap_leak(self):
        for predictions in ([span(0, 3)], [span(0, 2), span(3, 4)]):
            result = evaluate([record("Budi", [span(0, 4)], predictions)])
            self.assertEqual(result["fragment_leakage"]["leaked"], 1)
            self.assertEqual(result["fragment_leakage"]["rate"], 1.0)

    def test_three_unicode_letters_not_three_characters(self):
        for text, expected in (("Li", 0), ("A12", 0), ("Éva", 1), ("李小龙", 1),
                               ("a_b", 0), ("a_b_c", 1), ("12345", 0), ("李小", 0)):
            with self.subTest(text=text):
                result = evaluate([record(text, [span(0, len(text))])], n_boot=10)
                self.assertEqual(result["fragment_leakage"]["total"], 1)
                self.assertEqual(result["fragment_leakage"]["leaked"], expected)

    def test_fully_missed_entities_count_once_each(self):
        result = evaluate([record("Ana Budi Eka", [span(0, 8), span(9, 12)])])
        self.assertEqual(result["fragment_leakage"]["leaked"], 2)
        self.assertEqual(result["fragment_leakage"]["total"], 2)

    def test_titles_and_punctuation_outside_gold_and_inside_punctuation(self):
        result = evaluate([record("Prof. Ana!", [span(6, 9)], [span(6, 9)])])
        self.assertEqual(result["fragment_leakage"]["leaked"], 0)
        result = evaluate([record("Ana!", [span(0, 4)], [span(0, 3)])])
        self.assertEqual(result["fragment_leakage"]["leaked"], 0)

    def test_k4_all_types_and_disjoint_categories_use_actual_predictions(self):
        records = [record("Ana", pred=pred, control=True, masked_text="Ana",
                          pred_person=[], raw_all=[span(0, 3)])
                   for pred in ([], [span(0, 3)], [span(0, 3, "LOCATION")],
                                [span(0, 3), span(0, 3, "ORGANIZATION")])]
        records.append(record("Ana", pred=[span(0, 3)], control=False))
        result = evaluate(records)["k4"]
        self.assertEqual(result, {"control_total": 4, "person": 2, "total": 3,
                                  "other_only": 1, "both": 1,
                                  "person_rate": 0.5, "total_rate": 0.75})
        self.assertEqual(result["total"], result["person"] - result["both"]
                         + result["other_only"] + result["both"])

    def test_timing_is_already_milliseconds_and_ignores_missing(self):
        result = evaluate([record("", latency_ms=10), record("", latency_ms=30),
                           record("", latency_ms=None), record("")])
        self.assertEqual(result["timing"], {"median_ms": 20.0, "p95_ms": 29.0})

    def test_bootstrap_is_deterministic_prompt_cluster_percentile(self):
        records = [record("Ana Budi", [span(0, 3), span(4, 8)], [span(0, 3), span(4, 8)]),
                   record("Eka", [span(0, 3)]),
                   record("Dian", pred=[span(0, 4)])]
        saved = copy.deepcopy(records)
        result = evaluate(records)
        self.assertEqual(result, evaluate(iter(records)))
        self.assertEqual(records, saved)
        rng = np.random.default_rng(42)
        counts = np.array([[2, 0, 0], [0, 0, 1], [0, 1, 0]])
        leaks = np.array([[0, 2], [1, 1], [0, 0]])
        expected = {"precision": [], "recall": [], "f1": [], "leakage": []}
        for _ in range(1000):
            idx = rng.integers(0, 3, 3)
            tp, fp, fn = counts[idx].sum(axis=0)
            expected["precision"].append(tp / (tp + fp) if tp + fp else 0.0)
            expected["recall"].append(tp / (tp + fn) if tp + fn else 0.0)
            expected["f1"].append(2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else 0.0)
            leaked, total = leaks[idx].sum(axis=0)
            expected["leakage"].append(leaked / total if total else 0.0)
        for mode in ("strict", "partial", "token", "token_entity"):
            for metric in ("precision", "recall", "f1"):
                low, high = np.percentile(expected[metric], [2.5, 97.5])
                self.assertEqual(result[mode]["bootstrap_95"][metric],
                                 {"low": low, "high": high})
        low, high = np.percentile(expected["leakage"], [2.5, 97.5])
        for name in ("fragment_leakage", "fragment_leakage_person_only"):
            self.assertEqual(result[name]["bootstrap_95"], {"low": low, "high": high})

    def test_single_prompt_confidence_intervals_are_point_values(self):
        result = evaluate([record("Ana Budi", [span(0, 8)], [span(0, 3)])], n_boot=31)
        for mode in ("strict", "partial", "token", "token_entity"):
            for metric in ("precision", "recall", "f1"):
                value = result[mode][metric]
                self.assertEqual(result[mode]["bootstrap_95"][metric],
                                 {"low": value, "high": value})
        self.assertEqual(result["fragment_leakage"]["bootstrap_95"], {"low": 1.0, "high": 1.0})

    def test_empty_input_and_empty_prompt_are_zero(self):
        for records in ([], [record("")]):
            result = evaluate(records)
            for mode in ("strict", "partial", "token", "token_entity"):
                for metric in ("tp", "fp", "fn", "precision", "recall", "f1"):
                    self.assertEqual(result[mode][metric], 0)
                for ci in result[mode]["bootstrap_95"].values():
                    self.assertEqual(ci, {"low": 0.0, "high": 0.0})
            self.assertEqual(result["fragment_leakage"]["rate"], 0.0)
            self.assertEqual(result["fragment_leakage"]["bootstrap_95"], {"low": 0.0, "high": 0.0})
            self.assertEqual(result["k4"]["total_rate"], 0.0)
            self.assertEqual(result["timing"], {"median_ms": 0.0, "p95_ms": 0.0})

    def test_untyped_spans_are_person(self):
        result = evaluate([record("Ana", [{"start": 0, "end": 3}], [{"start": 0, "end": 3}])])
        self.assertEqual(result["strict"]["tp"], 1)

    def test_invalid_bootstrap_counts(self):
        for count in (0, -1, 1.5, True):
            with self.assertRaises(ValueError):
                evaluate([], n_boot=count)

    def test_invalid_spans_offsets_and_latencies(self):
        for bad in (span(-1, 2), span(0, 4), span(1, 1), span(0.5, 2)):
            with self.assertRaises(ValueError):
                evaluate([record("Ana", [bad])])
        with self.assertRaises(ValueError):
            evaluate([record("Ana", offsets=[(0, 4)])])
        for latency in (-1, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                evaluate([record("", latency_ms=latency)])


if __name__ == "__main__":
    unittest.main()
