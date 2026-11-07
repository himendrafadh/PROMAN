"""Tests for Multi-Turn Interception & Writing Card Desanitization (Scenario S8).

Verifies fixes for:
1. Bug F3 (Fail-Open Multi-Turn):
   - Turn 1: Initial conversation turn is intercepted and sanitized.
   - Turn 2: Subsequent turn in the same conversation (with conversation_id and parent_message_id UUID),
     under conditions where DOM editor is cleared before fetch and/or fetch is called with a Request object
     (fetch(new Request(url, init))), MUST NOT fail-open. Raw PII values MUST NOT leak to AI Server.
   - Turn 3: After SPA navigation or page reload to /c/<id>, prompts must continue to be sanitized.
   - Negative tests: API keys sent in Turn 2 must be blocked (SECRET_BLOCKED), and backend failure
     must fail-closed (BACKEND_DOWN), never leaking to AI Server.
2. Bug F2 (Writing Cards & SSE JSON-Patch Restoration):
   - SSE streams emitting event: delta JSON-patch with placeholders split across chunks must restore cleanly.
   - Responses rendered in artifact/card components with contenteditable="true" (e.g. ProseMirror writing cards)
     must be restored by DOM observer and NOT rejected as user input editors.
"""

from __future__ import annotations

import json
from pathlib import Path
import urllib.request
import pytest

ROOT = Path(__file__).resolve().parents[1]


def get_recorded_requests() -> list[dict]:
    with urllib.request.urlopen("http://127.0.0.1:8001/api/requests", timeout=2.0) as resp:
        return json.loads(resp.read().decode("utf-8"))


def reset_recorded_requests():
    req = urllib.request.Request(
        "http://127.0.0.1:8001/api/reset",
        data=b"{}",
        headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=2.0) as resp:
        return json.loads(resp.read().decode("utf-8"))


def setup_chatgpt_page(page, url="http://127.0.0.1:8080/chatgpt"):
    """Navigates to mock ChatGPT page and initializes test hooks."""
    page.goto(url)
    reset_recorded_requests()
    page.evaluate("""() => {
        window.__AIPS_ENABLED__ = true;
        window.__AIPS_RESTORE__ = true;
        window.__aipsStubDecision = 'send';
        window.__AIPS_TEST__ = window.__AIPS_TEST__ || { events: [] };
        window.__AIPS_TEST__.decision = 'send';
    }""")


def execute_turn_js(page, text: str, **kwargs) -> dict:
    """Executes a chat turn through the page's executeTurn helper."""
    opts = {"text": text, **kwargs}
    return page.evaluate("async (opts) => await window.executeTurn(opts)", opts)


def test_multiturn_chatgpt_turn1_and_turn2_no_fail_open(browser_context):
    """Bug F3: Turn 2 with cleared editor and fetch(Request) MUST NOT leak raw PII to Mock AI Server."""
    page = browser_context.new_page()
    setup_chatgpt_page(page, "http://127.0.0.1:8080/chatgpt")

    turn1_prompt = "Halo, saya Budi Santoso dengan email budi@example.com dan NIK 3171012345670001."
    budi_name = "Budi Santoso"
    budi_email = "budi@example.com"
    budi_nik = "3171012345670001"

    # Turn 1: Standard first message
    page.fill("#prompt-textarea", turn1_prompt)
    res1 = execute_turn_js(
        page,
        turn1_prompt,
        clearBeforeFetch=False,
        useRequestObject=False,
        conversationId=None,
        parentMessageId="client-created-root"
    )
    assert not res1.get("blocked"), f"Turn 1 should not be blocked: {res1}"

    reqs1 = get_recorded_requests()
    assert len(reqs1) == 1, f"Expected 1 recorded request after Turn 1, got {len(reqs1)}"
    body1 = reqs1[0]["body"]
    assert budi_name not in body1, "Turn 1: Raw name leaked to AI Server!"
    assert budi_email not in body1, "Turn 1: Raw email leaked to AI Server!"
    assert budi_nik not in body1, "Turn 1: Raw NIK leaked to AI Server!"
    assert "{{PERSON_1}}" in body1, "Turn 1: Missing {{PERSON_1}} placeholder"
    assert "{{EMAIL_1}}" in body1, "Turn 1: Missing {{EMAIL_1}} placeholder"
    assert "{{NIK_1}}" in body1, "Turn 1: Missing {{NIK_1}} placeholder"

    # Turn 2: Same conversation, editor cleared before fetch, fetch called with Request object
    turn2_prompt = "Lanjutkan data Siti Aminah dengan email siti@example.com dan NIK 3201012345670002."
    siti_name = "Siti Aminah"
    siti_email = "siti@example.com"
    siti_nik = "3201012345670002"

    page.fill("#prompt-textarea", turn2_prompt)
    res2 = execute_turn_js(
        page,
        turn2_prompt,
        clearBeforeFetch=True,  # Simulates ChatGPT clearing textarea before fetch
        useRequestObject=True,  # Simulates fetch(new Request(url, init))
        conversationId="conv-synth-001",
        parentMessageId="11111111-2222-3333-4444-555555555555"
    )
    assert not res2.get("blocked"), f"Turn 2 should not be blocked: {res2}"

    reqs2 = get_recorded_requests()
    assert len(reqs2) == 2, f"Expected 2 recorded requests after Turn 2, got {len(reqs2)}"
    body2 = reqs2[1]["body"]

    # CRITICAL SECURITY ASSERTION (Fails on v8.2.2-final due to Bug F3 fail-open):
    assert siti_name not in body2, "BUG F3 (FAIL-OPEN): Raw name leaked to AI Server on Turn 2!"
    assert siti_email not in body2, "BUG F3 (FAIL-OPEN): Raw email leaked to AI Server on Turn 2!"
    assert siti_nik not in body2, "BUG F3 (FAIL-OPEN): Raw NIK leaked to AI Server on Turn 2!"

    # Placeholders must be present and sequentially scoped in conversation
    assert "{{PERSON_2}}" in body2, "Turn 2: Expected {{PERSON_2}} placeholder in body"
    assert "{{EMAIL_2}}" in body2, "Turn 2: Expected {{EMAIL_2}} placeholder in body"
    assert "{{NIK_2}}" in body2, "Turn 2: Expected {{NIK_2}} placeholder in body"


