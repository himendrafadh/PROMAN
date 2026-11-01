import os
import sys
import time
from pathlib import Path

ROOT = Path(".").resolve()
sys.path[:0] = [str(ROOT), str(ROOT / "eval/ner_diagnosis")]

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

import torch
import main as api

# Inspect pattern recognizers in analyzer.registry
recognizers = api.analyzer.registry.recognizers
print(f"Total recognizers in registry: {len(recognizers)}")
pattern_recognizers = [r for r in recognizers if isinstance(r, api.PatternRecognizer)]
print(f"Pattern recognizers: {[r.name for r in pattern_recognizers]}")

text = "Halo, NIK saya 3171234567890123, email saya test@example.com, no hp 081234567890, NPWP 12.345.678.9-012.345, alamat Jl. Sudirman No. 10 Jakarta."

t0 = time.perf_counter()
results = []
for r in pattern_recognizers:
    if r.supported_entities:
        res = r.analyze(text=text, entities=r.supported_entities)
        results.extend(res)
elapsed_ms = (time.perf_counter() - t0) * 1000

print(f"Pattern recognition took: {elapsed_ms:.2f} ms")
print(f"Detected entities: {[(r.entity_type, text[r.start:r.end], r.score) for r in results]}")
