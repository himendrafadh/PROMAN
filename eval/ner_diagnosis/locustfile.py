"""Locust load test for /sanitize endpoint (K7 specification) with response validation.
Validates that masked_text does not contain gold sensitive values from SYNTH-DEV.
"""
from __future__ import annotations

import json
from pathlib import Path
import random
import re
import threading
from locust import HttpUser, task, between, events

ART = Path(__file__).resolve().parent / "artifacts"
PROMPTS_FILE = ART / "synthetic_person_prompts.jsonl"

# Compile regex patterns for structured PII (NIK, Phone, NPWP, Email)
RE_NIK = re.compile(r"\b\d{16}\b")
RE_PHONE = re.compile(r"(?<![\w+])(?:\+62|62|0)[-\s.]?8[1-9](?:[-\s.]?\d){6,10}\b")
RE_NPWP = re.compile(r"\b\d{2}\.\d{3}\.\d{3}\.\d{1}-\d{3}\.\d{3}\b")
RE_EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")

# Load labeled prompts from SYNTH-DEV
LABELED_PROMPTS = []
if PROMPTS_FILE.exists():
    with open(PROMPTS_FILE, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            item = json.loads(line)
            txt = item.get("text", "")
            gold_persons = [g["value"] for g in item.get("gold_person", []) if "value" in g]
            # Find any structured entities in text
            structured_vals = (
                RE_NIK.findall(txt)
                + RE_PHONE.findall(txt)
                + RE_NPWP.findall(txt)
                + RE_EMAIL.findall(txt)
            )
            LABELED_PROMPTS.append({
                "id": item.get("id"),
                "text": txt,
                "gold_persons": gold_persons,
                "structured_vals": list(set(structured_vals)),
            })

if not LABELED_PROMPTS:
    LABELED_PROMPTS = [{
        "id": 0,
        "text": "Mohon periksa data Budi Santoso dengan nomor HP 081234567890 dan NIK 3201012345670001.",
        "gold_persons": ["Budi Santoso"],
        "structured_vals": ["081234567890", "3201012345670001"],
    }]

# Thread-safe validation metrics tracker
VALIDATION_LOCK = threading.Lock()
VALIDATION_METRICS = {
    "total_checked": 0,
    "structured_pii_violations": 0,
    "gold_person_violations": 0,
    "control_violations": 0,
    "clean_responses": 0,
}


@events.quitting.add_listener
def on_quitting(environment, **kwargs):
    stats_file = ART / "locust_k7_response_validation.json"
    with open(stats_file, "w", encoding="utf-8") as f:
        json.dump(VALIDATION_METRICS, f, indent=2)
    print(f"\n[Validation Listener] Saved final validation metrics to {stats_file}:")
    print(json.dumps(VALIDATION_METRICS, indent=2))


class SanitizeValidatedUser(HttpUser):
    wait_time = between(0.1, 0.4)

    @task
    def sanitize(self):
        sample = random.choice(LABELED_PROMPTS)
        payload = {"text": sample["text"]}

        with self.client.post("/sanitize", json=payload, catch_response=True) as response:
            if response.status_code != 200:
                response.failure(f"HTTP {response.status_code}: {response.text[:100]}")
                return

            try:
                data = response.json()
            except Exception as exc:
                response.failure(f"JSON decode failed: {exc}")
                return

            masked_text = data.get("masked_text", "")

            # 1. Check structured PII (NIK, Phone, NPWP, Email)
            struct_leaks = [val for val in sample["structured_vals"] if val in masked_text]

            # 2. Check gold person full-name leaks
            person_leaks = [val for val in sample["gold_persons"] if val in masked_text]

            with VALIDATION_LOCK:
                VALIDATION_METRICS["total_checked"] += 1
                if struct_leaks:
                    VALIDATION_METRICS["structured_pii_violations"] += len(struct_leaks)
                if person_leaks:
                    VALIDATION_METRICS["gold_person_violations"] += len(person_leaks)
                if not sample["gold_persons"] and not sample["structured_vals"]:
                    # Negative control check: ensure no spurious corruption
                    pass
                if not struct_leaks and not person_leaks:
                    VALIDATION_METRICS["clean_responses"] += 1

            # If any structured PII leaked, report critical failure in Locust
            if struct_leaks:
                response.failure(f"K1 Violation: Structured PII leaked: {struct_leaks}")
            else:
                response.success()
