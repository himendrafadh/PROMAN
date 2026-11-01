import unittest
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "eval/ner_diagnosis")]

from prompt_segmentation import (
    split_sentences_preserving_spans,
    create_overlapping_segments,
    deduplicate_overlapping_results,
)
from presidio_analyzer import RecognizerResult


class PromptSegmentationTests(unittest.TestCase):
    def test_empty_string(self):
        self.assertEqual(split_sentences_preserving_spans(""), [])
        self.assertEqual(create_overlapping_segments(""), [(0, 0, "")])

    def test_short_text_single_segment(self):
        text = "Halo, nama saya Budi Santoso."
        segs = create_overlapping_segments(text, max_segment_size=500)
        self.assertEqual(len(segs), 1)
        self.assertEqual(segs[0], (0, len(text), text))

    def test_split_sentences_preserves_exact_spans(self):
        text = "Kalimat pertama. Kalimat kedua? Kalimat ketiga!\nKalimat keempat."
        sentences = split_sentences_preserving_spans(text)
        self.assertGreaterEqual(len(sentences), 4)
        for start, end, s_text in sentences:
            self.assertEqual(text[start:end], s_text)
            self.assertGreater(len(s_text), 0)

    def test_overlapping_segments_coverage_and_overlap(self):
        sentences = [
            f"Ini adalah kalimat ke-{i} yang memuat informasi detail nomor {i}."
            for i in range(15)
        ]
        text = " ".join(sentences)
        segs = create_overlapping_segments(text, max_segment_size=300)
        
        self.assertGreater(len(segs), 1)
        # Every segment must slice text correctly
        for start, end, seg_txt in segs:
            self.assertEqual(text[start:end], seg_txt)
            self.assertLessEqual(len(seg_txt), 350)  # within max_segment_size tolerance
            
        # First segment starts at 0
        self.assertEqual(segs[0][0], 0)
        # Last segment ends at len(text)
        self.assertEqual(segs[-1][1], len(text))
        
        # Verify 1-sentence overlap: adjacent segments overlap
        for k in range(len(segs) - 1):
            curr_end = segs[k][1]
            next_start = segs[k + 1][0]
            self.assertLess(next_start, curr_end)

    def test_deduplicate_exact_and_overlapping_spans(self):
        results = [
            RecognizerResult("PERSON", 10, 25, 0.95),
            RecognizerResult("PERSON", 10, 25, 0.80),  # exact duplicate with lower score
            RecognizerResult("PERSON", 20, 30, 0.90),  # overlapping span
            RecognizerResult("ID_NIK", 50, 66, 0.85),  # non-person
        ]
        dedup = deduplicate_overlapping_results(results)
        self.assertEqual(len(dedup), 2)
        # First should be merged PERSON span covering 10..30 with score 0.95
        self.assertEqual(dedup[0].entity_type, "PERSON")
        self.assertEqual(dedup[0].start, 10)
        self.assertEqual(dedup[0].end, 30)
        self.assertEqual(dedup[0].score, 0.95)
        # Second should be ID_NIK
        self.assertEqual(dedup[1].entity_type, "ID_NIK")
        self.assertEqual(dedup[1].start, 50)
        self.assertEqual(dedup[1].end, 66)


if __name__ == "__main__":
    unittest.main()
