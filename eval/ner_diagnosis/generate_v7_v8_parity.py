"""Generate exact v7 vs v8 entity parity proof across 4 datasets:
- SYNTH-TEST-2 (500 prompts)
- SYNTH-TEST-3 (500 prompts)
- LONG-TEST (100 prompts)
- LONG-TEST-2 (100 prompts)

Computes normalized entity prediction lists (type, start, end, value) for
PERSON, NIK, PHONE, EMAIL, NPWP, ADDRESS.
Computes SHA-256 per prompt for both v7 and v8, and identifies any mismatched prompts.
Outputs reports/v7_v8_parity.json.
"""
from __future__ import annotations

import os
import sys
import json
import hashlib
import tempfile
from pathlib import Path

# Ensure TLDEXTRACT cache is safe
os.environ.setdefault("TLDEXTRACT_CACHE", str(Path(tempfile.gettempdir()) / "tldextract"))
os.environ.setdefault("TLDEXTRACT_PUBLIC_SUFFIX_LIST_URLS", "")

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "eval/ner_diagnosis")]
ART = ROOT / "eval/ner_diagnosis/artifacts"
REV = ART / "person_revision"

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ["INFERENCE_BACKEND"] = "onnx"

import main as api_v8

TARGET_TYPES = {"PERSON", "ID_NIK", "ID_PHONE", "EMAIL_ADDRESS", "ID_NPWP", "ID_ADDRESS"}


def normalize_entities(entities: list[dict]) -> list[dict]:
    clean = []
    for e in entities:
        etype = e.get("entity_type") or e.get("type")
        if etype in TARGET_TYPES:
            clean.append({
                "entity_type": str(etype),
                "start": int(e["start"]),
                "end": int(e["end"]),
                "value": str(e["value"]),
            })
    clean.sort(key=lambda x: (x["start"], x["end"], x["entity_type"], x["value"]))
    return clean


