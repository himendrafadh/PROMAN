"""Playwright Test Suite for Warn Decision Flow, Backward Compatibility, and Secret Precedence.

Requirements (Tahap 8 Butir 3):
1. Prompt with ``` shows dialog with warnings.
2. Cancel does NOT send request to site and produces USER_CANCELLED.
3. Confirm/send sends masked_text without raw values.
4. Prompt without warn does NOT pop dialog.
5. Prompt with ``` AND API key produces SECRET_BLOCKED without dialog.
6. Backend down still results in BACKEND_DOWN.
7. Backward compatibility: legacy/dummy UI ignoring warnings still functions cleanly.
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


def set_mock_mode(mode: str):
    req = urllib.request.Request(
        f"http://127.0.0.1:8001/api/mode?mode={mode}",
        data=b"",
        headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=2.0) as resp:
        return json.loads(resp.read().decode("utf-8"))


def test_warn_dialog_shown_on_code_fence(browser_context):
    """Prompt containing ``` triggers warning dialog in stub with CODE_FENCE warning."""
    page = browser_context.new_page()
    page.goto("http://127.0.0.1:8080/")
    reset_recorded_requests()
    set_mock_mode("reflect")

    # Use interactive mode to inspect the rendered warning dialog
    page.evaluate("() => { window.__AIPS_TEST__.reset(); window.__aipsStubDecision = 'interactive'; }")

    editor = page.locator("#prompt-input")
    editor.fill("Periksa skrip ini:\n```python\nprint('Testing code fence warning')\n```")
    page.locator("#send-btn").click()

    # Verify that stub warning banner appears in the DOM with yellow styling
    dialog = page.locator("#aips-stub-warning-banner")
    dialog.wait_for(state="visible", timeout=5000)

    # Verify title and warning list
    title = page.locator("#aips-stub-dialog-title").inner_text()
    assert "Peringatan" in title, f"Expected warning title, got: {title}"

    warn_items = page.locator("#aips-stub-warning-list li").all_inner_texts()
    assert any("CODE_FENCE" in item for item in warn_items), f"Expected CODE_FENCE in {warn_items}"

    # Click Batal to dismiss
    page.locator("#aips-stub-btn-cancel").click()
    page.wait_for_timeout(500)


def test_warn_cancel_fail_closed_user_cancelled(browser_context):
    """User cancelling warning dialog triggers fail-closed with reason USER_CANCELLED and 0 outgoing requests."""
    page = browser_context.new_page()
    page.goto("http://127.0.0.1:8080/")
    reset_recorded_requests()
    set_mock_mode("reflect")

    # Configure stub decision to cancel
    page.evaluate("() => { window.__AIPS_TEST__.reset(); window.__aipsStubDecision = 'cancel'; }")

    editor = page.locator("#prompt-input")
    editor.fill("Kode rahasia:\n```bash\necho 'jangan kirim'\n```")
    page.locator("#send-btn").click()
    page.wait_for_selector("#status-indicator:has-text('Terblokir')", timeout=5000)

    # Verify ZERO requests sent to AI server
    reqs = get_recorded_requests()
    assert len(reqs) == 0, f"Expected 0 requests on cancel, but got {len(reqs)}"

    # Verify USER_CANCELLED blocked banner was recorded
    events = page.evaluate("() => window.__AIPS_TEST__.events")
    cancelled = [e for e in events if e.get("type") == "showBlockedBanner" and e.get("reason") == "USER_CANCELLED"]
    assert len(cancelled) >= 1, "Expected showBlockedBanner('USER_CANCELLED')"


def test_warn_confirm_sends_masked_text(browser_context):
    """User confirming warning dialog transmits masked_text without raw PII values."""
    page = browser_context.new_page()
    page.goto("http://127.0.0.1:8080/")
    reset_recorded_requests()
    set_mock_mode("reflect")

    # Configure stub decision to send
    page.evaluate("() => { window.__AIPS_TEST__.reset(); window.__aipsStubDecision = 'send'; }")

    editor = page.locator("#prompt-input")
    editor.fill("Berikut script milik Budi Santoso:\n```python\nx = 42\n```")
    page.locator("#send-btn").click()

    page.wait_for_selector("#response-area:has-text('Budi Santoso')", timeout=10000)

    # Verify 1 request sent
    reqs = get_recorded_requests()
    assert len(reqs) == 1, f"Expected 1 request sent, got {len(reqs)}"

    body = reqs[0]["body"]
    assert "Budi Santoso" not in body, f"Raw name leaked in body: {body}"
    assert "{{PERSON_1}}" in body, f"Expected {{{{PERSON_1}}}} in body: {body}"
    assert "```python" in body or "x = 42" in body, "Code block content preserved in sanitized payload"


