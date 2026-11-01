"""Synthetic postprocessor tests; no application import or model loading."""
from __future__ import annotations

import itertools
from pathlib import Path
import sys
import unittest

from presidio_analyzer import RecognizerResult

# Support both unittest discovery and direct execution from this directory.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from person_postprocessing import postprocess_person_results


def span(text, value, score=0.9, entity_type="PERSON", start=0):
    offset = text.index(value, start)
    return RecognizerResult(
        entity_type=entity_type, start=offset, end=offset + len(value), score=score
    )


def signature(results):
    return [(r.entity_type, r.start, r.end, r.score) for r in results]


class PersonPostprocessingTests(unittest.TestCase):
    def assertResults(self, actual, expected):
        self.assertEqual(signature(actual), signature(expected))

    def test_common_suffix_names_remain_unchanged(self):
        for name in ("Anisa Putri", "Andi Raja", "Sari Bulan"):
            with self.subTest(name=name):
                text = f"Saya bertemu {name} kemarin."
                original = span(text, name)
                self.assertResults(
                    postprocess_person_results([original], text, 0.5), [original]
                )

    def test_only_legal_organization_suffixes_are_trimmed(self):
        for suffix in ("pt", "cv", "tbk", "inc", "PT", "CV.", "Tbk", "Inc."):
            with self.subTest(suffix=suffix):
                text = f"Saya bertemu Andi {suffix} kemarin."
                original = span(text, f"Andi {suffix}", 0.83)
                self.assertResults(
                    postprocess_person_results([original], text, 0.5),
                    [span(text, "Andi", 0.83)],
                )

    def test_company_and_product_names_are_not_org_suffixes(self):
        for suffix in ("Google", "google", "Microsoft", "Apple", "OpenAI"):
            with self.subTest(suffix=suffix):
                text = f"Andi {suffix}"
                original = span(text, text)
                self.assertResults(
                    postprocess_person_results([original], text, 0.5), [original]
                )

    def test_legal_org_tokens_inside_a_name_are_not_removed(self):
        text = "Andi Inc Putri"
        original = span(text, text)
        self.assertResults(
            postprocess_person_results([original], text, 0.5), [original]
        )

    def test_exact_single_space_merges_with_minimum_score(self):
        text = "Nama: Andi Putri."
        for scores in ((0.91, 0.72), (0.72, 0.91)):
            with self.subTest(scores=scores):
                results = [span(text, "Andi", scores[0]), span(text, "Putri", scores[1])]
                self.assertResults(
                    postprocess_person_results(reversed(results), text, 0.5),
                    [span(text, "Andi Putri", 0.72)],
                )

    def test_each_person_must_pass_threshold_before_merge(self):
        text = "Andi Putri"
        for scores, surviving_name in (((0.49, 0.95), "Putri"),
                                       ((0.95, 0.49), "Andi")):
            with self.subTest(scores=scores):
                results = [span(text, "Andi", scores[0]), span(text, "Putri", scores[1])]
                self.assertResults(
                    postprocess_person_results(results, text, 0.5),
                    [span(text, surviving_name, 0.95)],
                )
        self.assertEqual(
            postprocess_person_results(
                [span(text, "Andi", 0.49), span(text, "Putri", 0.49)], text, 0.5
            ),
            [],
        )

    def test_threshold_is_inclusive_for_both_merge_candidates(self):
        text = "Andi Putri"
        self.assertResults(
            postprocess_person_results(
                [span(text, "Andi", 0.5), span(text, "Putri", 0.8)], text, 0.5
            ),
            [span(text, text, 0.5)],
        )

    def test_merge_can_be_disabled(self):
        text = "Andi Putri"
        results = [span(text, "Andi", 0.8), span(text, "Putri", 0.7)]
        self.assertResults(
            postprocess_person_results(results, text, 0.5, merge_adjacent=False),
            results,
        )

    def test_non_single_space_and_conjunction_gaps_do_not_merge(self):
        for gap in ("  ", "\n", "\r\n", "\t", ",", ", ", " dan ", " and ",
                    " atau ", " or ", " & "):
            with self.subTest(gap=repr(gap)):
                text = f"Andi{gap}Putri"
                results = [span(text, "Andi"), span(text, "Putri")]
                self.assertResults(
                    postprocess_person_results(results, text, 0.5), results
                )

    def test_conjunction_as_person_span_does_not_merge_with_neighbors(self):
        for conjunction in ("dan", "atau", "&", "and", "or", "DAN", "ATAU", "AND", "OR"):
            with self.subTest(conjunction=conjunction):
                text = f"Andi {conjunction} Putri"
                results = [span(text, "Andi"), span(text, conjunction), span(text, "Putri")]
                self.assertResults(
                    postprocess_person_results(results, text, 0.5), results
                )

    def test_punctuation_inside_span_boundary_prevents_merge(self):
        for left, right in (("Andi,", "Putri"), ("Andi", "(Putri)")):
            with self.subTest(left=left, right=right):
                text = f"{left} {right}"
                results = [span(text, left), span(text, right)]
                self.assertResults(
                    postprocess_person_results(results, text, 0.5), results
                )

    def test_nonperson_results_preserve_identity_offsets_score_and_metadata(self):
        text = "arti Jakarta, Google Inc., Andi Putri"
        location = span(text, "Jakarta", 0.01, "LOCATION")
        organization = span(text, "Google Inc.", 0.02, "ORGANIZATION")
        location.recognition_metadata = {"source": "synthetic-location"}
        organization.recognition_metadata = {"source": "synthetic-organization"}
        results = [span(text, "Putri", 0.7), organization,
                   span(text, "Andi", 0.8), location]
        actual = postprocess_person_results(results, text, 0.5)
        self.assertResults(actual, [location, organization, span(text, "Andi Putri", 0.7)])
        self.assertIs(actual[0], location)
        self.assertIs(actual[1], organization)
        self.assertEqual(actual[0].recognition_metadata, {"source": "synthetic-location"})
        self.assertEqual(actual[1].recognition_metadata, {"source": "synthetic-organization"})

    def test_lexical_filter_removes_only_governed_term_in_same_sentence(self):
        phrases = (
            "arti andi", "makna dari andi", "sinonim kata andi", "antonim andi",
            "definisi dari kata andi", "ejaan andi",
            "andi termasuk kata baku", "andi penting dalam bahasa Indonesia",
            "andi digunakan dalam bahasa Indonesia",
        )
        for phrase in phrases:
            with self.subTest(phrase=phrase):
                text = f"Budi membahas {phrase} bersama Sari."
                results = [span(text, "Budi"), span(text, "andi"), span(text, "Sari")]
                self.assertResults(
                    postprocess_person_results(results, text, 0.5),
                    [results[0], results[2]],
                )

    def test_bare_kata_name_attribution_is_preserved(self):
        for name in ("andi", "Andi"):
            for template in ("kata {}", '"Saya setuju," kata {}.'):
                with self.subTest(name=name, template=template):
                    text = template.format(name)
                    original = span(text, name)
                    self.assertResults(
                        postprocess_person_results([original], text, 0.5), [original]
                    )

    def test_explicit_lexical_kata_context_suppresses_only_governed_term(self):
        for phrase in ("arti kata andi", "dengan kata andi"):
            with self.subTest(phrase=phrase):
                text = f"Budi membahas {phrase} bersama Sari."
                results = [span(text, "Budi"), span(text, "andi"), span(text, "Sari")]
                self.assertResults(
                    postprocess_person_results(results, text, 0.5),
                    [results[0], results[2]],
                )

    def test_lexical_filter_uses_occurrence_offsets_not_term_value(self):
        text = "Andi membahas arti Andi bersama Andi."
        first = span(text, "Andi")
        governed = span(text, "Andi", start=first.end)
        last = span(text, "Andi", start=governed.end)
        self.assertResults(
            postprocess_person_results([last, governed, first], text, 0.5),
            [first, last],
        )

    def test_lexical_filter_can_be_disabled(self):
        text = "Budi membahas arti andi."
        results = [span(text, "Budi"), span(text, "andi")]
        self.assertResults(
            postprocess_person_results(results, text, 0.5, filter_lexical_mentions=False),
            results,
        )

    def test_lowercase_names_in_personal_contexts_are_not_blacklisted(self):
        for name in ("andi", "budi", "optimis", "raja", "putri", "bulan"):
            for template in ("Nama saya {}.", "Saya bertemu {} kemarin."):
                with self.subTest(name=name, template=template):
                    text = template.format(name)
                    original = span(text, name)
                    self.assertResults(
                        postprocess_person_results([original], text, 0.5), [original]
                    )

    def test_dedup_keeps_best_score_and_is_input_order_independent(self):
        text = "Andi, Putri"
        results = [span(text, "Andi", 0.6), span(text, "Andi", 0.95),
                   span(text, "Putri", 0.8), span(text, "Putri", 0.8)]
        expected = [span(text, "Andi", 0.95), span(text, "Putri", 0.8)]
        for permutation in itertools.permutations(results):
            with self.subTest(order=signature(permutation)):
                self.assertResults(
                    postprocess_person_results(iter(permutation), text, 0.5), expected
                )

    def test_dedup_after_trimming_happens_before_merging(self):
        text = "Pak Andi Putri"
        results = [span(text, "Pak Andi", 0.9), span(text, "Andi", 0.6),
                   span(text, "Putri", 0.8)]
        for permutation in itertools.permutations(results):
            with self.subTest(order=signature(permutation)):
                self.assertResults(
                    postprocess_person_results(permutation, text, 0.5),
                    [span(text, "Andi Putri", 0.8)],
                )

    def test_equal_offsets_of_different_entity_types_are_preserved_and_sorted(self):
        text = "Andi"
        person = span(text, text, 0.8)
        organization = span(text, text, 0.1, "ORGANIZATION")
        location = span(text, text, 0.2, "LOCATION")
        for permutation in itertools.permutations([person, organization, location]):
            self.assertResults(
                postprocess_person_results(permutation, text, 0.5),
                [location, organization, person],
            )

    def test_p2_honorifics_trimmed_from_names(self):
        titles = ('H.', 'Hj.', 'Kak', 'Mr.', 'Mrs.', 'Yth.', 'Sdr.', 'Dr.', 'Prof.')
        for title in titles:
            with self.subTest(title=title):
                text = f'Saya bertemu {title} Budi Santoso kemarin.'
                original = span(text, f'{title} Budi Santoso', 0.9)
                self.assertResults(
                    postprocess_person_results([original], text, 0.5),
                    [span(text, 'Budi Santoso', 0.9)],
                )

    def test_p2_trim_after_merge_strips_separate_title_span(self):
        text = 'Kepada Ibu Siti Aminah di tempat.'
        s_ibu = span(text, 'Ibu', 0.85)
        s_siti = span(text, 'Siti', 0.9)
        s_aminah = span(text, 'Aminah', 0.88)
        self.assertResults(
            postprocess_person_results([s_ibu, s_siti, s_aminah], text, 0.5),
            [span(text, 'Siti Aminah', 0.85)],
        )

    def test_p2_standalone_honorifics_and_pronouns_are_discarded(self):
        standalone_words = ('H.', 'Hj.', 'Kak', 'Mr.', 'Mrs.', 'Yth.', 'Sdr.', 'Dr.', 'Prof.',
                            'gw', 'gue', 'lu', 'dia', 'saya', 'kamu')
        for word in standalone_words:
            with self.subTest(word=word):
                text = f'Pemberitahuan kepada {word} di lokasi.'
                res = span(text, word, 0.9)
                self.assertEqual(
                    postprocess_person_results([res], text, 0.5),
                    [],
                )

    def test_empty_input(self):
        self.assertEqual(postprocess_person_results(iter(()), "", 0.5), [])


if __name__ == "__main__":
    unittest.main()
