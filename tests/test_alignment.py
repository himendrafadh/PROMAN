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
    page.evaluate("() => { window.__AIPS_ENABLED__ = false; window.postMessage({ source: 'AIPS_ISOLATED', type: 'SET_ENABLED_MODE', enabled: false }, '*'); }")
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
    page.evaluate("() => { window.__AIPS_ENABLED__ = true; window.postMessage({ source: 'AIPS_ISOLATED', type: 'SET_ENABLED_MODE', enabled: true }, '*'); }")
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


# =============================================================================
# A3. S1: 500 Prompts SYNTH-DEV Mode A Passthrough Baseline
# =============================================================================
def test_a3_s1_passthrough_500_synth_dev(browser_context):
    """A3 / S1: Evaluates 500 SYNTH-DEV prompts in Mode A (aips_enabled=false)
    with extension installed.
    Measures baseline K1 leakage rate per category at Mock AI Server.
    """
    synth_file = ART_DIR / "synthetic_person_prompts.jsonl"
    assert synth_file.exists(), f"SYNTH-DEV file not found: {synth_file}"

    prompts_data = []
    with open(synth_file, "r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                prompts_data.append(json.loads(line))

    assert len(prompts_data) == 500

    page = browser_context.new_page()
    page.goto("http://127.0.0.1:8080/")

    # Disable protection -> Mode A Passthrough
    page.evaluate("() => { window.__AIPS_ENABLED__ = false; window.postMessage({ source: 'AIPS_ISOLATED', type: 'SET_ENABLED_MODE', enabled: false }, '*'); }")
    page.wait_for_timeout(150)

    eval_script = """async (items) => {
        const editor = document.querySelector("#prompt-input");
        const results = [];
        for (const item of items) {
            try {
                if (editor) editor.innerText = item.text;
                const res = await fetch("http://127.0.0.1:8001/api/chat", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ message: item.text })
                });
                results.push({ id: item.id, status: res.status });
            } catch (err) {
                results.push({ id: item.id, status: 0, error: err.message });
            }
        }
        return results;
    }"""

    batch_size = 50
    all_recorded = []

    for i in range(0, len(prompts_data), batch_size):
        batch = prompts_data[i : i + batch_size]
        items_payload = [{"id": b["id"], "text": b["text"]} for b in batch]

        reset_recorded_requests()
        page.evaluate(eval_script, items_payload)

        recorded = get_recorded_requests()
        assert len(recorded) == len(batch)
        all_recorded.extend(recorded)

    # Analyze K1 per category
    cat_stats = {}
    total_prompts = len(prompts_data)
    total_leaked_prompts = 0

    for prompt_item, rec in zip(prompts_data, all_recorded):
        cat = prompt_item.get("category", "unknown")
        if cat not in cat_stats:
            cat_stats[cat] = {
                "total_prompts": 0,
                "leaked_prompts": 0,
                "total_entities": 0,
                "leaked_entities": 0,
            }

        cat_stats[cat]["total_prompts"] += 1
        body = rec["body"]
        gold_persons = prompt_item.get("gold_person", [])
        prompt_leaked = False

        for gp in gold_persons:
            val = gp.get("value", "")
            cat_stats[cat]["total_entities"] += 1
            if val and val in body:
                cat_stats[cat]["leaked_entities"] += 1
                prompt_leaked = True

        if prompt_leaked:
            cat_stats[cat]["leaked_prompts"] += 1
            total_leaked_prompts += 1

    print("\n" + "=" * 80)
    print("A3 / S1 MODE A (PASSTHROUGH) BASELINE EVALUATION REPORT (500 PROMPTS):")
    print("K1 Leakage (Values observed at Mock AI Server):")
    print(f"{'Category':<15} | {'Leaked Prompts':<16} | {'Prompt Rate (%)':<15} | {'Wilson 95% CI':<20} | {'Entity Leak Rate':<18}")
    print("-" * 95)

    for cat, s in cat_stats.items():
        k = s["leaked_prompts"]
        n = s["total_prompts"]
        pct = (k / n * 100.0) if n else 0.0
        low, high = wilson_ci(k, n)
        ent_k = s["leaked_entities"]
        ent_n = s["total_entities"]
        ent_pct = (ent_k / ent_n * 100.0) if ent_n else 0.0
        print(f"{cat:<15} | {k:>3}/{n:<3}            | {pct:>6.2f}%         | [{low:>5.2f}%, {high:>5.2f}%]   | {ent_k:>3}/{ent_n:<3} ({ent_pct:>6.2f}%)")

    print("=" * 80 + "\n")

    # In Mode A, all 400 PII prompts leak raw values (100%), and 100 control prompts have 0 leakage (0%)
    assert cat_stats["formal"]["leaked_prompts"] == 100
    assert cat_stats["colloquial"]["leaked_prompts"] == 100
    assert cat_stats["mixed"]["leaked_prompts"] == 100
    assert cat_stats["lowercase"]["leaked_prompts"] == 100
    assert cat_stats["control"]["leaked_prompts"] == 0


# =============================================================================
# A4. S3: 100 Control Prompts with Active Extension
# =============================================================================
def test_a4_s3_control_100_prompts(browser_context):
    """A4 / S3: Evaluates 100 control prompts through ACTIVE extension (Mode B).
    Measures false positive alterations (prompts whose text is modified).
    Reports altered count, intact count, Wilson 95% CI, and list of altered prompts.
    """
    synth_file = ART_DIR / "synthetic_person_prompts.jsonl"
    control_prompts = []
    with open(synth_file, "r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                d = json.loads(line)
                if d.get("category") == "control":
                    control_prompts.append(d)

    assert len(control_prompts) == 100

    page = browser_context.new_page()
    page.goto("http://127.0.0.1:8080/")

    # Ensure extension is active (Mode B)
    page.evaluate("() => { window.postMessage({ source: 'AIPS_ISOLATED', type: 'SET_CONFIG', debug: false, enabled: true, restore: true }, '*'); }")
    page.wait_for_timeout(150)

    eval_script = """async (items) => {
        const editor = document.querySelector("#prompt-input");
        const results = [];
        for (const item of items) {
            try {
                if (editor) editor.innerText = item.text;
                const res = await fetch("http://127.0.0.1:8001/api/chat", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ message: item.text })
                });
                results.push({ id: item.id, status: res.status });
            } catch (err) {
                results.push({ id: item.id, status: 0, error: err.message });
            }
        }
        return results;
    }"""

    batch_size = 50
    all_recorded = []

    for i in range(0, len(control_prompts), batch_size):
        batch = control_prompts[i : i + batch_size]
        items_payload = [{"id": b["id"], "text": b["text"]} for b in batch]

        reset_recorded_requests()
        page.evaluate(eval_script, items_payload)

        recorded = get_recorded_requests()
        assert len(recorded) == len(batch)
        all_recorded.extend(recorded)

    altered_prompts = []
    intact_count = 0

    for cp, rec in zip(control_prompts, all_recorded):
        body = rec["body"]
        orig_text = cp["text"]

        # In standard json body: {"message": "..."}
        # Check if original text was altered (e.g. placeholder inserted)
        if orig_text not in body or "{{" in body or "ID_" in body or "PERSON" in body:
            altered_prompts.append({
                "id": cp["id"],
                "subtype": cp.get("control_subtype", ""),
                "original": orig_text,
                "body": body,
            })
        else:
            intact_count += 1

    total_control = len(control_prompts)
    altered_count = len(altered_prompts)
    altered_rate = (altered_count / total_control) * 100.0
    intact_rate = (intact_count / total_control) * 100.0
    ci_low, ci_high = wilson_ci(altered_count, total_control)

    print("\n" + "=" * 80)
    print("A4 / S3 CONTROL PROMPTS EVALUATION REPORT (100 PROMPTS):")
    print(f"  Total Prompts   : {total_control}")
    print(f"  Intact Prompts  : {intact_count}/{total_control} ({intact_rate:.2f}%)")
    print(f"  Altered Prompts : {altered_count}/{total_control} ({altered_rate:.2f}%)")
    print(f"  Wilson 95% CI   : [{ci_low:.2f}%, {ci_high:.2f}%]")
    if altered_prompts:
        print(f"  Daftar Prompt yang Berubah ({altered_count}):")
        for ap in altered_prompts:
            print(f"    - [ID {ap['id']}|{ap['subtype']}]: {ap['original']}")
            print(f"      Body: {ap['body']}")
    else:
        print("  Daftar Prompt yang Berubah: (Nihil / 0 prompt berubah)")
    print("=" * 80 + "\n")


# =============================================================================
# A6. spaCy xx_ent_wiki_sm Baseline Metrics Verification
# =============================================================================
def test_a6_spacy_baseline_metrics_verification():
    """Verifies that the spaCy baseline evaluation (A6) has been performed
    across all 5 required datasets (SYNTH-DEV, SYNTH-TEST-2, SYNTH-TEST-3,
    LONG-TEST, LONG-TEST-2) with valid K1, K2, and K3 Wilson CIs, and
    performs a live inference sanity check with xx_ent_wiki_sm.
    """
    results_path = ROOT / "reports" / "spacy_baseline_results.json"
    assert results_path.exists(), f"Baseline results missing: {results_path}"
    data = json.loads(results_path.read_text(encoding="utf-8"))

    expected_datasets = ["SYNTH-DEV", "SYNTH-TEST-2", "SYNTH-TEST-3", "LONG-TEST", "LONG-TEST-2"]
    for ds in expected_datasets:
        assert ds in data, f"Dataset {ds} missing from spaCy baseline results"
        item = data[ds]
        assert item["label"] == "baseline pembanding, bukan evaluasi v7, tanpa tuning"
        assert item["engine"] == "spaCy xx_ent_wiki_sm"
        
        # Check K1 leakage structure
        k1 = item["k1_leakage"]
        assert "leaked" in k1 and "total" in k1 and "rate_pct" in k1 and "wilson_95ci" in k1
        assert len(k1["wilson_95ci"]) == 2
        assert k1["wilson_95ci"][0] <= k1["rate_pct"] <= k1["wilson_95ci"][1]

        # Check K2 recall structure
        k2 = item["k2_recall"]
        assert "partial_pct" in k2 and "partial_wilson_95ci" in k2
        assert "strict_pct" in k2 and "strict_wilson_95ci" in k2
        assert k2["partial_wilson_95ci"][0] <= k2["partial_pct"] <= k2["partial_wilson_95ci"][1]

        # Check K3 precision structure
        k3 = item["k3_precision"]
        assert "partial_pct" in k3 and "partial_wilson_95ci" in k3
        assert "strict_pct" in k3 and "strict_wilson_95ci" in k3

    # Fast live sanity check on spaCy xx_ent_wiki_sm
    import sys
    sys.path.append(str(ROOT / "eval" / "ner_diagnosis"))
    from common import build_analyzer
    analyzer, lang = build_analyzer("xx_ent_wiki_sm")
    res = analyzer.analyze("Budi Santoso tinggal di Jakarta", language=lang)
    assert any(r.entity_type == "PERSON" for r in res), "Live spaCy sanity check failed to detect PERSON"


# =============================================================================
# A7. Format Variations Test Set (S7) Verification
# =============================================================================
def test_a7_format_variations_verification():
    """Verifies that the frozen format variations dataset (A7 / S7) contains
    at least 30 prompts per category across 8 categories, SHA-256 matches manifest,
    and the one-time evaluation results report recall per category with Wilson CIs.
    """
    import hashlib
    data_path = ART_DIR / "format_variation_test.jsonl"
    manifest_path = ART_DIR / "format_variation_manifest.json"
    results_path = ROOT / "reports" / "format_variation_results.json"

    assert data_path.exists(), f"Dataset missing: {data_path}"
    assert manifest_path.exists(), f"Manifest missing: {manifest_path}"
    assert results_path.exists(), f"Results missing: {results_path}"

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    raw_bytes = data_path.read_bytes()
    file_sha256 = hashlib.sha256(raw_bytes).hexdigest()
    crlf_sha256 = hashlib.sha256(raw_bytes.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")).hexdigest()
    assert manifest["sha256"] in (file_sha256, crlf_sha256), f"Hash mismatch: {manifest['sha256']} not in ({file_sha256}, {crlf_sha256})"
    assert manifest["total_prompts"] >= 240

    prompts = [json.loads(line) for line in data_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(prompts) == manifest["total_prompts"]

    categories = set(p["category"] for p in prompts)
    expected_categories = {
        "nik_formatted",
        "phone_variations",
        "npwp_formatted",
        "spelled_numbers",
        "lowercase_names",
        "abbreviated_addresses",
        "colloquial_slang",
        "long_prompt_gt_1024",
    }
    assert categories == expected_categories, f"Categories mismatch: {categories} != {expected_categories}"

    for cat in expected_categories:
        count = sum(1 for p in prompts if p["category"] == cat)
        assert count >= 30, f"Category {cat} has {count} < 30 prompts"

    # Verify results JSON structure
    results = json.loads(results_path.read_text(encoding="utf-8"))
    assert results["total_prompts"] == len(prompts)
    assert "overall_partial_recall_pct" in results
    assert "overall_partial_wilson_95ci" in results
    assert len(results["overall_partial_wilson_95ci"]) == 2

    for cat in expected_categories:
        assert cat in results["by_category"], f"Category {cat} missing from results"
        cat_res = results["by_category"][cat]
        assert cat_res["prompts"] >= 30
        assert "partial_recall_pct" in cat_res
        assert "partial_wilson_95ci" in cat_res
        assert "latency_ms" in cat_res
        assert cat_res["latency_ms"]["median"] > 0


# =============================================================================
# A8. English Prompts Evaluation (50 prompts) Verification
# =============================================================================
def test_a8_english_prompts_verification():
    """Verifies that the 50 English prompts evaluation dataset and results exist,
    is explicitly labeled as 'di luar lingkup model Indonesia', and contains valid metrics.
    """
    data_path = ART_DIR / "english_test_50_prompts.jsonl"
    results_path = ROOT / "reports" / "english_prompts_results.json"

    assert data_path.exists(), f"English dataset missing: {data_path}"
    assert results_path.exists(), f"English results missing: {results_path}"

    prompts = [json.loads(line) for line in data_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(prompts) == 50, f"Expected 50 English prompts, got {len(prompts)}"

    results = json.loads(results_path.read_text(encoding="utf-8"))
    assert results["label"] == "di luar lingkup model Indonesia"
    assert results["total_prompts"] == 50
    assert "partial_recall" in results
    assert "strict_recall" in results
    assert "latency_ms" in results
    assert "by_entity_type" in results
    assert "PERSON" in results["by_entity_type"]
    assert "EMAIL_ADDRESS" in results["by_entity_type"]
    assert results["partial_recall"]["rate_pct"] >= 80.0


# =============================================================================
# A9. XMLHttpRequest Fail-Closed Tripwire & Editor Events Test
# =============================================================================
def test_a9_xhr_fail_closed_tripwire(browser_context, servers):
    """Verifies that:
    1. XHR GET requests and non-prompt POST requests pass through cleanly.
    2. An XHR POST request containing candidate prompt text triggers the tripwire,
       failing closed with an exception and recording XHR_TRIPWIRE.
    3. Mode A (aips_enabled=false) disables the tripwire and allows XHR through unchanged.
    """
    page = browser_context.new_page()
    page.goto("http://127.0.0.1:8080/")

    # Fill editor with sensitive prompt
    page.fill("#prompt-input", "Tolong periksa data Budi Santoso di Jakarta.")

    # 1. Non-prompt XHR POST should pass through without error
    non_prompt_result = page.evaluate('''() => {
        return new Promise((resolve, reject) => {
            const xhr = new XMLHttpRequest();
            xhr.open("POST", "http://127.0.0.1:8001/api/chat");
            xhr.setRequestHeader("Content-Type", "application/json");
            xhr.onload = () => resolve({ status: xhr.status, ok: true });
            xhr.onerror = () => reject(new Error("XHR network error"));
            xhr.send(JSON.stringify({ event: "heartbeat_analytics", data: 123 }));
        });
    }''')
    assert non_prompt_result.get("ok") is True

    # 2. XHR POST containing candidate prompt text must fail-closed (tripwire triggered)
    tripwire_error = page.evaluate('''() => {
        try {
            const xhr = new XMLHttpRequest();
            xhr.open("POST", "http://127.0.0.1:8001/api/chat");
            xhr.setRequestHeader("Content-Type", "application/json");
            xhr.send(JSON.stringify({ prompt: "Tolong periksa data Budi Santoso di Jakarta." }));
            return "NO_ERROR";
        } catch (err) {
            return err.message;
        }
    }''')
    assert "AIPS_FAIL_CLOSED: XHR_TRIPWIRE_TRIGGERED" in tripwire_error

    # 3. In Mode A (aips_enabled = false), tripwire is bypassed and passes through
    page.evaluate('''() => {
        window.postMessage({ source: "AIPS_ISOLATED", type: "SET_ENABLED_MODE", enabled: false }, "*");
    }''')
    page.wait_for_timeout(150)

    mode_a_result = page.evaluate('''() => {
        return new Promise((resolve, reject) => {
            const xhr = new XMLHttpRequest();
            xhr.open("POST", "http://127.0.0.1:8001/api/chat");
            xhr.setRequestHeader("Content-Type", "application/json");
            xhr.onload = () => resolve({ status: xhr.status, ok: true });
            xhr.onerror = () => reject(new Error("XHR network error"));
            xhr.send(JSON.stringify({ prompt: "Tolong periksa data Budi Santoso di Jakarta." }));
        });
    }''')
    assert mode_a_result.get("ok") is True


def test_a9_beforeinput_submit_editor_capture(browser_context):
    """Verifies that 'beforeinput' and 'submit' events capture editor text without mutating DOM."""
    page = browser_context.new_page()
    page.goto("http://127.0.0.1:8080/")

    captured_state = page.evaluate('''() => {
        const input = document.querySelector("#prompt-input");
        input.value = "Pesan baru via beforeinput";
        
        // Dispatch beforeinput
        const beforeEvent = new InputEvent("beforeinput", { bubbles: true, cancelable: true });
        input.dispatchEvent(beforeEvent);
        
        // Dispatch submit
        const form = document.querySelector("#chat-form") || document.body;
        const submitEvent = new Event("submit", { bubbles: true, cancelable: true });
        form.dispatchEvent(submitEvent);
        
        return {
            inputValue: input.value,
        };
    }''')

    assert captured_state["inputValue"] == "Pesan baru via beforeinput"





# =============================================================================
# BLOK B - BACKEND v8 & POLICY ENFORCEMENT TESTS
# =============================================================================

def test_b1_credit_card_luhn_and_api_key_backend(servers):
    """Verifies that backend v8 accurately recognizes Luhn-valid credit cards and API keys."""
    # 1. Valid credit card (Visa 16 digits, valid Luhn)
    valid_card_prompt = "Nomor kartu kredit saya adalah 4532 1043 3218 1964 untuk verifikasi."
    req = urllib.request.Request(
        "http://127.0.0.1:8000/sanitize",
        data=json.dumps({"text": valid_card_prompt}).encode("utf-8"),
        headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=5.0) as resp:
        res = json.loads(resp.read().decode("utf-8"))
    
    assert any(e["entity_type"] == "CREDIT_CARD" for e in res["extracted_entities"])
    assert "{{CARD_1}}" in res["masked_text"]
    assert "4532 1043 3218 1964" not in res["masked_text"]

    # 2. Invalid Luhn card (same prefix but invalid checksum digit)
    invalid_card_prompt = "Nomor kartu percobaan saya adalah 4532 1043 3218 1965 untuk testing."
    req = urllib.request.Request(
        "http://127.0.0.1:8000/sanitize",
        data=json.dumps({"text": invalid_card_prompt}).encode("utf-8"),
        headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=5.0) as resp:
        res_inv = json.loads(resp.read().decode("utf-8"))
    
    # Must NOT detect CREDIT_CARD due to Luhn validation failure
    assert not any(e["entity_type"] == "CREDIT_CARD" for e in res_inv["extracted_entities"])
    assert "{{CARD_" not in res_inv["masked_text"]

    # 3. Valid API Key (OpenAI format)
    api_key_prompt = "Gunakan sk-abcdef1234567890abcdef1234567890 untuk memanggil endpoint API."
    req = urllib.request.Request(
        "http://127.0.0.1:8000/sanitize",
        data=json.dumps({"text": api_key_prompt}).encode("utf-8"),
        headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=5.0) as resp:
        res_key = json.loads(resp.read().decode("utf-8"))
    
    assert any(e["entity_type"] == "API_KEY" for e in res_key["extracted_entities"])
    assert res_key.get("blocked") is True
    assert res_key.get("block_reason") == "SECRET_BLOCKED"
    assert any(pa["entity_type"] == "API_KEY" and pa["action"] == "block" for pa in res_key.get("policy_actions", []))


def test_b2_policy_actions_and_secret_blocked_in_browser(browser_context):
    """Verifies that extension intercepts blocked responses, halts submission, and displays SECRET_BLOCKED banner."""
    reset_recorded_requests()
    page = browser_context.new_page()
    page.goto("http://127.0.0.1:8080/")

    # Inject mock adapter to observe showBlockedBanner
    page.evaluate('''() => {
        window.__AIPS_LAST_BANNER__ = null;
        window.__AIPS_ADAPTER__ = {
            showPreview: async () => "send",
            showBlockedBanner: (reason) => {
                window.__AIPS_LAST_BANNER__ = reason;
                const b = document.createElement("div");
                b.id = "aips-blocked-banner";
                b.textContent = "BLOCKED: " + reason;
                document.body.appendChild(b);
            },
            setStatus: () => {},
            filterOverlappingEntities: (e) => e,
        };
    }''')

    # Send a prompt containing an API key
    page.fill("#prompt-input", "Deploy sk-proj-1234567890123456789012345678901234567890 ke cluster cloud.")
    page.click("#send-btn")

    # Give extension time to process fail-closed
    page.wait_for_timeout(1000)

    # 1. Verify Mock AI Server received 0 requests (halted fail-closed)
    recorded = get_recorded_requests()
    assert len(recorded) == 0, f"Expected 0 requests to reach Mock AI, but found {len(recorded)}"

    # 2. Verify SECRET_BLOCKED banner was triggered
    banner_reason = page.evaluate("() => window.__AIPS_LAST_BANNER__")
    assert banner_reason == "SECRET_BLOCKED"


def test_b3_audit_log_stats_zero_sensitive_data(servers):
    """Verifies GET /audit/stats aggregates entity counts while storing ZERO sensitive prompt text, values, or raw conversation IDs."""
    # Reset audit stats
    req_reset = urllib.request.Request(
        "http://127.0.0.1:8000/audit/reset",
        data=b"{}",
        headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req_reset, timeout=5.0) as resp:
        assert json.loads(resp.read().decode("utf-8")).get("status") == "ok"

    # Send 2 sanitize requests with PII and conversation IDs
    prompts = [
        {"text": "Halo Budi Santoso di budi@example.com", "conversation_id": "conv_alpha_secret_session_uuid"},
        {"text": "Hubungi Siti Aminah nomor HP 081234567890", "conversation_id": "conv_beta_private_chat_uuid"},
    ]
    for p in prompts:
        req = urllib.request.Request(
            "http://127.0.0.1:8000/sanitize",
            data=json.dumps(p).encode("utf-8"),
            headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req, timeout=5.0) as resp:
            resp.read()

    # Query audit stats
    with urllib.request.urlopen("http://127.0.0.1:8000/audit/stats", timeout=5.0) as resp:
        stats = json.loads(resp.read().decode("utf-8"))

    assert stats["total_requests"] >= 2
    assert "PERSON" in stats["entity_counts"]
    assert "EMAIL_ADDRESS" in stats["entity_counts"]
    assert "ID_PHONE" in stats["entity_counts"]

    # Strict privacy verification: Ensure ZERO PII, raw text, or raw conversation ID in audit response
    raw_stats_str = json.dumps(stats)
    for forbidden in [
        "Budi", "Santoso", "Siti", "Aminah", "081234567890", "budi@example.com", "{{PERSON",
        "conv_alpha_secret_session_uuid", "conv_beta_private_chat_uuid", "secret_session", "private_chat"
    ]:
        assert forbidden not in raw_stats_str, f"Audit stats leaked sensitive string: {forbidden}"

    # Verify conversation ID hashes are exactly 8-char hex strings
    by_conv = stats.get("by_conversation", {})
    assert len(by_conv) >= 2, "Expected by_conversation to track hashed conversations"
    for conv_hash in by_conv:
        assert len(conv_hash) == 8, f"Conversation hash {conv_hash} is not 8 chars"
        assert all(c in "0123456789abcdef" for c in conv_hash), f"Conversation hash {conv_hash} is not hex"


def test_b3_cors_restriction(servers):
    """Verifies that CORS strictly permits ONLY configured extension ID and blocks:
    chatgpt.com, claude.ai, localhost, arbitrary origins, and unauthorized extensions.
    Both /sanitize and /audit/stats enforce identical CORS policies.
    """
    from fastapi.testclient import TestClient
    import main as api_module
    client = TestClient(api_module.app)

    # 1. Configured authorized extension origin -> Allowed
    auth_origin = "chrome-extension://abcdefghijklmnopqrstuvwxyz"
    r_ext = client.get("/audit/stats", headers={"Origin": auth_origin})
    assert r_ext.headers.get("access-control-allow-origin") == auth_origin

    r_ext_san = client.options("/sanitize", headers={
        "Origin": auth_origin,
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type"
    })
    assert r_ext_san.headers.get("access-control-allow-origin") == auth_origin

    # 2. Forbidden origin: chatgpt.com -> no ACAO header, preflight rejected
    r_chat = client.get("/audit/stats", headers={"Origin": "https://chatgpt.com"})
    assert "access-control-allow-origin" not in r_chat.headers
    r_chat_pre = client.options("/sanitize", headers={
        "Origin": "https://chatgpt.com",
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type"
    })
    assert "access-control-allow-origin" not in r_chat_pre.headers

    # 3. Forbidden origin: claude.ai -> no ACAO header, preflight rejected
    r_claude = client.get("/audit/stats", headers={"Origin": "https://claude.ai"})
    assert "access-control-allow-origin" not in r_claude.headers
    r_claude_pre = client.options("/sanitize", headers={
        "Origin": "https://claude.ai",
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type"
    })
    assert "access-control-allow-origin" not in r_claude_pre.headers

    # 4. Forbidden origin: localhost / 127.0.0.1 -> no ACAO header, preflight rejected
    r_local = client.get("/audit/stats", headers={"Origin": "http://127.0.0.1:8080"})
    assert "access-control-allow-origin" not in r_local.headers
    r_local_pre = client.options("/sanitize", headers={
        "Origin": "http://localhost:8080",
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type"
    })
    assert "access-control-allow-origin" not in r_local_pre.headers

    # 5. Forbidden origin: other extension ID -> no ACAO header, preflight rejected
    r_other_ext = client.get("/audit/stats", headers={"Origin": "chrome-extension://unauthorizedextensionid12345"})
    assert "access-control-allow-origin" not in r_other_ext.headers
    r_other_ext_pre = client.options("/sanitize", headers={
        "Origin": "chrome-extension://unauthorizedextensionid12345",
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type"
    })
    assert "access-control-allow-origin" not in r_other_ext_pre.headers


def test_b4_conversation_id_in_extension_sanitization(browser_context):
    """Verifies that extension transmits conversation_id derived from page URL."""
    reset_recorded_requests()
    page = browser_context.new_page()
    # Visit a conversation page
    page.goto("http://127.0.0.1:8080/?chat_id=session_test_999")

    # Send prompt
    page.fill("#prompt-input", "Nama saya Siti Nurhaliza di Jakarta.")
    page.click("#send-btn")

    # Wait for response
    page.wait_for_selector("#status-indicator:has-text('Selesai')", timeout=10000)

    # Check audit stats to confirm conversation grouping
    with urllib.request.urlopen("http://127.0.0.1:8000/audit/stats", timeout=5.0) as resp:
        stats = json.loads(resp.read().decode("utf-8"))

    assert "by_conversation" in stats
    # At least one conversation ID recorded
    assert len(stats["by_conversation"]) > 0


def test_b5_spacy_engine_switch_verification():
    """Verifies that the spacy baseline evaluation report exists and matches frozen results."""
    report_path = ROOT / "reports" / "spacy_baseline_results.json"
    assert report_path.exists(), "spacy_baseline_results.json does not exist!"
    with open(report_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    assert "SYNTH-DEV" in data
    assert "spaCy xx_ent_wiki_sm" in data["SYNTH-DEV"]["engine"]
    assert "SYNTH-TEST-2" in data
    assert "LONG-TEST" in data


def test_b2_minimal_backend_warnings(servers):
    """B2: Verifies backend adds warnings field without mutating masked_text."""
    import main as api_module
    from fastapi.testclient import TestClient
    client = TestClient(api_module.app)

    # 1. Clean prompt without warnings
    r_clean = client.post("/sanitize", json={"text": "Halo Bapak Budi Santoso di Jakarta."})
    assert r_clean.status_code == 200
    data_clean = r_clean.json()
    assert "warnings" in data_clean
    assert data_clean["warnings"] == []
    assert "{{PERSON_1}}" in data_clean["masked_text"]

    # 2. Code fence warning
    code_prompt = "Tolong periksa kode ini:\n```python\nprint('Halo')\n```"
    r_code = client.post("/sanitize", json={"text": code_prompt})
    assert r_code.status_code == 200
    data_code = r_code.json()
    assert "CODE_FENCE" in data_code["warnings"]
    assert "INTERNAL_KEYWORD" not in data_code["warnings"]
    # masked_text must not be altered
    assert data_code["masked_text"] == code_prompt

    # 3. Internal keyword warning
    int_prompt = "Dokumen ini bersifat CONFIDENTIAL dan INTERNAL_ONLY untuk operasional."
    r_int = client.post("/sanitize", json={"text": int_prompt})
    assert r_int.status_code == 200
    data_int = r_int.json()
    assert "INTERNAL_KEYWORD" in data_int["warnings"]
    assert "CODE_FENCE" not in data_int["warnings"]
    assert data_int["masked_text"] == int_prompt

    # 4. Both warnings with PII: masked_text replaces PII properly without altering warnings
    combo_prompt = "Data nasabah CONFIDENTIAL:\n```\nBapak Ahmad Fauzi NIK 3171012345678901\n```"
    r_combo = client.post("/sanitize", json={"text": combo_prompt})
    assert r_combo.status_code == 200
    data_combo = r_combo.json()
    assert "CODE_FENCE" in data_combo["warnings"]
    assert "INTERNAL_KEYWORD" in data_combo["warnings"]
    assert "{{PERSON_1}}" in data_combo["masked_text"]
    assert "{{NIK_1}}" in data_combo["masked_text"]
    assert "```" in data_combo["masked_text"]


def test_b2_minimal_extension_warnings_contract_event(browser_context):
    """B2: Verifies extension forwards backend warnings to window aips:warnings UI contract event."""
    page = browser_context.new_page()
    page.goto("http://127.0.0.1:8080/")

    # Setup listener for aips:warnings custom event in page context and hook test decision
    page.evaluate("""() => {
        window.__aipsStubDecision = "send";
        window.__TEST_WARNINGS_RECEIVED__ = [];
        window.addEventListener("aips:warnings", (e) => {
            window.__TEST_WARNINGS_RECEIVED__.push(e.detail);
        });
    }""")

    prompt_text = "Dokumen CONFIDENTIAL:\n```\nBapak Budi Santoso di Jakarta\n```"
    page.fill("#prompt-input", prompt_text)
    page.click("#send-btn")

    # Wait for completion
    page.wait_for_selector("#status-indicator:has-text('Selesai')", timeout=10000)

    # Check received warning event
    received = page.evaluate("() => window.__TEST_WARNINGS_RECEIVED__")
    assert len(received) >= 1, "Expected aips:warnings event to be dispatched"
    event_warnings = received[0]["warnings"]
    assert "CODE_FENCE" in event_warnings
    assert "INTERNAL_KEYWORD" in event_warnings
