"""Verify ONNX logits parity on 200 texts and measure raw model forward pass speed."""
from __future__ import annotations

import os
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
from pathlib import Path
import sys
import time
import numpy as np
import torch
from transformers import AutoTokenizer, AutoModelForTokenClassification
import onnxruntime as ort

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "eval/ner_diagnosis")]
ART = ROOT / "eval/ner_diagnosis/artifacts"
ONNX_PATH = ART / "onnx_models/bert_ner_fp32.onnx"
MODEL_NAME = "cahya/bert-base-indonesian-NER"

from person_dev_experiments import read_jsonl

def test_logits_parity_and_speed():
    print("=" * 70)
    print("GERBANG PARITAS: SELISIH LOGITS MAKSIMUM PADA 200 TEKS")
    print("=" * 70)

    # 1. Load 200 texts from SYNTH-DEV
    synth_prompts = read_jsonl(ART / "synthetic_person_prompts.jsonl")
    texts = [p["text"] for p in synth_prompts[:200]]
    print(f"Loaded {len(texts)} texts for parity check.")

    tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
    pt_model = AutoModelForTokenClassification.from_pretrained(MODEL_NAME)
    pt_model.eval()

    # Create ONNX session
    sess_opts = ort.SessionOptions()
    sess_opts.intra_op_num_threads = 4  # Initial test
    sess_opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    ort_session = ort.InferenceSession(str(ONNX_PATH), sess_opts, providers=["CPUExecutionProvider"])

    max_diff_overall = 0.0
    diffs = []

    for i, txt in enumerate(texts):
        inputs = tokenizer(txt, return_tensors="pt", truncation=True, max_length=512)
        with torch.no_grad():
            pt_logits = pt_model(**inputs).logits.numpy()

        ort_inputs = {
            "input_ids": inputs["input_ids"].numpy(),
            "attention_mask": inputs["attention_mask"].numpy(),
            "token_type_ids": inputs["token_type_ids"].numpy(),
        }
        ort_logits = ort_session.run(None, ort_inputs)[0]

        diff = float(np.max(np.abs(pt_logits - ort_logits)))
        diffs.append(diff)
        if diff > max_diff_overall:
            max_diff_overall = diff

    print(f"Max logits difference across 200 texts: {max_diff_overall:.8e}")
    print(f"Mean logits difference across 200 texts: {np.mean(diffs):.8e}")
    print(f"95th percentile logits difference:       {np.percentile(diffs, 95):.8e}")

    parity_passed = max_diff_overall < 1e-3
    print(f"Threshold < 1e-3: {'PASS' if parity_passed else 'FAIL'}")
    assert parity_passed, f"Parity check failed: max_diff {max_diff_overall} >= 1e-3"

    # 2. Test intra_op_num_threads tuning
    print("\n" + "=" * 70)
    print("TUNING INTRA_OP_NUM_THREADS UNTUK ONNX RUNTIME CPU")
    print("=" * 70)

    # Use a realistic 1000-char prompt
    test_1000 = (
        "Halo, nama saya Budi Santoso dan saya bertugas di Jakarta. "
        "Dokumen verifikasi anggaran telah ditinjau oleh Siti Rahmawati kemarin. "
        "Kami merencanakan koordinasi sistem privasi bersama Hendra Gunawan minggu ini. "
        "Seluruh proses audit harus mematuhi kepatuhan standar operasional prosedur. "
        "Pertemuan teknis dengan Joko Widodo dijadwalkan pada hari Jumat mendatang. "
        "Laporan akhir akan diserahkan kepada Megawati Soekarnoputri untuk persetujuan. "
    )
    # Simulate 2 segments batched (each ~500 chars)
    batch_texts = [test_1000[:499], test_1000[440:]]
    inputs_batch = tokenizer(batch_texts, return_tensors="pt", padding=True, truncation=True, max_length=512)
    ort_batch_inputs = {
        "input_ids": inputs_batch["input_ids"].numpy(),
        "attention_mask": inputs_batch["attention_mask"].numpy(),
        "token_type_ids": inputs_batch["token_type_ids"].numpy(),
    }

    # Measure PyTorch baseline for batch of 2
    for _ in range(5):
        with torch.no_grad():
            _ = pt_model(**inputs_batch)
    pt_times = []
    for _ in range(30):
        t0 = time.perf_counter()
        with torch.no_grad():
            _ = pt_model(**inputs_batch)
        pt_times.append((time.perf_counter() - t0) * 1000.0)
    print(f"PyTorch batched forward pass (batch=2): Median = {np.median(pt_times):.2f} ms")

    thread_configs = [1, 2, 4, 6, 8, 12, 16]
    best_thread = 4
    best_time = float("inf")

    for th in thread_configs:
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = th
        opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        sess = ort.InferenceSession(str(ONNX_PATH), opts, providers=["CPUExecutionProvider"])

        # Warm-up
        for _ in range(5):
            _ = sess.run(None, ort_batch_inputs)

        times = []
        for _ in range(30):
            t0 = time.perf_counter()
            _ = sess.run(None, ort_batch_inputs)
            times.append((time.perf_counter() - t0) * 1000.0)

        med = np.median(times)
        p95 = np.percentile(times, 95)
        print(f"ONNX Runtime (threads={th:2d}): Median = {med:6.2f} ms | p95 = {p95:6.2f} ms")
        if med < best_time:
            best_time = med
            best_thread = th

    print(f"\nOptimal intra_op_num_threads: {best_thread} (Median = {best_time:.2f} ms vs PyTorch {np.median(pt_times):.2f} ms)")

if __name__ == "__main__":
    test_logits_parity_and_speed()
