"""Export cahya/bert-base-indonesian-NER to ONNX FP32 with dynamic axes."""
from __future__ import annotations

import os
from pathlib import Path
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import torch
from transformers import AutoTokenizer, AutoModelForTokenClassification
import onnx
import onnxruntime as ort

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "eval/ner_diagnosis/artifacts/onnx_models"
OUT_DIR.mkdir(parents=True, exist_ok=True)
ONNX_PATH = OUT_DIR / "bert_ner_fp32.onnx"

MODEL_NAME = "cahya/bert-base-indonesian-NER"

def export():
    print(f"Loading model {MODEL_NAME} for ONNX FP32 export...")
    tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
    model = AutoModelForTokenClassification.from_pretrained(MODEL_NAME)
    model.eval()

    dummy_text = "Halo, nama saya Budi Santoso dan saya bertugas di Jakarta."
    inputs = tokenizer(dummy_text, return_tensors="pt")

    input_names = ["input_ids", "attention_mask", "token_type_ids"]
    output_names = ["logits"]

    dynamic_axes = {
        "input_ids": {0: "batch_size", 1: "sequence_length"},
        "attention_mask": {0: "batch_size", 1: "sequence_length"},
        "token_type_ids": {0: "batch_size", 1: "sequence_length"},
        "logits": {0: "batch_size", 1: "sequence_length"},
    }

    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

    print(f"Exporting to {ONNX_PATH}...")
    with torch.no_grad():
        torch.onnx.export(
            model,
            (inputs["input_ids"], inputs["attention_mask"], inputs["token_type_ids"]),
            str(ONNX_PATH),
            input_names=input_names,
            output_names=output_names,
            dynamic_axes=dynamic_axes,
            opset_version=17,
            do_constant_folding=True,
            dynamo=False,
        )

    print("Checking ONNX model validity...")
    onnx_model = onnx.load(str(ONNX_PATH))
    onnx.checker.check_model(onnx_model)
    print("ONNX model is valid!")

    # Test with ONNX Runtime
    print("Testing ONNX Runtime session...")
    sess_options = ort.SessionOptions()
    sess_options.intra_op_num_threads = 4
    session = ort.InferenceSession(str(ONNX_PATH), sess_options, providers=["CPUExecutionProvider"])

    ort_inputs = {
        "input_ids": inputs["input_ids"].numpy(),
        "attention_mask": inputs["attention_mask"].numpy(),
        "token_type_ids": inputs["token_type_ids"].numpy(),
    }
    ort_outputs = session.run(None, ort_inputs)

    with torch.no_grad():
        pt_outputs = model(**inputs).logits.numpy()

    max_diff = float((abs(pt_outputs - ort_outputs[0])).max())
    print(f"Max absolute difference between PyTorch and ONNX FP32: {max_diff:.8e}")
    assert max_diff < 1e-4, f"Max difference {max_diff} exceeds tolerance!"
    print("Verification SUCCESS: PyTorch and ONNX match within tolerance!")

if __name__ == "__main__":
    export()
