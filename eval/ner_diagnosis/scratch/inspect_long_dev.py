import sys
from pathlib import Path
ROOT = Path(".").resolve()
sys.path[:0] = [str(ROOT), str(ROOT / "eval/ner_diagnosis")]
from test_50_long_prompts import build_50_long_prompts

dataset = build_50_long_prompts(seed=42)
for i in range(3):
    t = dataset[i]["text"]
    print(f"=== Sample {i} (len={len(t)}) ===")
    print(t[:200])
    print("...")
