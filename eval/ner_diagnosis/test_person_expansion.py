import unittest
from presidio_analyzer import RecognizerResult

from person_postprocessing import (
    expand_to_word_boundary,
    expand_adjacent_capitalized,
    find_context_candidates,
    postprocess_person_results,
    ALL_EXCLUDED_WORDS,
)
import main as api


class TestPersonExpansion(unittest.TestCase):
    """Unit tests for Rule A (word boundary & adjacent token expansion) and Rule B (context triggers)."""

    def test_rule_a1_pala_person_cut_midword_expansion(self):
        """Case 'Pala[PERSON]': span cut mid-word expands to complete word boundary."""
        text = "Virman Palastri menghadiri pertemuan dinas."
        # Simulate NER cutting 'Palastri' as 'Pala' (offset 7 to 11)
        s, e = expand_to_word_boundary(text, 7, 11)
        self.assertEqual(s, 7)
        self.assertEqual(e, 15)
        self.assertEqual(text[s:e], "Palastri")

    def test_rule_a1_prefix_cut_midword_expansion(self):
        """Span cut leaving word beginning (e.g. 'anto' from 'Susanto') expands leftward."""
        text = "Bapak Susanto hadir tepat waktu."
        # 'anto' is at 9:13
        s, e = expand_to_word_boundary(text, 9, 13)
        self.assertEqual(s, 6)
        self.assertEqual(e, 13)
        self.assertEqual(text[s:e], "Susanto")

    def test_rule_a1_hyphenated_and_apostrophe_names(self):
        """Hyphens and apostrophes inside names are preserved during boundary expansion."""
        text_hyphen = "Dokumen milik Siti Aminah-Dewi sudah lengkap."
        # Suppose 'Aminah' at 19:25 was detected
        s, e = expand_to_word_boundary(text_hyphen, 19, 25)
        self.assertEqual(text_hyphen[s:e], "Aminah-Dewi")

        text_apo = "Profesor O'Connor memberikan kuliah umum."
        # Suppose 'Connor' at 11:17 was detected
        s2, e2 = expand_to_word_boundary(text_apo, 11, 17)
        self.assertEqual(text_apo[s2:e2], "O'Connor")

    def test_rule_a1_postprocess_integration_merges_expanded_pala(self):
        """Full postprocessing merges 'Virman' and expanded 'Palastri' into one PERSON span."""
        text = "Virman Palastri menghadiri pertemuan dinas."
        # NER gives Virman (0:6) and partial Pala (7:11)
        results = [
            RecognizerResult("PERSON", 0, 6, 0.95),
            RecognizerResult("PERSON", 7, 11, 0.90),
        ]
        processed = postprocess_person_results(
            results,
            text,
            score_threshold=0.50,
            expand_word_boundary=True,
        )
        self.assertEqual(len(processed), 1)
        self.assertEqual(processed[0].start, 0)
        self.assertEqual(processed[0].end, 15)
        self.assertEqual(text[processed[0].start : processed[0].end], "Virman Palastri")

    def test_rule_a2_adjacent_capitalized_rightward_expansion(self):
        """Rule A2 expands rightward to adjacent capitalized token if PER prob >= tau_expand."""
        text = "Kemarin Budi Santoso menandatangani berkas."
        # 'Budi' is at 8:12, 'Santoso' is at 13:20
        token_per_map = [(13, 20, 0.05)]  # >= 0.02
        s, e = expand_adjacent_capitalized(text, 8, 12, tau_expand=0.02, token_per_map=token_per_map)
        self.assertEqual(s, 8)
        self.assertEqual(e, 20)
        self.assertEqual(text[s:e], "Budi Santoso")

    def test_rule_a2_adjacent_capitalized_below_threshold_no_expansion(self):
        """Rule A2 does NOT expand if adjacent token PER prob < tau_expand."""
        text = "Kemarin Budi Santoso menandatangani berkas."
        token_per_map = [(13, 20, 0.005)]  # < 0.02
        s, e = expand_adjacent_capitalized(text, 8, 12, tau_expand=0.02, token_per_map=token_per_map)
        self.assertEqual(s, 8)
        self.assertEqual(e, 12)

    def test_rule_a2_adjacent_no_expansion_on_excluded_words(self):
        """Rule A2 does NOT expand into common words, titles, or conjunctions even if capitalized."""
        text = "Kemarin Budi Dan rekannya hadir."
        # 'Dan' is capitalized but in ALL_EXCLUDED_WORDS
        token_per_map = [(13, 16, 0.20)]
        s, e = expand_adjacent_capitalized(text, 8, 12, tau_expand=0.02, token_per_map=token_per_map)
        self.assertEqual(s, 8)
        self.assertEqual(e, 12)

    def test_rule_a2_no_expansion_across_sentence_boundary(self):
        """Rule A2 leftward expansion stops at sentence start / punctuation."""
        text = "Selesai. Budi Santoso datang."
        # 'Santoso' at 14:21. 'Budi' at 9:13.
        # But if 'Santoso' tries to expand left to 'Budi', that is valid if not sentence start,
        # but 'Budi' cannot expand left to 'Selesai' because of period.
        token_per_map = [(0, 7, 0.30)]  # 'Selesai'
        s, e = expand_adjacent_capitalized(text, 9, 21, tau_expand=0.02, token_per_map=token_per_map)
        self.assertEqual(s, 9)

    def test_rule_b_context_triggers_detects_candidate(self):
        """Rule B identifies 1-3 capitalized tokens following triggers when PER prob >= tau_ctx."""
        text = "Penerima transfer atas nama Hendra Gunawan telah terverifikasi."
        # 'Penerima transfer atas nama ' ends at 28. 'Hendra Gunawan' is at 28:42.
        token_per_map = [(28, 34, 0.12), (35, 42, 0.15)]  # both >= 0.08
        candidates = find_context_candidates(
            text,
            existing_spans=[],
            tau_ctx=0.08,
            token_per_map=token_per_map,
        )
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0].start, 28)
        self.assertEqual(candidates[0].end, 42)
        self.assertEqual(text[candidates[0].start : candidates[0].end], "Hendra Gunawan")

    def test_rule_b_context_trigger_below_threshold_ignored(self):
        """Rule B ignores tokens following trigger if PER prob < tau_ctx."""
        text = "Penerima transfer atas nama Hendra Gunawan telah terverifikasi."
        token_per_map = [(28, 34, 0.03), (35, 42, 0.02)]  # < 0.08
        candidates = find_context_candidates(
            text,
            existing_spans=[],
            tau_ctx=0.08,
            token_per_map=token_per_map,
        )
        self.assertEqual(len(candidates), 0)

    def test_rule_b_context_trigger_abbreviation_an(self):
        """Rule B handles abbreviation 'a.n.' trigger."""
        text = "Kuitansi ini dibuat a.n. Rahmat Hidayat di kantor cabang."
        token_per_map = [(25, 31, 0.10), (32, 39, 0.10)]
        candidates = find_context_candidates(
            text,
            existing_spans=[],
            tau_ctx=0.08,
            token_per_map=token_per_map,
        )
        self.assertEqual(len(candidates), 1)
        self.assertEqual(text[candidates[0].start : candidates[0].end], "Rahmat Hidayat")

    def test_end_to_end_sanitize_with_expansion(self):
        """End-to-end call to sanitize_prompt with production settings."""
        resp = api.sanitize_prompt(api.PromptRequest(text="Halo, nama saya Hendra Gunawan. Email saya hendra@contoh.id."))
        self.assertIn("{{PERSON_1}}", resp.masked_text)
        self.assertIn("{{EMAIL_1}}", resp.masked_text)
        self.assertEqual(resp.placeholder_map.get("{{PERSON_1}}"), "Hendra Gunawan")
        self.assertEqual(resp.placeholder_map.get("{{EMAIL_1}}"), "hendra@contoh.id")

    def test_unambiguous_controls_produce_no_false_positive_person(self):
        """Unambiguous safe generic texts produce 0 false positive PERSON entities."""
        generic_texts = [
            "Hari ini cuaca sangat cerah dan menyenangkan untuk berolahraga di taman.",
            "Pemerintah kota mengumumkan jadwal perbaikan jalan raya mulai minggu depan.",
            "Harga kebutuhan pokok terpantau stabil menjelang akhir pekan.",
        ]
        for t in generic_texts:
            resp = api.sanitize_prompt(api.PromptRequest(text=t))
            person_ents = [e for e in resp.extracted_entities if e.entity_type == "PERSON"]
            self.assertEqual(person_ents, [], f"Unexpected PERSON in: {t}")


if __name__ == "__main__":
    unittest.main()
