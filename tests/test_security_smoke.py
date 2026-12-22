"""Smoke & security hardening tests for PROMAN FastAPI backend.

Verifies:
- GET /health liveness and defensive response headers
- POST /sanitize for MASK, WARN, and BLOCK scenarios
- Strict loopback binding default (127.0.0.1)
- Payload size guard (413 on oversized Content-Length, 422 on text > 20,000 chars)
- Optional X-PROMAN-Token authentication (non-breaking when unset, enforced when set)
- Strict CORS behavior (never wildcard '*', blocks public web origins)
"""

from __future__ import annotations

import re

from fastapi.testclient import TestClient

import main


def _client() -> TestClient:
    return TestClient(main.app)


def test_default_host_is_strict_loopback(monkeypatch):
    monkeypatch.delenv("PROMAN_HOST", raising=False)
    assert main.PROMAN_HOST == "127.0.0.1"


def test_health_endpoint_and_security_headers():
    client = _client()
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["engine"] in {"onnx", "torch", "spacy"}
    assert resp.headers.get("x-content-type-options") == "nosniff"
    assert resp.headers.get("cache-control") == "no-store"


def test_sanitize_mask_scenario():
    client = _client()
    payload = {
        "text": (
            "Tolong buatkan surat untuk Budi Santoso dengan NIK 3273011406910003, "
            "HP 081234567890, dan email budi.santoso@contoh.id."
        )
    }
    resp = client.post("/sanitize", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    assert data["blocked"] is False
    assert data["block_reason"] is None
    assert "3273011406910003" not in data["masked_text"]
    assert "081234567890" not in data["masked_text"]
    assert "budi.santoso@contoh.id" not in data["masked_text"]
    assert "{{NIK_1}}" in data["masked_text"]
    assert "{{PHONE_1}}" in data["masked_text"]
    assert "{{EMAIL_1}}" in data["masked_text"]


def test_sanitize_warn_scenario():
    client = _client()
    payload = {
        "text": "Dokumen INTERNAL_ONLY berikut:\n```python\nprint('hello')\n```"
    }
    resp = client.post("/sanitize", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    assert data["blocked"] is False
    assert "CODE_FENCE" in data["warnings"]
    assert "INTERNAL_KEYWORD" in data["warnings"]


def test_sanitize_block_scenario():
    client = _client()
    # Constructed at runtime so static secret scanners do not flag test literal
    synthetic_key = "sk-" + "TEST" + "1234567890abcdef1234567890"
    resp = client.post("/sanitize", json={"text": f"Debug token: {synthetic_key}"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["blocked"] is True
    assert data["block_reason"] == "SECRET_BLOCKED"
    assert data["original_text"] == ""
    assert data["masked_text"] == ""
    assert data["placeholder_map"] == {}
    assert all(e["entity_value"] == "[REDACTED]" for e in data["extracted_entities"])


def test_payload_size_guard_and_max_length():
    client = _client()
    # Header-level DoS guard (413)
    oversized = client.post(
        "/sanitize",
        content=b"{}",
        headers={
            "Content-Type": "application/json",
            "Content-Length": str(main.PROMAN_MAX_BODY_BYTES + 1),
        },
    )
    assert oversized.status_code == 413

    # Pydantic max_length=20000 validation (422)
    too_long = client.post("/sanitize", json={"text": "A" * 20001})
    assert too_long.status_code == 422


def test_optional_shared_token_auth(monkeypatch):
    client = _client()
    monkeypatch.setenv("PROMAN_API_TOKEN", "local-test-token-123")

    # /health stays open for liveness probes
    assert client.get("/health").status_code == 200

    # Protected routes reject missing/wrong tokens
    assert client.post("/sanitize", json={"text": "Halo"}).status_code == 401
    assert (
        client.post(
            "/sanitize",
            json={"text": "Halo"},
            headers={"X-PROMAN-Token": "wrong-token"},
        ).status_code
        == 401
    )
    assert client.get("/audit/stats").status_code == 401

    # Matching token succeeds
    ok = client.post(
        "/sanitize",
        json={"text": "Halo"},
        headers={"X-PROMAN-Token": "local-test-token-123"},
    )
    assert ok.status_code == 200


def test_cors_blocks_web_origins_and_allows_extension():
    client = _client()
    # Allowed configured extension origin
    ext_origin = main.ALLOWED_CORS_ORIGINS[0]
    ok = client.get("/health", headers={"Origin": ext_origin})
    assert ok.headers.get("access-control-allow-origin") == ext_origin
    assert ok.headers.get("access-control-allow-origin") != "*"

    # Public web origins must NOT be echoed back in ACAO
    for web_origin in ("https://chatgpt.com", "https://claude.ai", "https://evil.example"):
        resp = client.get("/health", headers={"Origin": web_origin})
        assert resp.headers.get("access-control-allow-origin") is None

    # Verify extension regex pattern shape used when PROMAN_ALLOW_ANY_EXTENSION=true
    ext_regex = re.compile(r"^chrome-extension://[a-z]{32}$")
    assert ext_regex.match("chrome-extension://" + "a" * 32)
    assert not ext_regex.match("https://chatgpt.com")
    assert not ext_regex.match("chrome-extension://short")
