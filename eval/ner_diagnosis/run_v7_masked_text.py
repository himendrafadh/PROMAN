"""Helper script to run v7 baseline inference in an isolated process to produce
masked_text and entities without Presidio registry pollution.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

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
        print("Usage: python run_v7_masked_text.py <input.jsonl> <output.jsonl>")
        sys.exit(1)

    input_file = Path(sys.argv[1])
    output_file = Path(sys.argv[2])

    with open(input_file, "r", encoding="utf-8") as f:
        prompts = [json.loads(l) for l in f if l.strip()]

    results = []
    for r in prompts:
        pid = str(r.get("id", ""))
        text = r["text"]
        resp = api_v7.sanitize_prompt(api_v7.PromptRequest(text=text))
        card_count = len([e for e in resp.extracted_entities if e.entity_type == "CREDIT_CARD"])
        apikey_count = len([e for e in resp.extracted_entities if e.entity_type == "API_KEY"])
        results.append({
            "id": pid,
            "masked_text": resp.masked_text,
            "card_count": card_count,
            "apikey_count": apikey_count,
        })

    with open(output_file, "w", encoding="utf-8") as f:
        for item in results:
            f.write(json.dumps(item) + "\n")

if __name__ == "__main__":
    main()
