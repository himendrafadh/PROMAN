"""Helper script to run v7 baseline inference in an isolated process to prevent
Presidio class registry collision between v7 and v8 in the same Python process.
"""
import json
import os
import sys
import tempfile
from pathlib import Path

# Ensure TLDEXTRACT cache is safe
os.environ.setdefault("TLDEXTRACT_CACHE", str(Path(tempfile.gettempdir()) / "tldextract"))
os.environ.setdefault("TLDEXTRACT_PUBLIC_SUFFIX_LIST_URLS", "")
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ["INFERENCE_BACKEND"] = "onnx"

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "eval/ner_diagnosis")]

import main_v7_baseline as api_v7


def main():
    if len(sys.argv) < 3:
        print("Usage: python run_v7_predict.py <input_prompts.jsonl> <output_preds.jsonl>")
        sys.exit(1)

    input_file = Path(sys.argv[1])
    output_file = Path(sys.argv[2])

    with open(input_file, "r", encoding="utf-8") as f:
        prompts = [json.loads(line) for line in f if line.strip()]

    results = []
    for r in prompts:
        pid = str(r.get("id", ""))
        text = r["text"]
        resp = api_v7.sanitize_prompt(api_v7.PromptRequest(text=text))
        preds = [
            {
                "entity_type": e.entity_type,
                "start": e.start,
                "end": e.end,
                "value": text[e.start : e.end],
            }
            for e in resp.extracted_entities
        ]
        results.append({"id": pid, "preds": preds})

    with open(output_file, "w", encoding="utf-8") as f:
        for item in results:
            f.write(json.dumps(item) + "\n")

    print(f"v7 predicted {len(results)} prompts -> {output_file}")


if __name__ == "__main__":
    main()
