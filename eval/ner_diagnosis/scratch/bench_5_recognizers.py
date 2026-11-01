import os
import sys
import time
from pathlib import Path

ROOT = Path(".").resolve()
sys.path[:0] = [str(ROOT), str(ROOT / "eval/ner_diagnosis")]

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

import main as api

target_entities = ["EMAIL_ADDRESS", "ID_NIK", "ID_PHONE", "ID_NPWP", "ID_ADDRESS"]
recogs = [
    r for r in api.analyzer.registry.recognizers
    if any(e in target_entities for e in r.supported_entities)
]
print(f"Filtered recognizers: {[r.name for r in recogs]}")

text = "Halo, NIK saya 3171234567890123, email saya test@example.com, no hp 081234567890, NPWP 12.345.678.9-012.345, alamat Jl. Sudirman No. 10 Jakarta."

# Measure 50 runs
times = []
for _ in range(50):
    t0 = time.perf_counter()
    results = []
    for r in recogs:
        res = r.analyze(text=text, entities=target_entities)
        results.extend(res)
    times.append((time.perf_counter() - t0) * 1000)

times.sort()
print(f"5 target recognizers on text: Median = {times[len(times)//2]:.3f} ms, p95 = {times[int(len(times)*0.95)]:.3f} ms")
