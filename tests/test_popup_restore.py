"""Popup bridge, manual response restore and SPA-navigation regression tests."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_manifest_declares_popup_with_least_privilege():
    manifest = json.loads((ROOT / "extension" / "manifest.json").read_text(encoding="utf-8"))
    popup = manifest["action"]["default_popup"]
    assert (ROOT / "extension" / popup).is_file()
    for icon in manifest["icons"].values():
        assert (ROOT / "extension" / icon).is_file()
    for asset in ("popup.css", "popup.js"):
        assert (ROOT / "extension" / "popup" / asset).is_file()
    # Popup talks to the page through content scripts; no tab-injection permissions needed.
    assert set(manifest["permissions"]) == {"storage"}


def _service_worker(context):
    workers = context.service_workers
    return workers[0] if workers else context.wait_for_event("serviceworker", timeout=15000)


def _popup_call(sw, message_type):
    return sw.evaluate(
        """async (type) => {
            const [tab] = await chrome.tabs.query({ url: "http://127.0.0.1:8080/*" });
            return await new Promise((resolve) =>
                chrome.tabs.sendMessage(tab.id, { type }, (res) => resolve(res || { ok: false, err: chrome.runtime.lastError && chrome.runtime.lastError.message }))
            );
        }""",
        message_type,
    )


def test_popup_restore_now_and_clear(browser_context):
    sw = _service_worker(browser_context)
    page = browser_context.new_page()
    page.goto("http://127.0.0.1:8080/")
    page.wait_for_timeout(500)

    # Auto-restore OFF: placeholders must stay until the user presses "restore now".
    sw.evaluate("() => new Promise((r) => chrome.storage.local.set({ aips_restore: false }, r))")
    page.wait_for_timeout(300)
    page.evaluate(
        """() => {
            window.__AIPS_CONVERSATION_STATE__.reset();
            window.__AIPS_CONVERSATION_STATE__.placeholderToOriginal.set("{{PERSON_1}}", 'Budi "B" Santoso');
            const div = document.createElement("div");
            div.id = "aips-popup-probe";
            div.className = "model-response";
            div.textContent = "Halo {{PERSON_1}}, apa kabar?";
            document.body.appendChild(div);
        }"""
    )
    page.wait_for_timeout(300)
    assert "{{PERSON_1}}" in page.inner_text("#aips-popup-probe")

    state = _popup_call(sw, "AIPS_POPUP_STATE")
    assert state["ok"] is True and state["mapped"] == 1, state
    assert "Budi" not in json.dumps(state), "popup state must carry counts only"

    restored = _popup_call(sw, "AIPS_POPUP_RESTORE")
    assert restored["ok"] is True and restored["restored"] == 1
    assert page.inner_text("#aips-popup-probe") == 'Halo Budi "B" Santoso, apa kabar?'

    cleared = _popup_call(sw, "AIPS_POPUP_CLEAR")
    assert cleared["ok"] is True and cleared["mapped"] == 0


def test_new_chat_url_rewrite_keeps_mapping_but_real_navigation_resets(browser_context):
    page = browser_context.new_page()
    page.goto("http://127.0.0.1:8080/")
    page.wait_for_timeout(500)
    page.evaluate(
        """() => {
            const s = window.__AIPS_CONVERSATION_STATE__;
            s.reset();
            s.placeholderToOriginal.set("{{PERSON_1}}", "Budi");
        }"""
    )

    # Site rewrites "/" -> "/c/<id>" after the first reply: same conversation, keep mapping.
    page.evaluate("() => history.replaceState({}, '', '/c/abc123')")
    assert page.evaluate("() => window.__AIPS_CONVERSATION_STATE__.placeholderToOriginal.size") == 1

    # Opening a different conversation must not leak the previous mapping.
    page.evaluate("() => history.pushState({}, '', '/c/other456')")
    assert page.evaluate("() => window.__AIPS_CONVERSATION_STATE__.placeholderToOriginal.size") == 0