def test_multiturn_turn3_after_page_reload(browser_context):
    """Bug F3: Navigation to /c/<id> and page reload must maintain sanitization."""
    page = browser_context.new_page()
    setup_chatgpt_page(page, "http://127.0.0.1:8080/c/conv-synth-001")

    turn3_prompt = "Tambahkan kontak Joko Widodo dengan email joko@example.com dan NIK 3301012345670003."
    joko_name = "Joko Widodo"
    joko_email = "joko@example.com"
    joko_nik = "3301012345670003"

    page.fill("#prompt-textarea", turn3_prompt)
    res3 = execute_turn_js(
        page,
        turn3_prompt,
        clearBeforeFetch=True,
        useRequestObject=True,
        conversationId="conv-synth-001",
        parentMessageId="22222222-3333-4444-5555-666666666666"
    )
    assert not res3.get("blocked"), f"Turn 3 should not be blocked: {res3}"

    reqs = get_recorded_requests()
    assert len(reqs) == 1, f"Expected 1 recorded request for Turn 3, got {len(reqs)}"
    body = reqs[0]["body"]

    assert joko_name not in body, "BUG F3: Raw name leaked on Turn 3 post-reload!"
    assert joko_email not in body, "BUG F3: Raw email leaked on Turn 3 post-reload!"
    assert joko_nik not in body, "BUG F3: Raw NIK leaked on Turn 3 post-reload!"


def test_multiturn_negative_api_key_must_be_blocked(browser_context):
    """Bug F3 Negative: Secret API_KEY on Turn 2 must trigger SECRET_BLOCKED and NOT leak to AI Server."""
    page = browser_context.new_page()
    setup_chatgpt_page(page, "http://127.0.0.1:8080/chatgpt")

    # Turn 1: Normal prompt
    execute_turn_js(
        page,
        "Halo, saya Budi Santoso",
        clearBeforeFetch=False,
        useRequestObject=False
    )
    reset_recorded_requests()

    # Turn 2: Contains Anthropic synthetic API key
    secret_key = "sk-ant-api03-abcdef1234567890abcdef1234567890abcdef1234567890"
    turn2_secret_prompt = f"Gunakan kredensial ini: {secret_key}"

    page.fill("#prompt-textarea", turn2_secret_prompt)
    res2 = execute_turn_js(
        page,
        turn2_secret_prompt,
        clearBeforeFetch=True,
        useRequestObject=True,
        conversationId="conv-synth-001",
        parentMessageId="33333333-4444-5555-6666-777777777777"
    )

    # Must be blocked fail-closed
    assert res2.get("blocked") is True, "Turn 2 containing API_KEY MUST be blocked!"
    reqs = get_recorded_requests()
    assert len(reqs) == 0, f"BUG F3: API key leaked to AI Server! Recorded: {reqs}"


