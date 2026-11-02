"""Unit tests for thread-safe latency optimizations and long prompt handling in main.py."""
import unittest
import torch

import main as api


class TestLatencyOptimization(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Trigger initialization of components
        api._get_hf_pipe_components()

    def test_thread_local_cleanup_after_request(self):
        """Verify that _REQUEST_STATE is cleanly purged after sanitize_prompt finishes."""
        text = "Halo Siti Rahmawati, silakan datang ke kantor besok pagi."
        resp = api.sanitize_prompt(api.PromptRequest(text=text))
        
        self.assertIsNotNone(resp.masked_text)
        self.assertIn("{{PERSON_", resp.masked_text)
        # Verify thread-local state is purged to avoid memory leak or stale cross-request state
        self.assertIsNone(getattr(api._REQUEST_STATE, "cache", None))
        self.assertIsNone(getattr(api._REQUEST_STATE, "active_text", None))
        self.assertIsNone(getattr(api._REQUEST_STATE, "collected_chunks", None))

    def test_p3_recovery_fast_path(self):
        """Verify that _recover_org_loc_candidates uses cache and produces correct entity types."""
        text = "Pertemuan bersama Budi Santoso di Jakarta hari ini."
        # Set thread-local request state manually to test fast path
        api._REQUEST_STATE.active_text = text
        api._REQUEST_STATE.collected_chunks = []
        try:
            with torch.inference_mode():
                api.analyzer.analyze(text=text, entities=api.ENTITY_TYPES, language=api.LANGUAGE)
                collected = getattr(api._REQUEST_STATE, "collected_chunks", [])
                api._REQUEST_STATE.cache = api.RequestPipelineCache(sentence=text, chunks=tuple(collected))
                rec = api._recover_org_loc_candidates(text, 0.14)
                self.assertIsInstance(rec, list)
                for r in rec:
                    self.assertEqual(r.entity_type, "PERSON")
                    self.assertGreaterEqual(r.score, api.PERSON_SCORE_THRESHOLD)
        finally:
            api._REQUEST_STATE.active_text = None
            api._REQUEST_STATE.collected_chunks = None
            api._REQUEST_STATE.cache = None

    def test_p3_recovery_fallback_on_unmatched_text(self):
        """Verify that _recover_org_loc_candidates falls back gracefully if text differs from cache."""
        unmatched_text = "Konfirmasi data untuk Dewi Lestari di Bandung."
        rec = api._recover_org_loc_candidates(unmatched_text, 0.14)
        self.assertIsInstance(rec, list)

    def test_long_prompt_chunking_and_stride(self):
        """Verify that prompts longer than BERT's 512 tokens are handled properly without crash."""
        long_text = "Budi Santoso pergi mengunjungi Siti Aminah di Surabaya. " * 50
        self.assertGreater(len(long_text), 2500)
        
        resp = api.sanitize_prompt(api.PromptRequest(text=long_text))
        self.assertIsNotNone(resp.masked_text)
        self.assertGreater(len(resp.extracted_entities), 0)
        self.assertIn("{{PERSON_", resp.masked_text)

    def test_threads_setting(self):
        """Verify PyTorch threads configuration."""
        self.assertGreaterEqual(torch.get_num_threads(), 1)


if __name__ == "__main__":
    unittest.main()
