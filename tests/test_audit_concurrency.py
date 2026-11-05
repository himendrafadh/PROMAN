"""Concurrency stress test for _AUDIT_LOCK and audit stats endpoints.

Verifies:
- 50 concurrent /sanitize requests interleaved with 20 concurrent GET /audit/stats over HTTP
- No deadlocks occur within timeout
- Audit statistics remain consistent
- Audit stats responses never leak raw sensitive prompt values or raw conversation IDs
"""

import concurrent.futures
import json
import urllib.request
import pytest


def test_audit_stats_concurrency(servers):
    """Executes 50 /sanitize and 20 GET /audit/stats HTTP requests concurrently."""
    base_url = "http://127.0.0.1:8000"

    # Reset audit stats before starting
    reset_req = urllib.request.Request(
        f"{base_url}/audit/reset",
        data=b"{}",
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(reset_req, timeout=10.0) as resp:
        assert resp.status == 200

    def send_sanitize(idx: int):
        payload = json.dumps({
            "text": f"Halo Budi-{idx} tinggal di Jakarta Selatan.",
            "conversation_id": f"conv_session_{idx % 5}",
        }).encode("utf-8")
        req = urllib.request.Request(
            f"{base_url}/sanitize",
            data=payload,
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=15.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return "sanitize", resp.status, data

    def send_audit_stats(idx: int):
        req = urllib.request.Request(f"{base_url}/audit/stats")
        with urllib.request.urlopen(req, timeout=15.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return "audit", resp.status, data

    # Interleave 50 sanitize and 20 audit requests
    tasks = []
    san_count = 0
    aud_count = 0
    while san_count < 50 or aud_count < 20:
        if san_count < 50:
            tasks.append(("sanitize", san_count))
            san_count += 1
        if aud_count < 20 and (san_count % 2 == 0 or san_count >= 50):
            tasks.append(("audit", aud_count))
            aud_count += 1

    assert len(tasks) == 70

    sanitize_results = []
    audit_results = []

    # Execute with thread pool under strict timeout
    with concurrent.futures.ThreadPoolExecutor(max_workers=16) as executor:
        future_map = {}
        for t_type, idx in tasks:
            if t_type == "sanitize":
                f = executor.submit(send_sanitize, idx)
            else:
                f = executor.submit(send_audit_stats, idx)
            future_map[f] = (t_type, idx)

        done, not_done = concurrent.futures.wait(
            future_map.keys(),
            timeout=45.0,
            return_when=concurrent.futures.ALL_COMPLETED,
        )

        assert len(not_done) == 0, f"Deadlock detected! {len(not_done)} requests did not finish in 45s."

        for f in done:
            t_type, status, data = f.result()
            if t_type == "sanitize":
                sanitize_results.append((status, data))
            else:
                audit_results.append((status, data))

    assert len(sanitize_results) == 50
    assert len(audit_results) == 20

    for status, data in sanitize_results:
        assert status == 200
        assert "masked_text" in data
        assert "placeholder_map" in data

    # Check zero PII leakage in all intermediate audit stats responses
    for status, stats in audit_results:
        assert status == 200
        raw_str = json.dumps(stats)
        assert "Budi" not in raw_str
        assert "Jakarta" not in raw_str
        assert "conv_session_" not in raw_str
        for conv_hash in stats.get("by_conversation", {}):
            assert len(conv_hash) == 8
            assert all(c in "0123456789abcdef" for c in conv_hash)

    # Final audit stats verification
    final_req = urllib.request.Request(f"{base_url}/audit/stats")
    with urllib.request.urlopen(final_req, timeout=10.0) as resp:
        final_stats = json.loads(resp.read().decode("utf-8"))

    assert final_stats["total_requests"] == 50
    assert "PERSON" in final_stats["entity_counts"]
    assert final_stats["entity_counts"]["PERSON"] >= 50
    assert len(final_stats["by_conversation"]) == 5