def hash_entity_list(entities: list[dict]) -> str:
    norm = normalize_entities(entities)
    raw = json.dumps(norm, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def main():
    print("=" * 80)
    print("GENERATING EXACT v7 vs v8 ENTITY PARITY REPORT (SHA-256 VERIFICATION)")
    print("=" * 80)

    datasets_spec = [
        {
            "name": "SYNTH-TEST-2",
            "prompts_file": REV / "synth_test2_v7_predictions.jsonl",
            "v7_source": "stored_predictions",
        },
        {
            "name": "SYNTH-TEST-3",
            "prompts_file": ART / "synth_test3_500_prompts.jsonl",
            "v7_source": "v7_baseline_code",
        },
        {
            "name": "LONG-TEST",
            "prompts_file": ROOT / "reports" / "long_test_v7_predictions.jsonl",
            "v7_source": "stored_predictions",
        },
        {
            "name": "LONG-TEST-2",
            "prompts_file": ART / "long_test2_100_prompts.jsonl",
            "v7_source": "v7_baseline_code",
        },
    ]

    import subprocess
    from datetime import datetime, timezone

    commit_sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=str(ROOT)).decode("utf-8").strip()
    main_py_sha256 = hashlib.sha256((ROOT / "main.py").read_bytes()).hexdigest()
    ts = datetime.now(timezone.utc).isoformat()

    report = {
        "commit_sha": commit_sha,
        "main_py_sha256": main_py_sha256,
        "timestamp": ts,
        "methodology": "Normalized (entity_type, start, end, value) for PERSON, NIK, PHONE, EMAIL, NPWP, ADDRESS, SHA256 hashed per prompt.",
        "datasets": {},
        "overall_parity_verified": True,
    }

    for spec in datasets_spec:
        dname = spec["name"]
        pfile = spec["prompts_file"]
        v7_src = spec["v7_source"]
        print(f"\nProcessing {dname} ({pfile.name})...")

        with open(pfile, "r", encoding="utf-8") as f:
            records = [json.loads(line) for line in f if line.strip()]

        num_prompts = len(records)
        print(f"  Loaded {num_prompts} prompts.")

        # If v7_src == "v7_baseline_code", run isolated v7 predictor subprocess
        v7_preds_map = {}
        if v7_src == "v7_baseline_code":
            import subprocess
            tmp_preds = ART / f"{dname.lower()}_v7_generated_preds.jsonl"
            if not tmp_preds.exists():
                print(f"  Generating v7 baseline predictions via isolated subprocess for {dname}...")
                cmd = [
                    sys.executable,
                    str(ROOT / "eval/ner_diagnosis/run_v7_predict.py"),
                    str(pfile),
                    str(tmp_preds),
                ]
                subprocess.run(cmd, check=True)
            with open(tmp_preds, "r", encoding="utf-8") as pf:
                for line in pf:
                    if line.strip():
                        item = json.loads(line)
                        v7_preds_map[str(item["id"])] = item["preds"]

        different_prompts = []
        prompt_hashes_v7 = []
        prompt_hashes_v8 = []
        all_norm_v7 = []
        all_norm_v8 = []

        for idx, r in enumerate(records):
            pid = str(r.get("id", idx))
            text = r["text"]

            # 1. Get v7 entities
            if v7_src == "stored_predictions":
                v7_raw_preds = r["pred_all"]
            else:
                v7_raw_preds = v7_preds_map.get(pid, [])

            v7_norm = normalize_entities(v7_raw_preds)
            h_v7 = hash_entity_list(v7_raw_preds)
            prompt_hashes_v7.append({"id": pid, "sha256": h_v7})
            all_norm_v7.append(v7_norm)

            # 2. Get v8 entities
            resp_v8 = api_v8.sanitize_prompt(api_v8.PromptRequest(text=text))
            v8_raw_preds = [
                {
                    "entity_type": e.entity_type,
                    "start": e.start,
                    "end": e.end,
                    "value": text[e.start : e.end],
                }
                for e in resp_v8.extracted_entities
            ]

            v8_norm = normalize_entities(v8_raw_preds)
            h_v8 = hash_entity_list(v8_raw_preds)
            prompt_hashes_v8.append({"id": pid, "sha256": h_v8})
            all_norm_v8.append(v8_norm)

            if h_v7 != h_v8:
                different_prompts.append({
                    "id": pid,
                    "v7_sha256": h_v7,
                    "v8_sha256": h_v8,
                    "v7_entities": v7_norm,
                    "v8_entities": v8_norm,
                })

        dataset_sha256_v7 = hashlib.sha256(
            json.dumps(all_norm_v7, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        dataset_sha256_v8 = hashlib.sha256(
            json.dumps(all_norm_v8, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()

        is_identical = len(different_prompts) == 0 and dataset_sha256_v7 == dataset_sha256_v8
        if not is_identical:
            report["overall_parity_verified"] = False

        print(f"  Dataset v7 SHA256: {dataset_sha256_v7}")
        print(f"  Dataset v8 SHA256: {dataset_sha256_v8}")
        print(f"  Different prompts count: {len(different_prompts)}")

        report["datasets"][dname] = {
            "num_prompts": num_prompts,
            "v7_source": v7_src,
            "dataset_sha256_v7": dataset_sha256_v7,
            "dataset_sha256_v8": dataset_sha256_v8,
            "sha256_identical": (dataset_sha256_v7 == dataset_sha256_v8),
            "different_prompts_count": len(different_prompts),
            "different_prompts": different_prompts,
            "prompt_hashes_v7": prompt_hashes_v7,
            "prompt_hashes_v8": prompt_hashes_v8,
        }

    out_file = ROOT / "reports" / "v7_v8_parity.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    print("\n" + "=" * 80)
    print(f"REPORT SAVED TO: {out_file}")
    print(f"OVERALL PARITY: {'PASSED (100% IDENTICAL)' if report['overall_parity_verified'] else 'FAILED'}")
    print("=" * 80)

    if not report["overall_parity_verified"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
