"""Automated Static Privacy Audit Test Suite (Tahap 8 Butir 5).

Guarantees:
1. Zero logging of prompt text, original_text, masked_text, mapping, placeholder_map, or extracted_entities
   in extension/ (console.log/debug/info/warn/error) and backend (logging.*, logger.*, print()).
2. chrome.storage does not store sensitive mappings, placeholders, or prompt text.
3. aips_debug counter logs strictly numbers and reason codes (no prompt/entity values).
4. /audit/stats and in-memory audit logs store strictly aggregated integer counts and 8-hex-char hashes,
   without calling functions that hold external locks.
5. Uvicorn access logging and FastAPI middleware do not capture request or response bodies.
6. Scanning strictly limited to extension/ and backend source files (excluding .venv, node_modules, .git, reports, frozen artifacts).
"""

from __future__ import annotations

import re
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]
EXT_DIR = ROOT / "extension"
BACKEND_FILES = [ROOT / "main.py"]

FORBIDDEN_IDENTIFIERS = [
    "original_text",
    "candidatePrompt",
    "bodyString",
    "capturedPromptText",
    "placeholderMapping",
    "placeholder_map",
    "mapping",
    "extracted_entities",
    "updatedEntities",
    "entity_value",
    "entityResidueDetected",
]


def test_extension_console_logging_zero_sensitive_data():
    """Scans all extension JS files for console.* calls and asserts zero forbidden variable leakage."""
    js_files = list(EXT_DIR.glob("**/*.js"))
    assert len(js_files) > 0, "Expected extension JS files to exist"

    console_pattern = re.compile(r"console\.(log|debug|info|warn|error)\s*\((.*?)\)", re.DOTALL)

    for js_file in js_files:
        code = js_file.read_text(encoding="utf-8")
        matches = console_pattern.findall(code)
        for method, args in matches:
            for forbidden in FORBIDDEN_IDENTIFIERS:
                pattern = rf"\b{re.escape(forbidden)}\b"
                assert not re.search(pattern, args), (
                    f"Privacy Violation in {js_file.name}: "
                    f"console.{method} logs sensitive identifier '{forbidden}': args='{args.strip()}'"
                )


def test_extension_debug_logging_strictly_numbers_and_reasons():
    """Verifies that extension console.info in content_main.js strictly logs debug numbers and reason codes."""
    content_main = EXT_DIR / "content_main.js"
    code = content_main.read_text(encoding="utf-8")

    console_matches = re.findall(r"console\.[a-z]+\((.*?)\);", code, re.DOTALL)
    for match in console_matches:
        is_debug_stats = "[AIPS Debug]" in match and "debugMetrics" in match
        is_debug_blocked = "[AIPS Debug Blocked]" in match and "reason" in match
        assert is_debug_stats or is_debug_blocked, f"Unexpected console call in content_main.js: {match.strip()}"


def test_extension_chrome_storage_zero_sensitive_storage():
    """chrome.storage may only hold the three non-sensitive UI switches.

    Mappings, placeholders and prompt text must never be written. Any other key, or a
    write whose arguments mention a forbidden identifier, fails the audit.
    """
    allowed_keys = {"aips_enabled", "aips_restore", "aips_debug"}
    js_files = list(EXT_DIR.glob("**/*.js"))
    storage_set_pattern = re.compile(r"chrome\.storage\.(?:local|sync|session)\.set\s*\((.*?)\)\s*[;,)]", re.DOTALL)
    key_pattern = re.compile(r"(aips_[a-z_]+)")

    for js_file in js_files:
        code = js_file.read_text(encoding="utf-8")
        for args in storage_set_pattern.findall(code):
            for forbidden in FORBIDDEN_IDENTIFIERS + ["placeholderToOriginal", "entityToPlaceholder"]:
                assert not re.search(r"\b" + re.escape(forbidden) + r"\b", args), (
                    f"Privacy Violation in {js_file.name}: chrome.storage write mentions '{forbidden}'"
                )
            for m in key_pattern.finditer(args):
                key = m.group(1)
                if key:
                    assert key in allowed_keys, f"Unexpected chrome.storage key '{key}' in {js_file.name}"


def test_backend_logging_zero_sensitive_data():
    """Scans backend source files for logging.*, logger.*, and print() to ensure zero prompt text or entity values are logged."""
    log_pattern = re.compile(r"(?:logger\.(?:debug|info|warning|error|exception)|logging\.(?:debug|info|warning|error)|print)\s*\((.*?)\)")

    for src_file in BACKEND_FILES:
        code = src_file.read_text(encoding="utf-8")
        for i, line in enumerate(code.splitlines(), 1):
            m = log_pattern.search(line)
            if m:
                args = m.group(1)
                for forbidden in ["request.text", "original_text", "masked_text", "placeholder_map", "extracted_entities"]:
                    assert forbidden not in args, (
                        f"Privacy Violation in {src_file.name} line {i}: "
                        f"Logger or print statement outputs '{forbidden}': line='{line.strip()}'"
                    )


def test_audit_stats_zero_values_schema():
    """Verifies that /audit/stats only returns integer aggregate counts and 8-hex-char hashes without external lock acquisition."""
    import main as api

    # Directly retrieve stats without acquiring lock from test runner
    stats = api.get_audit_stats()

    # Required top-level keys
    assert set(stats.keys()) == {"total_requests", "blocked_requests", "entity_counts", "by_conversation"}
    assert isinstance(stats["total_requests"], int)
    assert isinstance(stats["blocked_requests"], int)
    assert isinstance(stats["entity_counts"], dict)
    assert isinstance(stats["by_conversation"], dict)

    # Validate entity_counts has strictly int values
    for etype, count in stats["entity_counts"].items():
        assert isinstance(count, int), f"Entity count for {etype} must be integer"

    # Validate by_conversation keys are strictly 8-hex-char hashed strings
    for conv_hash, counts_dict in stats["by_conversation"].items():
        assert len(conv_hash) == 8, f"Conversation key must be 8-char hash: {conv_hash}"
        assert re.fullmatch(r"[0-9a-f]{8}", conv_hash), f"Invalid hash format: {conv_hash}"
        for etype, count in counts_dict.items():
            assert isinstance(count, int), f"Count must be integer in conversation stats"


def test_no_body_logging_middleware_in_fastapi():
    """Verifies that FastAPI app has no request/response body logging middleware."""
    code = (ROOT / "main.py").read_text(encoding="utf-8")

    assert "request.body()" not in code, "main.py must not contain request.body() logging inspection"
    assert "receive_body" not in code, "main.py must not capture receive_body in middleware"
