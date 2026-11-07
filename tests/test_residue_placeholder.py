"""Regression Tests for Placeholder-Name Residue False Block.

Requirements (Tahap 16 Butir 1):
- Tes A: Backend tiruan mengembalikan satu entitas PERSON bernilai "NIK" dan satu entitas NIK sintetis.
  Prompt: "Bro, ini NIK yang kemarin lu minta: 1234567890123456, tolong diproses ya"
  HARUS diteruskan ke server tiruan dengan placeholder, TANPA AIPS_FAIL_CLOSED, dan tanpa nilai NIK asli.
- Tes B (kontrol keamanan): Backend tiruan mengembalikan respons yang sengaja gagal mengganti nilai NIK
  (nilai asli tertinggal di body); ekstensi HARUS tetap fail-closed dengan RESIDUE_AFTER_REWRITE
  dan 0 request ke server tiruan.
- Tes C: Tiga nama placeholder lain ("EMAIL", "PERSON", "CARD") sebagai nilai entitas PERSON palsu
  dengan alasan yang sama diteruskan tanpa blokir.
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


def setup_mock_backend_page(page):
    """Sets up page environment with mock backend interceptor and auto-send stub decision."""
    page.goto("http://127.0.0.1:8080/")
    reset_recorded_requests()

    page.evaluate("""() => {
        window.__AIPS_ENABLED__ = true;
        window.__AIPS_RESTORE__ = true;
        window.__aipsStubDecision = 'send';
        window.__AIPS_TEST__ = window.__AIPS_TEST__ || { events: [] };
        window.__AIPS_TEST__.decision = 'send';

        window.__MOCK_BACKEND__ = null;
        window.addEventListener("message", (event) => {
            if (event.source !== window || !event.data) return;
            const { source, type, requestId, text } = event.data;
            if (source === "AIPS_MAIN" && type === "SANITIZE_REQUEST" && window.__MOCK_BACKEND__) {
                const mockData = typeof window.__MOCK_BACKEND__ === "function"
                    ? window.__MOCK_BACKEND__(text)
                    : window.__MOCK_BACKEND__;
                window.postMessage({
                    source: "AIPS_ISOLATED",
                    type: "SANITIZE_RESPONSE",
                    requestId: requestId,
                    response: {
                        success: true,
                        data: mockData
                    }
                }, "*");
            }
        }, true);
    }""")


def execute_fetch(page, text: str) -> dict:
    """Executes chat fetch from within the page context and returns result."""
    return page.evaluate("""async (text) => {
        const editor = document.querySelector("#prompt-input");
        if (editor) editor.innerText = text;
        try {
            const r = await fetch("http://127.0.0.1:8001/api/chat", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ message: text })
            });
            const body = await r.text();
            return { status: r.status, body: body, blocked: false, error: null };
        } catch (err) {
            return { status: 0, body: "", blocked: true, error: err.message };
        }
    }""", text)


def test_a_placeholder_nik_false_block_should_not_block(browser_context):
    """Tes A: Backend tiruan mengembalikan entitas PERSON='NIK' dan ID_NIK='1234567890123456'.
    Prompt harus diteruskan ke mock server dengan placeholder, TANPA AIPS_FAIL_CLOSED,
    dan tanpa nilai NIK asli.
    """
    page = browser_context.new_page()
    setup_mock_backend_page(page)

    prompt_text = "Bro, ini NIK yang kemarin lu minta: 1234567890123456, tolong diproses ya"
    nik_raw = "1234567890123456"

    mock_resp = {
        "original_text": prompt_text,
        "masked_text": "Bro, ini {{PERSON_1}} yang kemarin lu minta: {{NIK_1}}, tolong diproses ya",
        "extracted_entities": [
            {"entity_type": "PERSON", "entity_value": "NIK", "start": 9, "end": 12, "score": 0.85},
            {"entity_type": "ID_NIK", "entity_value": nik_raw, "start": 36, "end": 52, "score": 1.0}
        ],
        "mapping": {"{{PERSON_1}}": "NIK", "{{NIK_1}}": nik_raw},
        "placeholder_map": {"{{PERSON_1}}": "NIK", "{{NIK_1}}": nik_raw},
        "blocked": False,
        "block_reason": None,
        "warnings": []
    }

    page.evaluate("(data) => { window.__MOCK_BACKEND__ = data; }", mock_resp)

    res = execute_fetch(page, prompt_text)

    # Verifikasi Tes A: HARUS diteruskan tanpa error fail-closed
    assert not res["blocked"], f"Tes A GAGAL: Terblokir secara keliru dengan error: {res['error']}"
    assert res["status"] == 200, f"Expected HTTP 200, got: {res['status']}"

    # Verifikasi payload yang diterima mock AI server
    reqs = get_recorded_requests()
    assert len(reqs) == 1, f"Expected exactly 1 request to AI server, got {len(reqs)}"
    ai_body = reqs[0].get("body", "")
    assert nik_raw not in ai_body, f"Nilai NIK asli bocor ke AI server: {ai_body}"
    assert "{{NIK_1}}" in ai_body, f"Placeholder {{{{NIK_1}}}} tidak ditemukan di body: {ai_body}"


def test_b_real_residue_remains_must_fail_closed(browser_context):
    """Tes B (kontrol keamanan): Backend tiruan sengaja gagal mengganti nilai NIK
    (nilai asli tertinggal di body). Ekstensi HARUS tetap fail-closed dengan
    RESIDUE_AFTER_REWRITE dan 0 request ke server tiruan.
    """
    page = browser_context.new_page()
    setup_mock_backend_page(page)

    prompt_text = "Bro, ini NIK yang kemarin lu minta: 1234567890123456, tolong diproses ya"
    nik_raw = "1234567890123456"

    # Backend tiruan dengan bug/kegagalan: nilai NIK sengaja dibiarkan tertinggal di masked_text
    mock_resp = {
        "original_text": prompt_text,
        "masked_text": f"Bro, ini {{{{PERSON_1}}}} yang kemarin lu minta: {nik_raw}, tolong diproses ya",
        "extracted_entities": [
            {"entity_type": "PERSON", "entity_value": "NIK", "start": 9, "end": 12, "score": 0.85},
            {"entity_type": "ID_NIK", "entity_value": nik_raw, "start": 36, "end": 52, "score": 1.0}
        ],
        "mapping": {"{{PERSON_1}}": "NIK"},
        "placeholder_map": {"{{PERSON_1}}": "NIK"},
        "blocked": False,
        "block_reason": None,
        "warnings": []
    }

    page.evaluate("(data) => { window.__MOCK_BACKEND__ = data; }", mock_resp)

    res = execute_fetch(page, prompt_text)

    # Verifikasi Tes B: HARUS fail-closed dengan RESIDUE_AFTER_REWRITE
    assert res["blocked"], "Tes B GAGAL: Ekstensi seharusnya fail-closed saat ada residu sensitif asli!"
    assert "RESIDUE_AFTER_REWRITE" in str(res["error"]), f"Expected RESIDUE_AFTER_REWRITE, got: {res['error']}"

    # Verifikasi ZERO request sampai ke AI server
    reqs = get_recorded_requests()
    assert len(reqs) == 0, f"Expected 0 requests to AI server on fail-closed, got {len(reqs)}"


def test_c_other_placeholder_names_as_entities_should_not_block(browser_context):
    """Tes C: Tiga nama placeholder lain ('EMAIL', 'PERSON', 'CARD') sebagai nilai entitas
    palsu diteruskan tanpa blokir.
    """
    page = browser_context.new_page()

    cases = [
        {
            "name": "EMAIL",
            "prompt": "Kirim ke EMAIL kantor: budi@contoh.id ya",
            "masked": "Kirim ke {{PERSON_1}} kantor: {{EMAIL_1}} ya",
            "entities": [
                {"entity_type": "PERSON", "entity_value": "EMAIL", "start": 9, "end": 14, "score": 0.8},
                {"entity_type": "EMAIL_ADDRESS", "entity_value": "budi@contoh.id", "start": 23, "end": 37, "score": 1.0}
            ],
            "mapping": {"{{PERSON_1}}": "EMAIL", "{{EMAIL_1}}": "budi@contoh.id"},
            "raw_val": "budi@contoh.id",
            "ph": "{{EMAIL_1}}"
        },
        {
            "name": "PERSON",
            "prompt": "Data PERSON penting: 1234567890123456 simpan ya",
            "masked": "Data {{PERSON_1}} penting: {{NIK_1}} simpan ya",
            "entities": [
                {"entity_type": "PERSON", "entity_value": "PERSON", "start": 5, "end": 11, "score": 0.8},
                {"entity_type": "ID_NIK", "entity_value": "1234567890123456", "start": 21, "end": 37, "score": 1.0}
            ],
            "mapping": {"{{PERSON_1}}": "PERSON", "{{NIK_1}}": "1234567890123456"},
            "raw_val": "1234567890123456",
            "ph": "{{NIK_1}}"
        },
        {
            "name": "CARD",
            "prompt": "Gunakan CARD untuk pembayaran: 4111222233334444 selesai",
            "masked": "Gunakan {{PERSON_1}} untuk pembayaran: {{CARD_1}} selesai",
            "entities": [
                {"entity_type": "PERSON", "entity_value": "CARD", "start": 8, "end": 12, "score": 0.8},
                {"entity_type": "CREDIT_CARD", "entity_value": "4111222233334444", "start": 31, "end": 47, "score": 1.0}
            ],
            "mapping": {"{{PERSON_1}}": "CARD", "{{CARD_1}}": "4111222233334444"},
            "raw_val": "4111222233334444",
            "ph": "{{CARD_1}}"
        }
    ]

    for c in cases:
        setup_mock_backend_page(page)

        mock_resp = {
            "original_text": c["prompt"],
            "masked_text": c["masked"],
            "extracted_entities": c["entities"],
            "mapping": c["mapping"],
            "placeholder_map": c["mapping"],
            "blocked": False,
            "block_reason": None,
            "warnings": []
        }

        page.evaluate("(data) => { window.__MOCK_BACKEND__ = data; }", mock_resp)

        res = execute_fetch(page, c["prompt"])

        assert not res["blocked"], f"Tes C [{c['name']}] GAGAL: Terblokir secara keliru dengan error: {res['error']}"
        assert res["status"] == 200, f"Tes C [{c['name']}]: Expected HTTP 200, got: {res['status']}"

        reqs = get_recorded_requests()
        assert len(reqs) == 1, f"Tes C [{c['name']}]: Expected 1 request, got {len(reqs)}"
        ai_body = reqs[0].get("body", "")
        assert c["raw_val"] not in ai_body, f"Tes C [{c['name']}]: Nilai asli bocor ke AI: {ai_body}"
        assert c["ph"] in ai_body, f"Tes C [{c['name']}]: Placeholder {c['ph']} tidak ada di body: {ai_body}"
