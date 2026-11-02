"""Unit tests for long prompt handling in main.py:
Tests prompts of 600, 1000, 2000, 3000 characters and >512 tokens.
Ensures names placed in:
  - First chunk
  - Middle chunk
  - Last chunk
  - Chunk boundary (straddling stride overlap)
are accurately detected, recovered by P3, and masked without truncation crashes.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

import torch
import main as api


class TestLongPromptP3(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        api._get_hf_pipe_components()

    def test_600_characters(self):
        """Prompt 600 characters with names in early and middle positions."""
        prefix = "Pemberitahuan resmi mengenai jadwal audit operasional kuartal ini. "
        body = "Mohon pastikan berkas milik Budi Santoso dan Siti Rahmawati sudah disiapkan. " * 5
        text = (prefix + body)[:600].ljust(600, " ")
        self.assertEqual(len(text), 600)

        resp = api.sanitize_prompt(api.PromptRequest(text=text))
        self.assertIn("{{PERSON_", resp.masked_text)
        self.assertNotIn("Budi Santoso", resp.masked_text)
        self.assertNotIn("Siti Rahmawati", resp.masked_text)

    def test_1000_characters(self):
        """Prompt 1000 characters with multiple distinct names."""
        body = (
            "Selamat pagi, kami membutuhkan konfirmasi berkas personalia. "
            "Tolong hubungi Ahmad Dahlan untuk laporan keuangan dan Siti Rahmawati untuk data logistik. "
            "Semua dokumen harus diverifikasi bersama Joko Widodo sebelum jam lima sore. "
        ) * 6
        text = body[:1000].ljust(1000, " ")
        self.assertEqual(len(text), 1000)

        resp = api.sanitize_prompt(api.PromptRequest(text=text))
        self.assertIn("{{PERSON_", resp.masked_text)
        self.assertNotIn("Ahmad Dahlan", resp.masked_text)
        self.assertNotIn("Siti Rahmawati", resp.masked_text)

    def test_2000_characters(self):
        """Prompt 2000 characters spanning multiple paragraphs."""
        seg1 = "Sdr Budi Santoso telah menyerahkan laporan perbaikan sistem. " * 8
        seg2 = "Sementara itu, Sdri Siti Aminah sedang menyusun rencana anggaran. " * 8
        seg3 = "Segala koordinasi lapangan dipimpin oleh Hendra Gunawan secara berkala. " * 8
        text = (seg1 + seg2 + seg3)[:2000].ljust(2000, " ")
        self.assertEqual(len(text), 2000)

        resp = api.sanitize_prompt(api.PromptRequest(text=text))
        self.assertIn("{{PERSON_", resp.masked_text)
        self.assertNotIn("Budi Santoso", resp.masked_text)
        self.assertNotIn("Siti Aminah", resp.masked_text)
        self.assertNotIn("Hendra Gunawan", resp.masked_text)

    def test_3000_characters(self):
        """Prompt 3000 characters with names throughout."""
        seg1 = "Tim pertama beranggotakan Rudi Hartono dan Bambang Pamungkas untuk audit wilayah barat. " * 10
        seg2 = "Tim kedua beranggotakan Sri Mulyani dan Retno Marsudi untuk koordinasi kementerian. " * 10
        seg3 = "Semua hasil final akan diserahkan kepada Megawati Soekarnoputri untuk ditinjau. " * 10
        text = (seg1 + seg2 + seg3)[:3000].ljust(3000, " ")
        self.assertEqual(len(text), 3000)

        resp = api.sanitize_prompt(api.PromptRequest(text=text))
        self.assertIn("{{PERSON_", resp.masked_text)
        self.assertNotIn("Rudi Hartono", resp.masked_text)
        self.assertNotIn("Sri Mulyani", resp.masked_text)

    def test_over_512_tokens_chunk_positions(self):
        """Prompt with >512 tokens (~3500 chars) with names specifically in:
        1. First chunk (e.g., Sari Kusumo, Kunthara Prasasta)
        2. Stride boundary chunk (around token 480-512 / chars 2400-2800, e.g., Tina Pradana, Labuh Hutapea)
        3. Middle & last chunks (tokens >512, e.g., Farhunnisa Prasasta, Gamanto Putri)
        """
        pipe, _, _ = api._get_hf_pipe_components()
        art_path = ROOT / "eval/ner_diagnosis/artifacts/synthetic_person_prompts.jsonl"
        with open(art_path, encoding="utf-8") as f:
            raw_prompts = [json.loads(line) for line in f]

        selected_prompts = []
        for p in raw_prompts:
            gp = p.get("gold_person")
            if gp and isinstance(gp, list) and len(gp) > 0:
                entry = gp[0]
                name = entry.get("value") if isinstance(entry, dict) else str(entry)
                if isinstance(name, str) and len(name.split()) >= 2 and len(selected_prompts) < 40:
                    selected_prompts.append((p["text"], name))

        full_text = "\n\n".join(txt for txt, _ in selected_prompts)

        # Verify token count > 512
        tokenized = pipe.tokenizer(full_text)
        token_count = len(tokenized["input_ids"])
        self.assertGreater(token_count, 550, f"Expected >550 tokens, got {token_count}")
        self.assertGreater(len(full_text), 3000)

        # Verify chunking and stride coverage
        tok_chunks = pipe.tokenizer(full_text, return_overflowing_tokens=True, max_length=512, stride=64, return_offsets_mapping=True)
        self.assertGreaterEqual(len(tok_chunks["input_ids"]), 2, "Expected at least 2 chunks")
        chunk0_end = max(o[1] for o in tok_chunks["offset_mapping"][0])
        chunk1_start = min(o[0] for o in tok_chunks["offset_mapping"][1] if o[0] > 0)
        self.assertLess(chunk1_start, chunk0_end, "Expected stride overlap between chunk 0 and chunk 1")

        # Run sanitize_prompt
        resp = api.sanitize_prompt(api.PromptRequest(text=full_text))

        # Check names in first chunk, boundary stride, and last chunk
        first_chunk_name = selected_prompts[0][1]      # Sari Kusumo
        boundary_name = selected_prompts[27][1]         # Labuh Hutapea (at char ~2463, in stride overlap)
        last_chunk_name = selected_prompts[-1][1]       # Gamanto Putri (at char ~3477, in chunk 1)

        self.assertIn("{{PERSON_", resp.masked_text)
        self.assertNotIn(first_chunk_name, resp.masked_text, f"First chunk name '{first_chunk_name}' not masked!")
        self.assertNotIn(boundary_name, resp.masked_text, f"Boundary name '{boundary_name}' not masked!")
        self.assertNotIn(last_chunk_name, resp.masked_text, f"Last chunk name '{last_chunk_name}' not masked!")

    def test_p3_recovery_equivalence_on_short_prompt(self):
        """Ensure chunk-aware recovery gives exact identical results to old slice on <=512 token text."""
        pipe, per_indices, org_loc_indices = api._get_hf_pipe_components()
        text = "Laporan evaluasi kerja bersama Budi Santoso dan Dewi Lestari di Bandung."

        # 1. Run new chunk-aware recovery
        rec_new = api._recover_org_loc_candidates(text, 0.14)
        new_spans = [(r.start, r.end, r.score) for r in rec_new]

        # 2. Run old recovery algorithm directly on single slice
        inputs = pipe.tokenizer(text, return_offsets_mapping=True, return_tensors="pt")
        offsets = inputs["offset_mapping"][0].tolist()
        with torch.no_grad():
            outputs = pipe.model(input_ids=inputs["input_ids"], attention_mask=inputs["attention_mask"])
            logits = outputs.logits[0]
            probs = torch.softmax(logits, dim=-1)

        per_probs = probs[:, per_indices].sum(dim=-1).tolist()
        argmax_indices = logits.argmax(dim=-1).tolist()

        tokens = []
        for i, (start, end) in enumerate(offsets):
            if start == end:
                continue
            if argmax_indices[i] in org_loc_indices:
                tokens.append((start, end, per_probs[i]))

        spans = []
        if tokens:
            curr = [tokens[0]]
            for t in tokens[1:]:
                if t[0] <= curr[-1][1] + 1:
                    curr.append(t)
                else:
                    spans.append((curr[0][0], curr[-1][1], max(x[2] for x in curr)))
                    curr = [t]
            if curr:
                spans.append((curr[0][0], curr[-1][1], max(x[2] for x in curr)))

        rec_old_spans = [
            (s, e, max(max_p, api.PERSON_SCORE_THRESHOLD))
            for s, e, max_p in spans
            if max_p >= 0.14
        ]

        self.assertEqual(new_spans, rec_old_spans, "Chunk-aware recovery diverged on short prompt!")


if __name__ == "__main__":
    unittest.main()
