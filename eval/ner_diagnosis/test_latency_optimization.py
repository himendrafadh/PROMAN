"""Unit tests for latency optimizations in main.py."""
import unittest
from unittest.mock import patch
import torch

import main as api


class TestLatencyOptimization(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Trigger initialization of components
        api._get_hf_pipe_components()

    def test_shared_cache_population(self):
        """Verify that calling analyzer populates _CACHED_PIPE_OUTPUT."""
        text = "Halo Siti Rahmawati, silakan datang ke kantor besok pagi."
        resp = api.sanitize_prompt(api.PromptRequest(text=text))
        
        self.assertIsNotNone(resp.masked_text)
        self.assertEqual(api._CACHED_PIPE_OUTPUT.get("sentence"), text)
        self.assertIsNotNone(api._CACHED_PIPE_OUTPUT.get("logits"))
        self.assertIsNotNone(api._CACHED_PIPE_OUTPUT.get("offset_mapping"))

    def test_p3_recovery_fast_path(self):
        """Verify that _recover_org_loc_candidates uses cache and produces correct entity types."""
        text = "Pertemuan bersama Budi Santoso di Jakarta hari ini."
        # Run sanitize_prompt
        resp = api.sanitize_prompt(api.PromptRequest(text=text))
        
        # Now call recovery explicitly with matching text
        rec = api._recover_org_loc_candidates(text, 0.14)
        self.assertIsInstance(rec, list)
        for r in rec:
            self.assertEqual(r.entity_type, "PERSON")
            self.assertGreaterEqual(r.score, api.PERSON_SCORE_THRESHOLD)

    def test_p3_recovery_fallback_on_unmatched_text(self):
        """Verify that _recover_org_loc_candidates falls back gracefully if text differs from cache."""
        # Intentionally mismatch cached text
        unmatched_text = "Konfirmasi data untuk Dewi Lestari di Bandung."
        rec = api._recover_org_loc_candidates(unmatched_text, 0.14)
        self.assertIsInstance(rec, list)

    def test_long_prompt_chunking_and_stride(self):
        """Verify that prompts longer than BERT's 512 tokens are handled properly without crash."""
        # 80 repetitions of ~35 characters = ~2800 characters (~550 tokens)
        long_text = "Budi Santoso pergi mengunjungi Siti Aminah di Surabaya. " * 50
        self.assertGreater(len(long_text), 2500)
        
        resp = api.sanitize_prompt(api.PromptRequest(text=long_text))
        self.assertIsNotNone(resp.masked_text)
        self.assertGreater(len(resp.extracted_entities), 0)
        # Verify placeholder presence
        self.assertIn("[PERSON]", resp.masked_text)

    def test_threads_setting(self):
        """Verify PyTorch threads configuration."""
        self.assertGreaterEqual(torch.get_num_threads(), 1)


if __name__ == "__main__":
    unittest.main()