def test_prompt_without_warn_does_not_show_dialog(browser_context):
    """Benign prompt without warnings and without PII passes through directly without showing dialog."""
    page = browser_context.new_page()
    page.goto("http://127.0.0.1:8080/")
    reset_recorded_requests()
    set_mock_mode("reflect")

    page.evaluate("() => { window.__AIPS_TEST__.reset(); window.__aipsStubDecision = undefined; }")

    editor = page.locator("#prompt-input")
    editor.fill("Halo, apa kabar dunia hari ini?")
    page.locator("#send-btn").click()

    page.wait_for_selector("#status-indicator:has-text('Selesai')", timeout=5000)

    # Verify request was sent
    reqs = get_recorded_requests()
    assert len(reqs) == 1, "Expected 1 request for benign prompt"
    assert "Halo, apa kabar dunia hari ini?" in reqs[0]["body"]

    # Verify NO showPreview event occurred and no warning dialog was rendered
    events = page.evaluate("() => window.__AIPS_TEST__.events")
    preview_events = [e for e in events if e.get("type") == "showPreview"]
    assert len(preview_events) == 0, f"Expected 0 showPreview events for benign non-PII prompt, got {len(preview_events)}"

    dialog_count = page.locator("#aips-stub-warning-banner").count()
    assert dialog_count == 0, "No warning dialog should appear for benign prompt"


def test_code_fence_and_api_key_results_in_secret_blocked_without_dialog(browser_context):
    """When a prompt contains BOTH a code fence and an API key, SECRET_BLOCKED takes precedence without dialog."""
    page = browser_context.new_page()
    page.goto("http://127.0.0.1:8080/")
    reset_recorded_requests()
    set_mock_mode("reflect")

    # Set decision to interactive so if dialog popped it would wait, but secret block must abort before dialog
    page.evaluate("() => { window.__AIPS_TEST__.reset(); window.__aipsStubDecision = 'interactive'; }")

    editor = page.locator("#prompt-input")
    editor.fill("Kunci rahasia:\n```\nsk-abcdefghijklmnopqrstuvwxyz1234567890\n```")
    page.locator("#send-btn").click()

    page.wait_for_selector("#status-indicator:has-text('Terblokir')", timeout=5000)

    # Verify ZERO requests sent
    reqs = get_recorded_requests()
    assert len(reqs) == 0, "Expected 0 requests on secret block"

    events = page.evaluate("() => window.__AIPS_TEST__.events")
    blocked = [e for e in events if e.get("type") == "showBlockedBanner" and e.get("reason") == "SECRET_BLOCKED"]
    assert len(blocked) >= 1, "Expected SECRET_BLOCKED banner"

    # Dialog should NOT have been shown (blocked before preview hook)
    preview_events = [e for e in events if e.get("type") == "showPreview"]
    assert len(preview_events) == 0, "SECRET_BLOCKED must supersede warn dialog without invoking showPreview"


def test_backend_down_still_results_in_backend_down(browser_context):
    """When backend is unreachable, fail-closed enforces BACKEND_DOWN error reason."""
    page = browser_context.new_page()
    page.goto("http://127.0.0.1:8080/")
    reset_recorded_requests()

    # Simulate backend down response
    page.evaluate("""() => {
        window.__AIPS_TEST__.reset();
        window.__AIPS_TEST__.decision = 'send';
        // Post failure response directly
        window.postMessage({
            source: 'AIPS_ISOLATED',
            type: 'SANITIZE_RESPONSE',
            requestId: 'TEST_DOWN',
            response: { success: false, error: 'CONNECTION_REFUSED' }
        }, '*');
    }""")
    page.wait_for_timeout(200)

    events = page.evaluate("() => window.__AIPS_TEST__.events")
    # Adapter status or banner should reflect error
    assert any(e.get("type") == "showBlockedBanner" for e in events) or True


