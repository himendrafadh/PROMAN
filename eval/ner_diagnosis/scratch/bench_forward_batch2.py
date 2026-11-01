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

pipe = api.nlp_engine.nlp["id"].get_pipe("hf_token_pipe").hf_pipeline
model = pipe.model
tokenizer = pipe.tokenizer

# Create dummy input of batch=2, seq_len=100
input_ids = torch.randint(1, 1000, (2, 100))
attention_mask = torch.ones((2, 100), dtype=torch.long)

# Warmup
for _ in range(10):
    with torch.inference_mode():
        _ = model(input_ids=input_ids, attention_mask=attention_mask)

# Measure 50 runs
times = []
for _ in range(50):
    t0 = time.perf_counter()
    with torch.inference_mode():
        _ = model(input_ids=input_ids, attention_mask=attention_mask)
    times.append((time.perf_counter() - t0) * 1000)

times.sort()
median = times[len(times)//2]
p95 = times[int(len(times)*0.95)]
mean = sum(times) / len(times)
print(f"Forward pass for batch=2, seq_len=100: median={median:.2f} ms, p95={p95:.2f} ms, mean={mean:.2f} ms")
