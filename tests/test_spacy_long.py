"""Test spaCy engine segmentation handling for long prompts (>500 characters).

Verifies that spaCy with prompts 600, 1000, and 2000 characters returns HTTP 200
and valid response structure (original_text, masked_text, placeholder_map),
preventing TypeError: 'NoneType' object is not callable when pipe is None.
"""

import json
import os
import subprocess
import sys
import pytest


@pytest.mark.parametrize("length", [600, 1000, 2000])
def test_spacy_long_prompt(length):
    """Executes a request with NER_ENGINE=spacy for given prompt length in isolated process."""
    runner_code = f"""
import os
import json
from fastapi.testclient import TestClient

os.environ["NER_ENGINE"] = "spacy"
import main

client = TestClient(main.app)
base_sentence = "Budi Santoso tinggal di Jakarta dan bekerja di kantor pusat. "
prompt = (base_sentence * 60)[:{length}]

resp = client.post("/sanitize", json={{"text": prompt}})
assert resp.status_code == 200, f"Status code is {{resp.status_code}}, body: {{resp.text}}"
data = resp.json()

assert "original_text" in data
assert "masked_text" in data
assert "placeholder_map" in data
assert data["original_text"] == prompt
assert isinstance(data["placeholder_map"], dict)
assert len(data["placeholder_map"]) > 0
assert "{{{{PERSON_1}}}}" in data["masked_text"]
print("TEST_OK")
"""
    result = subprocess.run(
        [sys.executable, "-c", runner_code],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, f"Subprocess failed with stderr:\n{result.stderr}\nstdout:\n{result.stdout}"
    assert "TEST_OK" in result.stdout