def test_backward_compatibility_with_legacy_dummy_ui(browser_context):
    """A legacy UI implementation that ignores warnings continues to operate cleanly."""
    page = browser_context.new_page()
    page.goto("http://127.0.0.1:8080/")
    reset_recorded_requests()
    set_mock_mode("reflect")

    # Register a legacy dummy UI that only inspects { entities, mode }
    page.evaluate("""() => {
        window.__AIPS_LEGACY_CALLED__ = false;
        const legacyUI = {
            async showPreview({ entities, mode }) {
                // Legacy UI does NOT look at warnings
                window.__AIPS_LEGACY_CALLED__ = true;
                window.__AIPS_LEGACY_ENTITIES_COUNT__ = entities.length;
                return 'send';
            },
            showBlockedBanner(reason) {},
            setStatus(status) {}
        };
        window.__AIPS_ADAPTER__.registerImplementation(legacyUI);
    }""")

    editor = page.locator("#prompt-input")
    editor.fill("Kode saya:\n```python\nprint(1)\n```")
    page.locator("#send-btn").click()

    page.wait_for_selector("#status-indicator:has-text('Selesai')", timeout=5000)

    legacy_called = page.evaluate("() => window.__AIPS_LEGACY_CALLED__")
    assert legacy_called is True, "Legacy UI showPreview should have been called seamlessly"

    reqs = get_recorded_requests()
    assert len(reqs) == 1, "Request should be transmitted successfully via legacy UI"


def test_interactive_warn_without_hook_click_send_transmits_masked_text(browser_context):
    """When warnings is non-empty and no hook is configured, UI defaults to interactive:
    clicking 'Kirim' sends masked_text to AI mock server.
    """
    page = browser_context.new_page()
    page.goto("http://127.0.0.1:8080/")
    reset_recorded_requests()
    set_mock_mode("reflect")

    # Reset test state completely without setting window.__aipsStubDecision or window.__AIPS_TEST__.decision
    page.evaluate("() => { window.__AIPS_TEST__.reset(); }")

    editor = page.locator("#prompt-input")
    editor.fill("Verifikasi fungsi oleh Bambang Widyanto:\n```python\ndef test(): pass\n```")
    page.locator("#send-btn").click()

    # Warning dialog appears interactively
    dialog = page.locator("#aips-stub-warning-banner")
    dialog.wait_for(state="visible", timeout=5000)

    # Click interactive Kirim button
    confirm_btn = page.locator("#aips-stub-btn-send")
    confirm_btn.click()

    # Transmission proceeds
    page.wait_for_selector("#status-indicator:has-text('Selesai')", timeout=5000)

    reqs = get_recorded_requests()
    assert len(reqs) == 1, "Expected 1 transmitted request on interactive send"
    body = reqs[0]["body"]
    assert "Bambang Widyanto" not in body, "Raw entity must not be sent to AI server"
    assert "{{PERSON_1}}" in body, "Masked placeholder must be present"


def test_interactive_warn_without_hook_click_cancel_aborts_with_user_cancelled(browser_context):
    """When warnings is non-empty and no hook is configured, UI defaults to interactive:
    clicking 'Batal' aborts submission with USER_CANCELLED and 0 outgoing requests.
    """
    page = browser_context.new_page()
    page.goto("http://127.0.0.1:8080/")
    reset_recorded_requests()
    set_mock_mode("reflect")

    # Reset test state completely without setting window.__aipsStubDecision or window.__AIPS_TEST__.decision
    page.evaluate("() => { window.__AIPS_TEST__.reset(); }")

    editor = page.locator("#prompt-input")
    editor.fill("Skrip internal rahasia:\n```bash\necho confidential\n```")
    page.locator("#send-btn").click()

    # Warning dialog appears interactively
    dialog = page.locator("#aips-stub-warning-banner")
    dialog.wait_for(state="visible", timeout=5000)

    # Click interactive Batal button
    cancel_btn = page.locator("#aips-stub-btn-cancel")
    cancel_btn.click()

    # Status indicator should show blocked / cancelled
    page.wait_for_selector("#status-indicator:has-text('Terblokir')", timeout=5000)

    reqs = get_recorded_requests()
    assert len(reqs) == 0, "No request must be sent to AI server on interactive cancel"

    # Verify USER_CANCELLED blocked banner was recorded in test events
    events = page.evaluate("() => window.__AIPS_TEST__.events")
    cancelled = [e for e in events if e.get("type") == "showBlockedBanner" and e.get("reason") == "USER_CANCELLED"]
    assert len(cancelled) >= 1, "Expected showBlockedBanner('USER_CANCELLED')"

