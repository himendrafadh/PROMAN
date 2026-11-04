"""
Playwright and Diagnostic Test Suite for Draft Alignment (Stage 2).
New tests for items A1-A9 and Blok B.
Does NOT modify or replace tests/test_extension.py.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
import re
import urllib.parse
import urllib.request
import pytest

ROOT = Path(__file__).resolve().parents[1]
ART_DIR = ROOT / "eval" / "ner_diagnosis" / "artifacts"


def wilson_ci(k: int, n: int, z: float = 1.95996) -> tuple[float, float]:
    """Calculates Wilson Score 95% Confidence Interval."""
    if n == 0:
        return 0.0, 0.0
    p = k / n
    denom = 1 + (z**2 / n)
    center = (p + (z**2 / (2 * n))) / denom
    spread = (z * math.sqrt((p * (1 - p) / n) + (z**2 / (4 * n**2)))) / denom
    lower = max(0.0, center - spread)
    upper = min(1.0, center + spread)
    return lower * 100.0, upper * 100.0


def get_recorded_requests() -> list[dict]:
    with urllib.request.urlopen("http://127.0.0.1:8001/api/requests", timeout=2.0) as resp:
        return json.loads(resp.read().decode("utf-8"))


def reset_recorded_requests():
    req = urllib.request.Request("http://127.0.0.1:8001/api/reset", data=b"{}", headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=2.0) as resp:
        return json.loads(resp.read().decode("utf-8"))


def set_mock_mode(mode: str):
    req = urllib.request.Request(f"http://127.0.0.1:8001/api/mode?mode={mode}", data=b"", headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=2.0) as resp:
        return json.loads(resp.read().decode("utf-8"))


# =============================================================================
# A1. DOM Observer Editor Guard Test
# =============================================================================
def test_a1_dom_observer_skips_editable_elements(browser_context):
    """Verifies that MutationObserver and scanAndRestoreDOM DO NOT modify text
    inside textarea, input, or [contenteditable] elements, but DO restore normal DOM nodes.
    """
    page = browser_context.new_page()
    page.goto("http://127.0.0.1:8080/")

    # Setup mapping in in-memory conversation state
    page.evaluate('''() => {
        window.__AIPS_CONVERSATION_STATE__.placeholderToOriginal.set("{{PERSON_1}}", "Budi Santoso");
    }''')

    # Inject test elements into the page
    page.evaluate('''() => {
        const container = document.createElement("div");
        container.id = "test-guard-container";
        container.innerHTML = `
            <div id="guard-normal">Halo {{PERSON_1}} dari normal div</div>
            <textarea id="guard-textarea">Draft di textarea: {{PERSON_1}}</textarea>
            <input id="guard-input" type="text" value="Draft di input: {{PERSON_1}}">
            <div id="guard-contenteditable" contenteditable="true">Draft di contenteditable: {{PERSON_1}}</div>
            <div contenteditable="true">
                <p id="guard-nested-editable">Nested p di editable: {{PERSON_1}}</p>
            </div>
        `;
        document.body.appendChild(container);
    }''')

    # Wait for MutationObserver to fire and process
    page.wait_for_timeout(300)

    # Check normal div: must be restored
    normal_text = page.locator("#guard-normal").inner_text()
    assert normal_text == "Halo Budi Santoso dari normal div", f"Normal element should be restored! Got: {normal_text}"

    # Check textarea: must NOT be restored
    textarea_val = page.locator("#guard-textarea").input_value()
    assert textarea_val == "Draft di textarea: {{PERSON_1}}", f"Textarea should NOT be restored! Got: {textarea_val}"

    # Check input: must NOT be restored
    input_val = page.locator("#guard-input").input_value()
    assert input_val == "Draft di input: {{PERSON_1}}", f"Input should NOT be restored! Got: {input_val}"

    # Check contenteditable: must NOT be restored
    ce_text = page.locator("#guard-contenteditable").inner_text()
    assert ce_text == "Draft di contenteditable: {{PERSON_1}}", f"Contenteditable should NOT be restored! Got: {ce_text}"

    # Check nested element inside contenteditable: must NOT be restored
    nested_ce_text = page.locator("#guard-nested-editable").inner_text()
    assert nested_ce_text == "Nested p di editable: {{PERSON_1}}", f"Nested contenteditable element should NOT be restored! Got: {nested_ce_text}"


# =============================================================================
# A2. Storage Switch: aips_enabled (Mode A Passthrough)
# =============================================================================
def test_a2_passthrough_switch_aips_enabled(browser_context):
    """A2: aips_enabled=false passes requests through 100% untouched:
    - No prompt rewrite
    - No /sanitize backend call
    - No restoration
    Toggle takes effect on next request without page reload.
    """
    page = browser_context.new_page()
    page.goto("http://127.0.0.1:8080/")
    set_mock_mode("reflect")
    editor = page.locator("#prompt-input")

    # 1. Start with aips_enabled = false (Mode A)
    page.evaluate("() => { window.postMessage({ source: 'AIPS_ISOLATED', type: 'SET_ENABLED_MODE', enabled: false }, '*'); }")
    page.wait_for_timeout(150)

    reset_recorded_requests()
    pii_prompt = "Verifikasi identitas Bapak Budi Santoso dengan NIK 3171012345678901"
    editor.fill(pii_prompt)
    page.locator("#send-btn").click()
    page.wait_for_selector("#status-indicator:has-text('Selesai')", timeout=10000)

    reqs = get_recorded_requests()
    assert len(reqs) == 1
    # Outgoing body must be completely raw and unmodified
    assert pii_prompt in reqs[0]["body"]
    assert "{{PERSON_1}}" not in reqs[0]["body"]
    assert "{{NIK_1}}" not in reqs[0]["body"]

    # 2. Toggle to aips_enabled = true (Mode B) on next request without page reload
    page.evaluate("() => { window.postMessage({ source: 'AIPS_ISOLATED', type: 'SET_ENABLED_MODE', enabled: true }, '*'); }")
    page.wait_for_timeout(150)

    reset_recorded_requests()
    editor.fill("Verifikasi ulang Bapak Hendra Kusuma dengan NIK 3271012345678902")
    page.locator("#send-btn").click()
    page.wait_for_selector("#status-indicator:has-text('Selesai')", timeout=10000)

    reqs2 = get_recorded_requests()
    assert len(reqs2) == 1
    # Outgoing body must now be sanitized!
    assert "Hendra Kusuma" not in reqs2[0]["body"]
    assert "3271012345678902" not in reqs2[0]["body"]
    assert "{{PERSON_1}}" in reqs2[0]["body"]
    assert "{{NIK_1}}" in reqs2[0]["body"]


# =============================================================================
# A2b. Storage Switch: aips_restore (Mode B-ketat)
# =============================================================================
def test_a2b_restore_switch_mode_b_strict(browser_context):
    """A2b: aips_enabled=true and aips_restore=false (Mode B-ketat):
    - Sanitization, prompt rewriting, and consistent placeholder numbering ACTIVE.
    - Stream desanitization and DOM restoration COMPLETELY INACTIVE.
    - Outgoing body clean (masked).
    - Reflected response contains raw placeholders in response area.
    - Dynamic toggle takes effect on next request.
    - aips_enabled=false overrides aips_restore.
    """
    page = browser_context.new_page()
    page.goto("http://127.0.0.1:8080/")
    set_mock_mode("reflect")
    editor = page.locator("#prompt-input")

    # 1. Mode B-ketat: enabled=true, restore=false
    page.evaluate("""() => {
        window.postMessage({ source: 'AIPS_ISOLATED', type: 'SET_CONFIG', debug: false, enabled: true, restore: false }, '*');
    }""")
    page.wait_for_timeout(150)

    reset_recorded_requests()
    editor.fill("Halo nama saya Siti Aminah dengan NIK 3371012345678903")
    page.locator("#send-btn").click()
    page.wait_for_selector("#status-indicator:has-text('Selesai')", timeout=10000)

    # A. Outgoing request must be sanitized
    reqs = get_recorded_requests()
    assert len(reqs) == 1
    assert "Siti Aminah" not in reqs[0]["body"]
    assert "3371012345678903" not in reqs[0]["body"]
    assert "{{PERSON_1}}" in reqs[0]["body"]

    # B. Reflected response must NOT be restored (retains raw placeholder)
    reply_text = page.locator("#response-area").inner_text()
    assert "{{PERSON_1}}" in reply_text
    assert "Siti Aminah" not in reply_text

    # C. DOM observer must NOT restore any newly injected elements
    page.evaluate("""() => {
        const d = document.createElement('div');
        d.id = 'test-unrestored-dom';
        d.innerText = 'Teks DOM: {{PERSON_1}}';
        document.body.appendChild(d);
    }""")
    page.wait_for_timeout(200)
    dom_text = page.locator("#test-unrestored-dom").inner_text()
    assert dom_text == "Teks DOM: {{PERSON_1}}"

    # 2. Toggle to Mode B: restore=true
    page.evaluate("""() => {
        window.postMessage({ source: 'AIPS_ISOLATED', type: 'SET_RESTORE_MODE', restore: true }, '*');
    }""")
    page.wait_for_timeout(150)

    reset_recorded_requests()
    editor.fill("Halo kawan baru Joko Anwar")
    page.locator("#send-btn").click()
    page.wait_for_selector("#status-indicator:has-text('Selesai')", timeout=10000)

    # Outgoing sanitized
    reqs2 = get_recorded_requests()
    assert "Joko Anwar" not in reqs2[0]["body"]
    assert "{{PERSON_2}}" in reqs2[0]["body"]

    # Stream desanitization ACTIVE: response area restored to original name
    reply_text2 = page.locator("#response-area").inner_text()
    assert "Joko Anwar" in reply_text2

    # 3. Verify that aips_enabled=false overrides aips_restore=true (Passthrough wins)
    page.evaluate("""() => {
        window.postMessage({ source: 'AIPS_ISOLATED', type: 'SET_CONFIG', debug: false, enabled: false, restore: true }, '*');
    }""")
    page.wait_for_timeout(150)

    reset_recorded_requests()
    raw_prompt = "Prompt mentah tanpa sanitasi sama sekali: Rina Melati"
    editor.fill(raw_prompt)
    page.locator("#send-btn").click()
    page.wait_for_selector("#status-indicator:has-text('Selesai')", timeout=10000)

    reqs3 = get_recorded_requests()
    assert raw_prompt in reqs3[0]["body"]
