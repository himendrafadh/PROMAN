"""Unit tests for typed, numbered, consistent placeholder anonymization and round-trip restoration."""
from __future__ import annotations

import unittest
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import main as api


class TestPlaceholderFormat(unittest.TestCase):
    def test_numbered_per_type_and_consistency(self):
        """Verify that distinct entities receive different numbers, while identical values receive the same number."""
        text = "Budi Santoso bertemu dengan Siti Aminah. Kemudian Budi Santoso menyapa Hendra Gunawan."
        resp = api.sanitize_prompt(api.PromptRequest(text=text))

        self.assertIn("{{PERSON_1}}", resp.masked_text)
        self.assertIn("{{PERSON_2}}", resp.masked_text)
        self.assertIn("{{PERSON_3}}", resp.masked_text)
        # Budi Santoso appears twice -> must have two occurrences of {{PERSON_1}}
        self.assertEqual(resp.masked_text.count("{{PERSON_1}}"), 2)
        # Siti Aminah and Hendra Gunawan appear once each
        self.assertEqual(resp.masked_text.count("{{PERSON_2}}"), 1)
        self.assertEqual(resp.masked_text.count("{{PERSON_3}}"), 1)

    def test_case_insensitive_consistency(self):
        """Verify that casing variations map to the same placeholder."""
        text = "Dewi Lestari mengirim berkas ke dewi lestari dan DEWI LESTARI."
        resp = api.sanitize_prompt(api.PromptRequest(text=text))

        self.assertIn("{{PERSON_1}}", resp.masked_text)
        self.assertEqual(resp.masked_text.count("{{PERSON_1}}"), 3)
        self.assertNotIn("{{PERSON_2}}", resp.masked_text)

    def test_multi_type_numbering_and_mapping(self):
        """Verify multi-type numbering (PERSON, EMAIL, NIK) and mapping presence."""
        text = (
            "Halo, saya Budi Santoso. Rekan saya Siti Aminah. "
            "Email budi@contoh.id, email siti@contoh.id, NIK 3273010101900001. "
            "Budi Santoso akan bertemu Siti Aminah."
        )
        resp = api.sanitize_prompt(api.PromptRequest(text=text))

        # Check masked text format
        self.assertIn("{{PERSON_1}}", resp.masked_text)
        self.assertIn("{{PERSON_2}}", resp.masked_text)
        self.assertIn("{{EMAIL_1}}", resp.masked_text)
        self.assertIn("{{EMAIL_2}}", resp.masked_text)
        self.assertIn("{{NIK_1}}", resp.masked_text)

        # Check mapping dictionary
        self.assertIsInstance(resp.placeholder_map, dict)
        self.assertIsInstance(resp.mapping, dict)
        self.assertEqual(resp.placeholder_map, resp.mapping)

        self.assertEqual(resp.mapping.get("{{PERSON_1}}"), "Budi Santoso")
        self.assertEqual(resp.mapping.get("{{PERSON_2}}"), "Siti Aminah")
        self.assertEqual(resp.mapping.get("{{EMAIL_1}}"), "budi@contoh.id")
        self.assertEqual(resp.mapping.get("{{EMAIL_2}}"), "siti@contoh.id")
        self.assertEqual(resp.mapping.get("{{NIK_1}}"), "3273010101900001")

    def test_round_trip_exact_restoration(self):
        """Verify round-trip restoration replaces placeholders back to original text exactly."""
        text = (
            "Halo, saya Budi Santoso. Rekan saya Siti Aminah. "
            "Email budi@contoh.id, email siti@contoh.id, NIK 3273010101900001. "
            "Budi Santoso akan bertemu Siti Aminah."
        )
        resp = api.sanitize_prompt(api.PromptRequest(text=text))

        restored = resp.masked_text
        # Sort by placeholder length descending to prevent prefix collision
        for ph in sorted(resp.mapping.keys(), key=len, reverse=True):
            restored = restored.replace(ph, resp.mapping[ph])

        self.assertEqual(restored, text, "Round-trip restored text does not match original text!")

    def test_round_trip_on_long_prompt(self):
        """Verify round-trip restoration on a segmented long prompt with multiple names."""
        body = (
            "Sdr Budi Santoso telah memeriksa dokumen bersama Sdri Siti Aminah. "
            "Hubungi kontak kami di admin@lembaga.org atau telepon kantor pusat. "
        ) * 10
        resp = api.sanitize_prompt(api.PromptRequest(text=body))

        restored = resp.masked_text
        for ph in sorted(resp.mapping.keys(), key=len, reverse=True):
            restored = restored.replace(ph, resp.mapping[ph])

        self.assertEqual(restored, body, "Round-trip failed on segmented prompt!")


if __name__ == "__main__":
    unittest.main()