def test_multiturn_negative_backend_down_must_fail_closed(browser_context):
    """Bug F3 Negative: When backend fails on Turn 2, request MUST fail-closed (0 requests to AI Server)."""
    page = browser_context.new_page()
    setup_chatgpt_page(page, "http://127.0.0.1:8080/chatgpt")

    # Turn 1: Normal prompt
    execute_turn_js(
        page,
        "Halo Budi Santoso",
        clearBeforeFetch=False,
        useRequestObject=False
    )
    reset_recorded_requests()

    # Turn 2: Simulate backend down via postMessage interceptor error
    page.evaluate("""() => {
        window.addEventListener("message", (event) => {
            if (event.source !== window || !event.data) return;
            const { source, type, requestId } = event.data;
            if (source === "AIPS_MAIN" && type === "SANITIZE_REQUEST") {
                // Post immediate network error response
                window.postMessage({
                    source: "AIPS_ISOLATED",
                    type: "SANITIZE_RESPONSE",
                    requestId: requestId,
                    response: { success: false, error: "ECONNREFUSED" }
                }, "*");
            }
        }, true);
    }""")

    turn2_prompt = "Data sensitif Siti Aminah dengan NIK 3201012345670002"
    page.fill("#prompt-textarea", turn2_prompt)
    res2 = execute_turn_js(
        page,
        turn2_prompt,
        clearBeforeFetch=True,
        useRequestObject=True,
        conversationId="conv-synth-001",
        parentMessageId="44444444-5555-6666-7777-888888888888"
    )

    # Must be blocked fail-closed
    assert res2.get("blocked") is True, "Turn 2 with backend down MUST fail-closed!"
    reqs = get_recorded_requests()
    assert len(reqs) == 0, f"BUG F3: Request leaked to AI Server during backend down! Recorded: {reqs}"


def test_writing_card_and_sse_json_patch_restoration(browser_context):
    """Bug F2: SSE JSON-patch with boundary-split placeholders and contenteditable Writing Card."""
    page = browser_context.new_page()
    setup_chatgpt_page(page, "http://127.0.0.1:8080/chatgpt")

    prompt = "Buatkan kartu tulisan resmi untuk Budi Santoso, email budi@example.com dan NIK 3171012345670001."
    budi_name = "Budi Santoso"
    budi_email = "budi@example.com"
    budi_nik = "3171012345670001"

    page.fill("#prompt-textarea", prompt)
    res = execute_turn_js(
        page,
        prompt,
        clearBeforeFetch=False,
        useRequestObject=False,
        mode="sse_delta"  # Triggers mock SSE stream with split delta chunks & writing_blocks
    )

    assert not res.get("blocked"), f"Stream request failed: {res}"

    # Wait for completion
    page.wait_for_selector("#status-indicator:has-text('Completed')", timeout=10000)

    # Check response-area (assembled from event: delta JSON-patch with split placeholders)
    response_text = page.locator("#response-area").inner_text()
    assert "{{PER" not in response_text, "Boundary-split {{PER was not restored in response stream!"
    assert "SON_1}}" not in response_text, "Boundary-split SON_1}} was not restored in response stream!"
    assert budi_name in response_text, f"Expected '{budi_name}' in response stream, got: {response_text}"
    assert budi_email in response_text, f"Expected '{budi_email}' in response stream, got: {response_text}"
    assert budi_nik in response_text, f"Expected '{budi_nik}' in response stream, got: {response_text}"

    # Check writing-card-area (<div class="writing-card ProseMirror" contenteditable="true">)
    # Simulate insertion of placeholder into writing card DOM (or rendering from model output)
    page.evaluate("""() => {
        const card = document.getElementById("writing-card-area");
        card.innerText = "Draf kontrak resmi untuk {{PERSON_1}} dengan NIK {{NIK_1}}.";
    }""")
    page.wait_for_timeout(300)

    writing_card_text = page.locator("#writing-card-area").inner_text()
    # CRITICAL BUG F2 ASSERTION (Fails on v8.2.2-final because isInsideEditable() rejects it):
    assert "{{PERSON_1}}" not in writing_card_text, "BUG F2: {{PERSON_1}} remains unrestored in Writing Card DOM!"
    assert "{{NIK_1}}" not in writing_card_text, "BUG F2: {{NIK_1}} remains unrestored in Writing Card DOM!"
    assert budi_name in writing_card_text, f"Expected '{budi_name}' restored in Writing Card, got: {writing_card_text}"
    assert budi_nik in writing_card_text, f"Expected '{budi_nik}' restored in Writing Card, got: {writing_card_text}"
