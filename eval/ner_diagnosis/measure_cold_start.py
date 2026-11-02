"""Measure model load time and first-request cold-start latency."""
import time
import os
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "eval/ner_diagnosis/artifacts"

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ["INFERENCE_BACKEND"] = "onnx"

t_start = time.perf_counter()

import sys
sys.path[:0] = [str(ROOT)]

import main as api

t_import = time.perf_counter()

# Initialize pipeline and ONNX session
pipe, _, _ = api._get_hf_pipe_components()
t_model_ready = time.perf_counter()

model_load_time_ms = (t_model_ready - t_start) * 1000.0
import_time_ms = (t_import - t_start) * 1000.0
session_load_time_ms = (t_model_ready - t_import) * 1000.0

print(f"Total Model Load & Initialization Time: {model_load_time_ms:.2f} ms")
print(f"  - Python / Spacy / Presidio import:   {import_time_ms:.2f} ms")
print(f"  - HF Pipeline & ONNX Session ready:  {session_load_time_ms:.2f} ms")

# First request (Cold Start)
sample_prompt = "Halo, nama saya Budi Santoso dan saya tinggal di Jakarta. Nomor HP saya 081234567890."
req = api.PromptRequest(text=sample_prompt)

t0 = time.perf_counter()
resp1 = api.sanitize_prompt(req)
cold_request_ms = (time.perf_counter() - t0) * 1000.0
print(f"\nLatensi Request Pertama (Cold Start): {cold_request_ms:.2f} ms")
print(f"  Masked text: {resp1.masked_text}")

# Second request (Warm)
t0 = time.perf_counter()
resp2 = api.sanitize_prompt(req)
warm_request_ms = (time.perf_counter() - t0) * 1000.0
print(f"Latensi Request Kedua (Warm):          {warm_request_ms:.2f} ms")

out_file = ART / "cold_start_metrics.json"
with open(out_file, "w", encoding="utf-8") as f:
    json.dump({
        "total_model_load_time_ms": round(model_load_time_ms, 2),
        "import_presidio_time_ms": round(import_time_ms, 2),
        "onnx_session_init_time_ms": round(session_load_time_ms, 2),
        "first_request_cold_ms": round(cold_request_ms, 2),
        "second_request_warm_ms": round(warm_request_ms, 2),
    }, f, indent=2)
print(f"\nHasil disimpan ke: {out_file}")
