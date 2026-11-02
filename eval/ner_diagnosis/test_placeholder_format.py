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

    def test_partial_overlap_union_person_address_and_phone_nik(self):
        """Requirement 2(a): Verify that partially overlapping spans (PERSON/ADDRESS, PHONE/NIK)
        are union-merged so zero characters of detected entities remain in masked_text."""
        from presidio_analyzer import RecognizerResult

        # Case 1: Partial overlap PERSON and ADDRESS
        text_addr = "Kirim surat ke Jalan Budi Santoso No 10 Bandung."
        # PERSON covers "Budi Santoso" (15..27)
        # ID_ADDRESS covers "Jalan Budi" (21..31 is "Budi Santoso", 15..25 is "Jalan Budi")
        # Let's specify exact indices:
        # text: Kirim surat ke Jalan Budi Santoso No 10 Bandung.
        # "Jalan Budi": 15..25
        # "Budi Santoso": 21..33
        # Overlap: 21..25 ("Budi")
        cands_addr = [
            RecognizerResult("ID_ADDRESS", 15, 25, 0.80),
            RecognizerResult("PERSON", 21, 33, 0.90),
        ]
        masked_addr, map_addr = api.anonymize_text_with_numbered_placeholders(text_addr, cands_addr)
        # Ensure neither "Jalan", "Budi", nor "Santoso" remains in masked_text
        self.assertNotIn("Jalan Budi", masked_addr)
        self.assertNotIn("Budi Santoso", masked_addr)
        self.assertNotIn("Santoso", masked_addr)
        self.assertIn("{{PERSON_1}}", masked_addr)
        # Round-trip exact check
        self.assertEqual(masked_addr.replace("{{PERSON_1}}", map_addr["{{PERSON_1}}"]), text_addr)

        # Case 2: Partial overlap PHONE and NIK
        text_phone = "Nomor pendaftaran 0812345678901234 tercatat di pusat."
        # PHONE covers "0812345678" (18..28)
        # NIK covers "345678901234" (22..34)
        # Overlap: 22..28 ("345678")
        cands_phone = [
            RecognizerResult("ID_PHONE", 18, 28, 0.75),
            RecognizerResult("ID_NIK", 22, 34, 0.95),
        ]
        masked_phone, map_phone = api.anonymize_text_with_numbered_placeholders(text_phone, cands_phone)
        # Zero digits from 18..34 must remain
        self.assertNotIn("0812", masked_phone)
        self.assertNotIn("901234", masked_phone)
        self.assertIn("{{NIK_1}}", masked_phone)
        self.assertEqual(masked_phone.replace("{{NIK_1}}", map_phone["{{NIK_1}}"]), text_phone)

    def test_input_text_already_containing_literal_placeholder(self):
        """Requirement 2(b): Test behavior when input text already contains literal '{{PERSON_1}}'.
        Document and explain the exact behavior and collision upon restoration."""
        text = "Format template adalah {{PERSON_1}} untuk nama Budi Santoso."
        resp = api.sanitize_prompt(api.PromptRequest(text=text))

        # "Budi Santoso" is detected as PERSON -> assigned {{PERSON_1}}
        # The input text already has literal {{PERSON_1}} at index 23..35
        # The detected entity Budi Santoso is replaced by {{PERSON_1}}
        self.assertIn("{{PERSON_1}}", resp.masked_text)
        # masked_text now has two occurrences of {{PERSON_1}}
        self.assertEqual(resp.masked_text.count("{{PERSON_1}}"), 2)
        self.assertEqual(resp.mapping.get("{{PERSON_1}}"), "Budi Santoso")

        # Behavior on restoration:
        restored = resp.masked_text
        for ph in sorted(resp.mapping.keys(), key=len, reverse=True):
            restored = restored.replace(ph, resp.mapping[ph])
        # Because replacement is string-based, both occurrences become "Budi Santoso":
        self.assertEqual(
            restored,
            "Format template adalah Budi Santoso untuk nama Budi Santoso."
        )

    def test_casing_variations_uses_first_occurrence_spelling(self):
        """Requirement 2(c): Verify that casing variations map to the same placeholder,
        and that recovery mapping preserves the first occurrence spelling."""
        text = "Budi Santoso menyapa budi santoso dan BUDI SANTOSO di kantor."
        resp = api.sanitize_prompt(api.PromptRequest(text=text))

        # All 3 occurrences map to {{PERSON_1}}
        self.assertEqual(resp.masked_text.count("{{PERSON_1}}"), 3)
        self.assertNotIn("{{PERSON_2}}", resp.masked_text)

        # Mapping preserves the FIRST occurrence spelling ("Budi Santoso")
        self.assertEqual(resp.mapping["{{PERSON_1}}"], "Budi Santoso")
        self.assertEqual(resp.placeholder_map["{{PERSON_1}}"], "Budi Santoso")


if __name__ == "__main__":
    unittest.main()
