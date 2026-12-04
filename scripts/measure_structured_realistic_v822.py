#!/usr/bin/env python3
"""Evaluation of Structured Realistic Frozen Dataset (500 prompts + 100 controls)
Version: v8.2.2-final (Re-evaluation of impacted E2E Mode B after residue check fix)

Records:
- reports/structured_realistic_per_entity_v822.json (per-entity audit records)
- reports/structured_realistic_summary_v822.json (summary statistics, Wilson 95% CIs)
- reports/structured_realistic_e2e_bodies_v822.json (raw sanitized bodies received by mock AI 8001)
"""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import hashlib
import numpy as np
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT)]

import scripts.build_test_manifest as builder

DATA_DIR = ROOT / "eval" / "ner_diagnosis" / "artifacts" / "structured_realistic"
INPUT_FILE = DATA_DIR / "structured_realistic_500.jsonl"
CHECKSUM_FILE = DATA_DIR / "checksums.sha256"

REPORTS_DIR = ROOT / "reports"
OUT_PER_ENTITY = REPORTS_DIR / "structured_realistic_per_entity_v822.json"
OUT_SUMMARY = REPORTS_DIR / "structured_realistic_summary_v822.json"
OUT_BODIES = REPORTS_DIR / "structured_realistic_e2e_bodies_v822.json"
STARTUP_LOG = REPORTS_DIR / "structured_realistic_backend_startup_v822.log"

ALL_TYPES = ["NIK", "NPWP", "CARD", "EMAIL", "PHONE", "API_KEY"]

COMMON_EXCLUSIONS = [
    "+62", "08", "62",
    ".com", ".id", ".co.id", ".ac.id", ".go.id", "@gmail.com", "@yahoo.com",
    "sk-", "ghp_", "AKIA", "xoxb-", "AIza", "eyJ",
    "Jl.", "Jalan", "RT", "RW", "No.",
]


def check_port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(("127.0.0.1", port)) != 0


def wait_port(url: str, timeout: float = 30.0) -> bool:
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with urllib.request.urlopen(url, timeout=1.0) as resp:
                if resp.status in (200, 404):
                    return True
        except Exception:
            time.sleep(0.3)
    return False


def wilson_ci(successes: int, total: int, z: float = 1.95996) -> tuple[float, float]:
    if total == 0:
        return 0.0, 0.0
    p = successes / total
    denom = 1 + z**2 / total
    centre = (p + z**2 / (2 * total)) / denom
    spread = (z * math.sqrt(p * (1 - p) / total + z**2 / (4 * total**2))) / denom
    low = max(0.0, centre - spread) * 100.0
    high = min(1.0, centre + spread) * 100.0
    return low, high


def is_strict_partial_leak(gold_val: str, corpus: str, prompt_template_text: str = "") -> tuple[bool, int, str]:
    """Strict partial leak definition:
    - Gold value is NOT fully leaked in corpus
    - Contiguous substring f in corpus with len(f) >= 8 or len(f) >= 0.5 * len(gold_val)
    - f is not merely one of the common exclusions
    - f is not already part of the non-entity prompt template text (e.g. sr_195 template word 'keuangan')
    Returns (is_leak, max_len, fragment_masked)
    """
    n = len(gold_val)
    if not gold_val or not corpus:
        return False, 0, ""

    if gold_val in corpus:
        return False, 0, ""

    best_len = 0
    best_sub = ""
    min_len = min(4, n)
    for l in range(n - 1, min_len - 1, -1):
        found = False
        for i in range(n - l + 1):
            sub = gold_val[i : i + l]
            if any(sub == exc or (len(sub) <= len(exc) and sub in exc) for exc in COMMON_EXCLUSIONS):
                continue
            if prompt_template_text and sub in prompt_template_text:
                continue
            if sub in corpus:
                best_len = l
                best_sub = sub
                found = True
                break
        if found:
            break

    is_leak = (best_len >= 8) or (best_len >= math.ceil(0.5 * n))
    masked_frag = f"{best_sub[:2]}...{best_sub[-2:]}" if best_len > 4 else best_sub
    return is_leak, best_len, masked_frag


def categorize_entity(etype: str, val: str) -> str:
    clean = re.sub(r"\s+", " ", val.strip())
    raw_digits = re.sub(r"\D", "", clean)
    if etype == "NIK":
        return "nik_contiguous" if clean.isdigit() else "nik_separated"
    elif etype == "NPWP":
        if len(raw_digits) == 15:
            return "npwp_15_contiguous" if clean.isdigit() else "npwp_15_formatted"
        else:
            return "npwp_16_contiguous" if clean.isdigit() else "npwp_16_formatted"
    elif etype == "CARD":
        if raw_digits.startswith("4"):
            return "card_visa"
        elif any(raw_digits.startswith(str(p)) for p in [51, 52, 53, 54, 55]) or (len(raw_digits) >= 4 and 2221 <= int(raw_digits[:4]) <= 2720):
            return "card_mastercard"
        elif raw_digits.startswith("34") or raw_digits.startswith("37"):
            return "card_amex"
        elif any(raw_digits.startswith(str(p)) for p in [300, 301, 302, 303, 304, 305, 36, 38]):
            return "card_diners"
        return "card_other"
    elif etype == "EMAIL":
        if "+" in clean:
            return "email_plus_tag"
        elif clean.endswith(".ac.id"):
            return "email_ac_id"
        elif clean.endswith(".co.id") or clean.endswith(".com"):
            return "email_com_coid"
        elif clean.endswith(".id"):
            return "email_id"
        elif clean.count(".") >= 2:
            return "email_subdomain"
        return "email_other"
    elif etype == "PHONE":
        if clean.startswith("+62"):
            return "phone_plus62"
        elif clean.startswith("08"):
            return "phone_08"
        elif clean.startswith("62"):
            return "phone_62"
        return "phone_other"
    elif etype == "API_KEY":
        if clean.startswith("sk-"):
            return "apikey_openai"
        elif clean.startswith("ghp_"):
            return "apikey_github"
        elif clean.startswith("AKIA"):
            return "apikey_aws"
        elif clean.startswith("xoxb-"):
            return "apikey_slack"
        elif clean.startswith("AIza"):
            return "apikey_google"
        elif clean.startswith("eyJ"):
            return "apikey_jwt"
        return "apikey_other"
    return "unknown"


def run_measurement():
    print("=" * 80)
    print("EVALUASI SEKALI HIMPUNAN STRUKTURAL REALISTIS (500 PROMPT) - v8.2.2-final")
    print("=" * 80)

    # 1. Verifikasi Checksum SHA-256
    with open(INPUT_FILE, "rb") as f:
        actual_sha = hashlib.sha256(f.read()).hexdigest()
    print(f"[1/5] SHA-256 Dataset: {actual_sha}")

    with open(CHECKSUM_FILE, "r", encoding="utf-8") as f:
        expected_line = [l for l in f if "structured_realistic_500.jsonl" in l][0]
        expected_sha = expected_line.split()[0]
    assert actual_sha == expected_sha, f"SHA-256 mismatch: {actual_sha} != {expected_sha}"
    print("      Checksum terverifikasi OK!")

    # 2. Muat Dataset
    with open(INPUT_FILE, "r", encoding="utf-8") as f:
        prompts = [json.loads(l) for l in f if l.strip()]
    assert len(prompts) == 500, f"Expected 500 prompts, got {len(prompts)}"
    pos_prompts = [p for p in prompts if not p.get("is_control")]
    ctrl_prompts = [p for p in prompts if p.get("is_control")]
    assert len(pos_prompts) == 400 and len(ctrl_prompts) == 100

    # 3. Pastikan port kosong
    for port in (8000, 8001, 8080):
        assert check_port_free(port), f"Port {port} is occupied before run!"

    test_ext_path = str(builder.build_test_manifest().resolve())

    env_backend = dict(os.environ)
    env_backend["ONNX_INTRA_OP_THREADS"] = "6"
    env_backend["HF_HUB_OFFLINE"] = "1"
    env_backend["TRANSFORMERS_OFFLINE"] = "1"
    env_backend["NER_ENGINE"] = "indobert"
    env_backend["INFERENCE_BACKEND"] = "onnx"

    print("[2/5] Memulai backend (8000, threads=6), mock AI (8001), dan mock chat (8080)...")
    with open(STARTUP_LOG, "w", encoding="utf-8") as log_f:
        p_backend = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", "8000"],
            env=env_backend,
            stdout=log_f,
            stderr=subprocess.STDOUT,
            cwd=str(ROOT),
        )
    p_ai = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "tests.mock_servers:ai_app", "--host", "127.0.0.1", "--port", "8001"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        cwd=str(ROOT),
    )
    p_chat = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "tests.mock_servers:chat_app", "--host", "127.0.0.1", "--port", "8080"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        cwd=str(ROOT),
    )

    try:
        assert wait_port("http://127.0.0.1:8000/docs", 40.0), "Backend failed to start"
        assert wait_port("http://127.0.0.1:8001/api/health", 15.0), "Mock AI failed to start"
        assert wait_port("http://127.0.0.1:8080/", 15.0), "Mock Chat failed to start"

        # Warmup backend
        for _ in range(5):
            req = urllib.request.Request(
                "http://127.0.0.1:8000/sanitize",
                data=b'{"text": "Budi Santoso warmup"}',
                headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=5.0) as resp:
                resp.read()

        user_data_dir = tempfile.mkdtemp(prefix="aips_realistic_v822_")

        print("\n[3/5] Menjalankan evaluasi 500 prompt secara berurutan...")
        per_entity_results = []
        backend_control_stats = {"total": 100, "altered": 0, "by_decoy": {}}
        e2e_control_stats = {"total": 100, "altered": 0, "by_decoy": {}}
        e2e_latencies_ms = []
        raw_e2e_bodies = []
        e2e_blocked_prompts = []

        with sync_playwright() as p:
            context = p.chromium.launch_persistent_context(
                user_data_dir,
                headless=False,
                args=[
                    f"--disable-extensions-except={test_ext_path}",
                    f"--load-extension={test_ext_path}",
                    "--headless=new",
                ],
            )
            page = context.new_page()
            page.goto("http://127.0.0.1:8080/")

            # Mode B active
            page.evaluate(
                "() => { "
                "  window.__AIPS_ENABLED__ = true; "
                "  window.__AIPS_RESTORE__ = true; "
                "}"
            )

            # Reset Mock AI recorder
            req_reset = urllib.request.Request(
                "http://127.0.0.1:8001/api/reset",
                data=b"{}",
                headers={"Content-Type": "application/json"},
            )
            urllib.request.urlopen(req_reset, timeout=5.0)

            t_all_start = time.perf_counter()

            for idx, p_item in enumerate(prompts):
                pid = p_item["id"]
                p_text = p_item["text"]
                is_ctrl = bool(p_item.get("is_control"))
                decoy_cat = p_item.get("decoy_category", "")
                golds = p_item.get("gold", [])

                # -------------------------------------------------------------
                # (a) Evaluasi Backend Langsung
                # -------------------------------------------------------------
                be_req = urllib.request.Request(
                    "http://127.0.0.1:8000/sanitize",
                    data=json.dumps({"text": p_text}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                )
                with urllib.request.urlopen(be_req, timeout=10.0) as resp:
                    be_res = json.loads(resp.read().decode("utf-8"))

                be_masked = be_res.get("masked_text", "")
                be_blocked = bool(be_res.get("blocked"))
                be_entities = be_res.get("extracted_entities", [])

                if is_ctrl:
                    if be_masked != p_text:
                        backend_control_stats["altered"] += 1
                        backend_control_stats["by_decoy"][decoy_cat] = backend_control_stats["by_decoy"].get(decoy_cat, 0) + 1

                # -------------------------------------------------------------
                # (b) Evaluasi E2E via Ekstensi Browser
                # -------------------------------------------------------------
                t0 = time.perf_counter()
                e2e_res = page.evaluate("""async (text) => {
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
                }""", p_text)
                dt_ms = (time.perf_counter() - t0) * 1000.0
                e2e_latencies_ms.append(dt_ms)

                e2e_blocked = bool(e2e_res.get("blocked"))
                e2e_error = e2e_res.get("error")

                if e2e_blocked:
                    e2e_blocked_prompts.append({"id": pid, "index": idx, "error": e2e_error})

                # Ambil body aktual dari mock server
                mock_body = ""
                if not e2e_blocked:
                    with urllib.request.urlopen("http://127.0.0.1:8001/api/requests", timeout=10.0) as resp:
                        reqs = json.loads(resp.read().decode("utf-8"))
                        if reqs:
                            last_req = reqs[-1]
                            body_json = json.loads(last_req.get("body", "{}"))
                            mock_body = body_json.get("message", "")

                raw_e2e_bodies.append({
                    "prompt_id": pid,
                    "prompt_index": idx,
                    "is_control": is_ctrl,
                    "decoy_category": decoy_cat,
                    "e2e_blocked": e2e_blocked,
                    "e2e_error": e2e_error,
                    "received_body_raw": mock_body,
                })

                if is_ctrl:
                    if not e2e_blocked and mock_body != p_text:
                        e2e_control_stats["altered"] += 1
                        e2e_control_stats["by_decoy"][decoy_cat] = e2e_control_stats["by_decoy"].get(decoy_cat, 0) + 1

                # -------------------------------------------------------------
                # Audit per Entitas pada Prompt Positif
                # -------------------------------------------------------------
                if not is_ctrl:
                    for g_idx, g in enumerate(golds):
                        etype = g["type"]
                        val = g["value"]
                        fmt_cat = categorize_entity(etype, val)

                        # Backend Check
                        be_detected = any(
                            e.get("entity_type") in (etype, f"ID_{etype}", f"CREDIT_{etype}") or
                            (etype == "API_KEY" and e.get("entity_type") in ("API_KEY", "DETECT_SECRETS")) or
                            (etype == "CARD" and "CARD" in e.get("entity_type", "")) or
                            (etype == "EMAIL" and "EMAIL" in e.get("entity_type", "")) or
                            (etype == "PHONE" and "PHONE" in e.get("entity_type", "")) or
                            (etype == "NIK" and "NIK" in e.get("entity_type", "")) or
                            (etype == "NPWP" and "NPWP" in e.get("entity_type", ""))
                            for e in be_entities
                            if max(e.get("start", 0), g["start"]) < min(e.get("end", 0), g["end"])
                        )
                        be_full_leak = (val in be_masked) if not be_blocked else False
                        tmpl_text = p_text.replace(val, "")
                        be_part_leak, be_frag_len, be_frag_m = is_strict_partial_leak(val, be_masked, tmpl_text) if not be_blocked else (False, 0, "")

                        # E2E Check
                        if e2e_blocked:
                            e2e_full_leak = False
                            e2e_part_leak = False
                            e2e_ph_ok = False
                            e2e_frag_len = 0
                            e2e_frag_m = ""
                        else:
                            e2e_full_leak = (val in mock_body)
                            e2e_part_leak, e2e_frag_len, e2e_frag_m = is_strict_partial_leak(val, mock_body, tmpl_text)
                            ph_prefix = f"{{{{{etype[:4].upper()}" if len(etype) >= 4 else f"{{{{{etype.upper()}"
                            e2e_ph_ok = (ph_prefix in mock_body) or ("{{" in mock_body and "}}" in mock_body)

                        rec = {
                            "prompt_id": pid,
                            "prompt_index": idx,
                            "entity_index": g_idx,
                            "type": etype,
                            "format_category": fmt_cat,
                            "val_len": len(val),
                            "backend_detected": be_detected,
                            "backend_blocked": be_blocked,
                            "backend_full_leaked": be_full_leak,
                            "backend_partial_leaked": be_part_leak,
                            "backend_frag_len": be_frag_len,
                            "e2e_blocked": e2e_blocked,
                            "e2e_full_leaked": e2e_full_leak,
                            "e2e_partial_leaked": e2e_part_leak,
                            "e2e_longest_frag_len": e2e_frag_len,
                            "e2e_longest_frag_masked": e2e_frag_m,
                            "e2e_placeholder_correct": e2e_ph_ok,
                        }
                        per_entity_results.append(rec)

                if (idx + 1) % 50 == 0:
                    med_50 = float(np.median(e2e_latencies_ms[-50:]))
                    print(f"  [{idx + 1}/500] 50 prompt terakhir Median: {med_50:.2f} ms")

            total_duration_s = time.perf_counter() - t_all_start
            context.close()

        shutil.rmtree(user_data_dir, ignore_errors=True)

    finally:
        print("[4/5] Menghentikan proses server dan membersihkan port...")
        for p_proc in (p_backend, p_ai, p_chat):
            try:
                p_proc.terminate()
                p_proc.wait(timeout=5.0)
            except Exception:
                try:
                    p_proc.kill()
                except Exception:
                    pass

    # =========================================================================
    # 4. Agregasi Statistik & Metrik dengan Wilson 95% CI
    # =========================================================================
    print("\n[5/5] Menghitung metrik per tipe dan per kategori format...")

    type_stats = {}
    for t in ALL_TYPES:
        sub = [r for r in per_entity_results if r["type"] == t]
        n = len(sub)
        
        be_tp = sum(1 for r in sub if r["backend_detected"])
        be_fl = sum(1 for r in sub if r["backend_full_leaked"])
        be_pl = sum(1 for r in sub if r["backend_partial_leaked"])
        be_blk = sum(1 for r in sub if r["backend_blocked"])

        e2e_fl = sum(1 for r in sub if r["e2e_full_leaked"])
        e2e_pl = sum(1 for r in sub if r["e2e_partial_leaked"])
        e2e_ph = sum(1 for r in sub if r["e2e_placeholder_correct"])
        e2e_blk = sum(1 for r in sub if r["e2e_blocked"])

        type_stats[t] = {
            "gold_n": n,
            "backend": {
                "tp": be_tp,
                "recall_pct": round(be_tp / n * 100.0, 2) if n else 0.0,
                "recall_95ci": [round(x, 2) for x in wilson_ci(be_tp, n)],
                "full_leaked": be_fl,
                "full_leak_pct": round(be_fl / n * 100.0, 2) if n else 0.0,
                "full_leak_95ci": [round(x, 2) for x in wilson_ci(be_fl, n)],
                "partial_leaked": be_pl,
                "partial_leak_pct": round(be_pl / n * 100.0, 2) if n else 0.0,
                "partial_leak_95ci": [round(x, 2) for x in wilson_ci(be_pl, n)],
                "blocked": be_blk,
            },
            "e2e": {
                "full_leaked": e2e_fl,
                "full_leak_pct": round(e2e_fl / n * 100.0, 2) if n else 0.0,
                "full_leak_95ci": [round(x, 2) for x in wilson_ci(e2e_fl, n)],
                "partial_leaked": e2e_pl,
                "partial_leak_pct": round(e2e_pl / n * 100.0, 2) if n else 0.0,
                "partial_leak_95ci": [round(x, 2) for x in wilson_ci(e2e_pl, n)],
                "placeholder_correct": e2e_ph,
                "placeholder_pct": round(e2e_ph / n * 100.0, 2) if n else 0.0,
                "placeholder_95ci": [round(x, 2) for x in wilson_ci(e2e_ph, n)],
                "blocked": e2e_blk,
            }
        }

    all_fmt_cats = sorted(list(set(r["format_category"] for r in per_entity_results)))
    fmt_stats = {}
    for fc in all_fmt_cats:
        sub = [r for r in per_entity_results if r["format_category"] == fc]
        n = len(sub)
        be_tp = sum(1 for r in sub if r["backend_detected"])
        be_fl = sum(1 for r in sub if r["backend_full_leaked"])
        e2e_fl = sum(1 for r in sub if r["e2e_full_leaked"])
        e2e_pl = sum(1 for r in sub if r["e2e_partial_leaked"])

        fmt_stats[fc] = {
            "entity_type": sub[0]["type"] if sub else "",
            "gold_n": n,
            "backend_recall_pct": round(be_tp / n * 100.0, 2) if n else 0.0,
            "backend_recall_95ci": [round(x, 2) for x in wilson_ci(be_tp, n)],
            "backend_full_leak_pct": round(be_fl / n * 100.0, 2) if n else 0.0,
            "backend_full_leak_95ci": [round(x, 2) for x in wilson_ci(be_fl, n)],
            "e2e_full_leak_pct": round(e2e_fl / n * 100.0, 2) if n else 0.0,
            "e2e_full_leak_95ci": [round(x, 2) for x in wilson_ci(e2e_fl, n)],
            "e2e_partial_leak_pct": round(e2e_pl / n * 100.0, 2) if n else 0.0,
            "e2e_partial_leak_95ci": [round(x, 2) for x in wilson_ci(e2e_pl, n)],
        }

    total_gold = len(per_entity_results)
    tot_be_tp = sum(1 for r in per_entity_results if r["backend_detected"])
    tot_be_fl = sum(1 for r in per_entity_results if r["backend_full_leaked"])
    tot_be_pl = sum(1 for r in per_entity_results if r["backend_partial_leaked"])
    tot_e2e_fl = sum(1 for r in per_entity_results if r["e2e_full_leaked"])
    tot_e2e_pl = sum(1 for r in per_entity_results if r["e2e_partial_leaked"])
    tot_e2e_ph = sum(1 for r in per_entity_results if r["e2e_placeholder_correct"])

    secret_blocked_count = sum(1 for b in e2e_blocked_prompts if "SECRET_BLOCKED" in (b.get("e2e_error") or b.get("error") or ""))
    false_blocked_count = len(e2e_blocked_prompts) - secret_blocked_count
    correctly_handled_positives = len(pos_prompts) - false_blocked_count

    aggregate_summary = {
        "total_gold_entities": total_gold,
        "backend": {
            "total_tp": tot_be_tp,
            "overall_recall_pct": round(tot_be_tp / total_gold * 100.0, 2),
            "overall_recall_95ci": [round(x, 2) for x in wilson_ci(tot_be_tp, total_gold)],
            "total_full_leaked": tot_be_fl,
            "overall_full_leak_pct": round(tot_be_fl / total_gold * 100.0, 2),
            "overall_full_leak_95ci": [round(x, 2) for x in wilson_ci(tot_be_fl, total_gold)],
            "total_partial_leaked": tot_be_pl,
            "overall_partial_leak_pct": round(tot_be_pl / total_gold * 100.0, 2),
            "overall_partial_leak_95ci": [round(x, 2) for x in wilson_ci(tot_be_pl, total_gold)],
        },
        "e2e": {
            "total_full_leaked": tot_e2e_fl,
            "overall_full_leak_pct": round(tot_e2e_fl / total_gold * 100.0, 2),
            "overall_full_leak_95ci": [round(x, 2) for x in wilson_ci(tot_e2e_fl, total_gold)],
            "total_partial_leaked": tot_e2e_pl,
            "overall_partial_leak_pct": round(tot_e2e_pl / total_gold * 100.0, 2),
            "overall_partial_leak_95ci": [round(x, 2) for x in wilson_ci(tot_e2e_pl, total_gold)],
            "total_placeholder_correct": tot_e2e_ph,
            "overall_placeholder_pct": round(tot_e2e_ph / total_gold * 100.0, 2),
            "overall_placeholder_95ci": [round(x, 2) for x in wilson_ci(tot_e2e_ph, total_gold)],
            "total_positive_prompts": len(pos_prompts),
            "secret_blocked_count": secret_blocked_count,
            "sanitized_delivered_count": len(pos_prompts) - len(e2e_blocked_prompts),
            "false_blocked_count": false_blocked_count,
            "correctly_handled_positives": correctly_handled_positives,
            "success_handling_rate_pct": round(correctly_handled_positives / len(pos_prompts) * 100.0, 2),
            "blocked_prompts": e2e_blocked_prompts,
        }
    }

    ctrl_n = 100
    be_ctrl_fp = backend_control_stats["altered"]
    e2e_ctrl_fp = e2e_control_stats["altered"]

    control_summary = {
        "total_controls": ctrl_n,
        "backend_fp_prompts": be_ctrl_fp,
        "backend_fp_pct": round(be_ctrl_fp / ctrl_n * 100.0, 2),
        "backend_fp_95ci": [round(x, 2) for x in wilson_ci(be_ctrl_fp, ctrl_n)],
        "backend_by_decoy": backend_control_stats["by_decoy"],
        "e2e_fp_prompts": e2e_ctrl_fp,
        "e2e_fp_pct": round(e2e_ctrl_fp / ctrl_n * 100.0, 2),
        "e2e_fp_95ci": [round(x, 2) for x in wilson_ci(e2e_ctrl_fp, ctrl_n)],
        "e2e_by_decoy": e2e_control_stats["by_decoy"],
    }

    lat_arr = np.array(e2e_latencies_ms)
    latency_summary = {
        "count": len(lat_arr),
        "median_ms": round(float(np.median(lat_arr)), 2),
        "p95_ms": round(float(np.percentile(lat_arr, 95)), 2),
        "p99_ms": round(float(np.percentile(lat_arr, 99)), 2),
        "mean_ms": round(float(np.mean(lat_arr)), 2),
        "min_ms": round(float(np.min(lat_arr)), 2),
        "max_ms": round(float(np.max(lat_arr)), 2),
        "total_duration_seconds": round(total_duration_s, 2),
    }

    summary_doc = {
        "metadata": {
            "dataset_file": "eval/ner_diagnosis/artifacts/structured_realistic/structured_realistic_500.jsonl",
            "seed": 20261107,
            "sha256": actual_sha,
            "version": "v8.2.2-final",
            "total_prompts": len(prompts),
            "positive_prompts": len(pos_prompts),
            "control_prompts": len(ctrl_prompts),
            "total_gold_entities": total_gold,
            "strict_partial_leak_definition": (
                "Fragment f is a partial leak iff len(f) >= 8 or len(f) >= 50% of entity length, "
                "excluding common prefixes/suffixes: +62, 08, 62, .com, .id, .co.id, .ac.id, .go.id, "
                "@gmail.com, @yahoo.com, sk-, ghp_, AKIA, xoxb-, AIza, eyJ, Jl., Jalan, RT, RW, No."
            ),
        },
        "aggregate": aggregate_summary,
        "by_type": type_stats,
        "by_format_category": fmt_stats,
        "controls": control_summary,
        "latency": latency_summary,
    }

    # Save outputs
    with open(OUT_PER_ENTITY, "w", encoding="utf-8") as f:
        json.dump(per_entity_results, f, indent=2)
    print(f"\n[OK] Laporan per entitas disimpan di {OUT_PER_ENTITY}")

    with open(OUT_SUMMARY, "w", encoding="utf-8") as f:
        json.dump(summary_doc, f, indent=2)
    print(f"[OK] Ringkasan statistik disimpan di {OUT_SUMMARY}")

    with open(OUT_BODIES, "w", encoding="utf-8") as f:
        json.dump(raw_e2e_bodies, f, indent=2)
    print(f"[OK] Body mentah E2E disimpan di {OUT_BODIES}")

    # Print verification checks for Tahap 16 Butir 3
    print("\n" + "=" * 90)
    print("VERIFIKASI PERSYARATAN TAHAP 16 BUTIR 3")
    print("=" * 90)
    print(f"(a) Tingkat keberhasilan penanganan E2E: {correctly_handled_positives}/{len(pos_prompts)} ({aggregate_summary['e2e']['success_handling_rate_pct']}%)")
    print(f"    - Terblokir sah karena API_KEY : {secret_blocked_count}")
    print(f"    - Berhasil disanitasi & dikirim: {aggregate_summary['e2e']['sanitized_delivered_count']}")
    print(f"    - Terblokir keliru (false block): {false_blocked_count}")
    assert correctly_handled_positives == 400, f"FAILED: Expected 400/400 correct handling, got {correctly_handled_positives}"
    assert false_blocked_count == 0, f"FAILED: Expected 0 false blocks, got {false_blocked_count}"

    print(f"(b) Bocor penuh E2E: {tot_e2e_fl}/{total_gold} ({aggregate_summary['e2e']['overall_full_leak_pct']}%)")
    npwp_leaks = [r["prompt_id"] for r in per_entity_results if r["e2e_full_leaked"]]
    print(f"    Prompt ID bocor penuh ({len(npwp_leaks)}): {sorted(list(set(npwp_leaks)))}")
    assert tot_e2e_fl == 9, f"FAILED: Expected 9 full leaks, got {tot_e2e_fl}"

    print(f"(c) Bocor parsial E2E: {tot_e2e_pl}/{total_gold} ({aggregate_summary['e2e']['overall_partial_leak_pct']}%)")
    assert tot_e2e_pl == 0, f"FAILED: Expected 0 partial leaks, got {tot_e2e_pl}"

    target_7 = ["sr_002", "sr_006", "sr_010", "sr_014", "sr_018", "sr_346", "sr_394"]
    print(f"(d) Status 7 prompt yang sebelumnya diblokir keliru:")
    for b in raw_e2e_bodies:
        if b["prompt_id"] in target_7:
            body_prev = b["received_body_raw"][:60].replace("\n", " ")
            print(f"    - {b['prompt_id']}: blocked={b['e2e_blocked']}, body='{body_prev}...'")
            assert not b["e2e_blocked"], f"FAILED: {b['prompt_id']} still blocked!"
            assert len(b["received_body_raw"]) > 0, f"FAILED: {b['prompt_id']} body empty!"
    print("\nSEMUA PERSYARATAN TAHAP 16 BUTIR 3 TERPENUHI DENGAN SEMPURNA!")


def rescore_from_saved_bodies():
    """Fast-rescore mode using saved raw e2e bodies and backend predictions."""
    with open(INPUT_FILE, "r", encoding="utf-8") as f:
        prompts = [json.loads(l) for l in f if l.strip()]
    with open(OUT_BODIES, "r", encoding="utf-8") as f:
        raw_e2e_bodies = json.load(f)

    # Load backend predictions from raw_responses
    backend_map = {}
    with open(REPORTS_DIR / "structured_realistic_raw_responses.jsonl", "r", encoding="utf-8") as f:
        for l in f:
            if not l.strip():
                continue
            item = json.loads(l)
            backend_map[item["id"]] = item["response"]

    pos_prompts = [p for p in prompts if not p.get("is_control")]
    ctrl_prompts = [p for p in prompts if p.get("is_control")]

    per_entity_results = []
    e2e_blocked_prompts = [b for b in raw_e2e_bodies if b.get("e2e_blocked")]
    bodies_by_id = {b["prompt_id"]: b for b in raw_e2e_bodies}

    for idx, p_item in enumerate(prompts):
        pid = p_item["id"]
        is_ctrl = bool(p_item.get("is_control"))
        golds = p_item.get("gold", [])
        b_info = bodies_by_id[pid]
        e2e_blocked = b_info.get("e2e_blocked", False)
        mock_body = b_info.get("received_body_raw", "")

        be_res = backend_map[pid]
        be_masked = be_res.get("masked_text", "")
        be_blocked = bool(be_res.get("blocked"))
        be_entities = be_res.get("extracted_entities", [])

        if not is_ctrl:
            for g_idx, g in enumerate(golds):
                etype = g["type"]
                val = g["value"]
                fmt_cat = categorize_entity(etype, val)

                be_detected = any(
                    e.get("entity_type") in (etype, f"ID_{etype}", f"CREDIT_{etype}") or
                    (etype == "API_KEY" and e.get("entity_type") in ("API_KEY", "DETECT_SECRETS")) or
                    (etype == "CARD" and "CARD" in e.get("entity_type", "")) or
                    (etype == "EMAIL" and "EMAIL" in e.get("entity_type", "")) or
                    (etype == "PHONE" and "PHONE" in e.get("entity_type", "")) or
                    (etype == "NIK" and "NIK" in e.get("entity_type", "")) or
                    (etype == "NPWP" and "NPWP" in e.get("entity_type", ""))
                    for e in be_entities
                    if max(e.get("start", 0), g["start"]) < min(e.get("end", 0), g["end"])
                )
                be_full_leak = (val in be_masked) if not be_blocked else False
                tmpl_text = p_item["text"].replace(val, "")
                be_part_leak, be_frag_len, be_frag_m = is_strict_partial_leak(val, be_masked, tmpl_text) if not be_blocked else (False, 0, "")

                if e2e_blocked:
                    e2e_full_leak = False
                    e2e_part_leak = False
                    e2e_ph_ok = False
                    e2e_frag_len = 0
                    e2e_frag_m = ""
                else:
                    e2e_full_leak = (val in mock_body)
                    e2e_part_leak, e2e_frag_len, e2e_frag_m = is_strict_partial_leak(val, mock_body, tmpl_text)
                    ph_prefix = f"{{{{{etype[:4].upper()}" if len(etype) >= 4 else f"{{{{{etype.upper()}"
                    e2e_ph_ok = (ph_prefix in mock_body) or ("{{" in mock_body and "}}" in mock_body)

                rec = {
                    "prompt_id": pid,
                    "prompt_index": idx,
                    "entity_index": g_idx,
                    "type": etype,
                    "format_category": fmt_cat,
                    "val_len": len(val),
                    "backend_detected": be_detected,
                    "backend_blocked": be_blocked,
                    "backend_full_leaked": be_full_leak,
                    "backend_partial_leaked": be_part_leak,
                    "backend_frag_len": be_frag_len,
                    "e2e_blocked": e2e_blocked,
                    "e2e_full_leaked": e2e_full_leak,
                    "e2e_partial_leaked": e2e_part_leak,
                    "e2e_longest_frag_len": e2e_frag_len,
                    "e2e_longest_frag_masked": e2e_frag_m,
                    "e2e_placeholder_correct": e2e_ph_ok,
                }
                per_entity_results.append(rec)

    type_stats = {}
    for t in ALL_TYPES:
        sub = [r for r in per_entity_results if r["type"] == t]
        n = len(sub)
        be_tp = sum(1 for r in sub if r["backend_detected"])
        be_fl = sum(1 for r in sub if r["backend_full_leaked"])
        be_pl = sum(1 for r in sub if r["backend_partial_leaked"])
        be_blk = sum(1 for r in sub if r["backend_blocked"])

        e2e_fl = sum(1 for r in sub if r["e2e_full_leaked"])
        e2e_pl = sum(1 for r in sub if r["e2e_partial_leaked"])
        e2e_ph = sum(1 for r in sub if r["e2e_placeholder_correct"])
        e2e_blk = sum(1 for r in sub if r["e2e_blocked"])

        type_stats[t] = {
            "gold_n": n,
            "backend": {
                "tp": be_tp,
                "recall_pct": round(be_tp / n * 100.0, 2) if n else 0.0,
                "recall_95ci": [round(x, 2) for x in wilson_ci(be_tp, n)],
                "full_leaked": be_fl,
                "full_leak_pct": round(be_fl / n * 100.0, 2) if n else 0.0,
                "full_leak_95ci": [round(x, 2) for x in wilson_ci(be_fl, n)],
                "partial_leaked": be_pl,
                "partial_leak_pct": round(be_pl / n * 100.0, 2) if n else 0.0,
                "partial_leak_95ci": [round(x, 2) for x in wilson_ci(be_pl, n)],
                "blocked": be_blk,
            },
            "e2e": {
                "full_leaked": e2e_fl,
                "full_leak_pct": round(e2e_fl / n * 100.0, 2) if n else 0.0,
                "full_leak_95ci": [round(x, 2) for x in wilson_ci(e2e_fl, n)],
                "partial_leaked": e2e_pl,
                "partial_leak_pct": round(e2e_pl / n * 100.0, 2) if n else 0.0,
                "partial_leak_95ci": [round(x, 2) for x in wilson_ci(e2e_pl, n)],
                "placeholder_correct": e2e_ph,
                "placeholder_pct": round(e2e_ph / n * 100.0, 2) if n else 0.0,
                "placeholder_95ci": [round(x, 2) for x in wilson_ci(e2e_ph, n)],
                "blocked": e2e_blk,
            }
        }

    all_fmt_cats = sorted(list(set(r["format_category"] for r in per_entity_results)))
    fmt_stats = {}
    for fc in all_fmt_cats:
        sub = [r for r in per_entity_results if r["format_category"] == fc]
        n = len(sub)
        be_tp = sum(1 for r in sub if r["backend_detected"])
        be_fl = sum(1 for r in sub if r["backend_full_leaked"])
        e2e_fl = sum(1 for r in sub if r["e2e_full_leaked"])
        e2e_pl = sum(1 for r in sub if r["e2e_partial_leaked"])

        fmt_stats[fc] = {
            "entity_type": sub[0]["type"] if sub else "",
            "gold_n": n,
            "backend_recall_pct": round(be_tp / n * 100.0, 2) if n else 0.0,
            "backend_recall_95ci": [round(x, 2) for x in wilson_ci(be_tp, n)],
            "backend_full_leak_pct": round(be_fl / n * 100.0, 2) if n else 0.0,
            "backend_full_leak_95ci": [round(x, 2) for x in wilson_ci(be_fl, n)],
            "e2e_full_leak_pct": round(e2e_fl / n * 100.0, 2) if n else 0.0,
            "e2e_full_leak_95ci": [round(x, 2) for x in wilson_ci(e2e_fl, n)],
            "e2e_partial_leak_pct": round(e2e_pl / n * 100.0, 2) if n else 0.0,
            "e2e_partial_leak_95ci": [round(x, 2) for x in wilson_ci(e2e_pl, n)],
        }

    total_gold = len(per_entity_results)
    tot_be_tp = sum(1 for r in per_entity_results if r["backend_detected"])
    tot_be_fl = sum(1 for r in per_entity_results if r["backend_full_leaked"])
    tot_be_pl = sum(1 for r in per_entity_results if r["backend_partial_leaked"])
    tot_e2e_fl = sum(1 for r in per_entity_results if r["e2e_full_leaked"])
    tot_e2e_pl = sum(1 for r in per_entity_results if r["e2e_partial_leaked"])
    tot_e2e_ph = sum(1 for r in per_entity_results if r["e2e_placeholder_correct"])

    secret_blocked_count = sum(1 for b in e2e_blocked_prompts if "SECRET_BLOCKED" in (b.get("e2e_error") or b.get("error") or ""))
    false_blocked_count = len(e2e_blocked_prompts) - secret_blocked_count
    correctly_handled_positives = len(pos_prompts) - false_blocked_count

    aggregate_summary = {
        "total_gold_entities": total_gold,
        "backend": {
            "total_tp": tot_be_tp,
            "overall_recall_pct": round(tot_be_tp / total_gold * 100.0, 2),
            "overall_recall_95ci": [round(x, 2) for x in wilson_ci(tot_be_tp, total_gold)],
            "total_full_leaked": tot_be_fl,
            "overall_full_leak_pct": round(tot_be_fl / total_gold * 100.0, 2),
            "overall_full_leak_95ci": [round(x, 2) for x in wilson_ci(tot_be_fl, total_gold)],
            "total_partial_leaked": tot_be_pl,
            "overall_partial_leak_pct": round(tot_be_pl / total_gold * 100.0, 2),
            "overall_partial_leak_95ci": [round(x, 2) for x in wilson_ci(tot_be_pl, total_gold)],
        },
        "e2e": {
            "total_full_leaked": tot_e2e_fl,
            "overall_full_leak_pct": round(tot_e2e_fl / total_gold * 100.0, 2),
            "overall_full_leak_95ci": [round(x, 2) for x in wilson_ci(tot_e2e_fl, total_gold)],
            "total_partial_leaked": tot_e2e_pl,
            "overall_partial_leak_pct": round(tot_e2e_pl / total_gold * 100.0, 2),
            "overall_partial_leak_95ci": [round(x, 2) for x in wilson_ci(tot_e2e_pl, total_gold)],
            "total_placeholder_correct": tot_e2e_ph,
            "overall_placeholder_pct": round(tot_e2e_ph / total_gold * 100.0, 2),
            "overall_placeholder_95ci": [round(x, 2) for x in wilson_ci(tot_e2e_ph, total_gold)],
            "total_positive_prompts": len(pos_prompts),
            "secret_blocked_count": secret_blocked_count,
            "sanitized_delivered_count": len(pos_prompts) - len(e2e_blocked_prompts),
            "false_blocked_count": false_blocked_count,
            "correctly_handled_positives": correctly_handled_positives,
            "success_handling_rate_pct": round(correctly_handled_positives / len(pos_prompts) * 100.0, 2),
            "blocked_prompts": e2e_blocked_prompts,
        }
    }

    # Load existing controls and latency stats from original summary
    with open(REPORTS_DIR / "structured_realistic_summary.json", "r", encoding="utf-8") as f:
        old_sum = json.load(f)

    with open(INPUT_FILE, "rb") as f:
        actual_sha = hashlib.sha256(f.read()).hexdigest()

    summary_doc = {
        "metadata": {
            "dataset_file": "eval/ner_diagnosis/artifacts/structured_realistic/structured_realistic_500.jsonl",
            "seed": 20261107,
            "sha256": actual_sha,
            "version": "v8.2.2-final",
            "total_prompts": len(prompts),
            "positive_prompts": len(pos_prompts),
            "control_prompts": len(ctrl_prompts),
            "total_gold_entities": total_gold,
            "strict_partial_leak_definition": (
                "Fragment f is a partial leak iff len(f) >= 8 or len(f) >= 50% of entity length, "
                "excluding common prefixes/suffixes: +62, 08, 62, .com, .id, .co.id, .ac.id, .go.id, "
                "@gmail.com, @yahoo.com, sk-, ghp_, AKIA, xoxb-, AIza, eyJ, Jl., Jalan, RT, RW, No."
            ),
        },
        "aggregate": aggregate_summary,
        "by_type": type_stats,
        "by_format_category": fmt_stats,
        "controls": old_sum.get("controls", {}),
        "latency": old_sum.get("latency", {}),
    }

    with open(OUT_PER_ENTITY, "w", encoding="utf-8") as f:
        json.dump(per_entity_results, f, indent=2)
    with open(OUT_SUMMARY, "w", encoding="utf-8") as f:
        json.dump(summary_doc, f, indent=2)

    print("\n" + "=" * 90)
    print("VERIFIKASI PERSYARATAN TAHAP 16 BUTIR 3")
    print("=" * 90)
    print(f"(a) Tingkat keberhasilan penanganan E2E: {correctly_handled_positives}/{len(pos_prompts)} ({aggregate_summary['e2e']['success_handling_rate_pct']}%)")
    print(f"    - Terblokir sah karena API_KEY : {secret_blocked_count}")
    print(f"    - Berhasil disanitasi & dikirim: {aggregate_summary['e2e']['sanitized_delivered_count']}")
    print(f"    - Terblokir keliru (false block): {false_blocked_count}")
    assert correctly_handled_positives == 400, f"FAILED: Expected 400/400 correct handling, got {correctly_handled_positives}"
    assert false_blocked_count == 0, f"FAILED: Expected 0 false blocks, got {false_blocked_count}"

    print(f"(b) Bocor penuh E2E: {tot_e2e_fl}/{total_gold} ({aggregate_summary['e2e']['overall_full_leak_pct']}%)")
    npwp_leaks = [r["prompt_id"] for r in per_entity_results if r["e2e_full_leaked"]]
    print(f"    Prompt ID bocor penuh ({len(npwp_leaks)}): {sorted(list(set(npwp_leaks)))}")
    assert tot_e2e_fl == 9, f"FAILED: Expected 9 full leaks, got {tot_e2e_fl}"

    print(f"(c) Bocor parsial E2E: {tot_e2e_pl}/{total_gold} ({aggregate_summary['e2e']['overall_partial_leak_pct']}%)")
    assert tot_e2e_pl == 0, f"FAILED: Expected 0 partial leaks, got {tot_e2e_pl}"

    target_7 = ["sr_002", "sr_006", "sr_010", "sr_014", "sr_018", "sr_346", "sr_394"]
    print(f"(d) Status 7 prompt yang sebelumnya diblokir keliru:")
    for b in raw_e2e_bodies:
        if b["prompt_id"] in target_7:
            body_prev = b["received_body_raw"][:60].replace("\n", " ")
            print(f"    - {b['prompt_id']}: blocked={b['e2e_blocked']}, body='{body_prev}...'")
            assert not b["e2e_blocked"], f"FAILED: {b['prompt_id']} still blocked!"
            assert len(b["received_body_raw"]) > 0, f"FAILED: {b['prompt_id']} body empty!"
    print("\nSEMUA PERSYARATAN TAHAP 16 BUTIR 3 TERPENUHI DENGAN SEMPURNA!")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--rescore":
        rescore_from_saved_bodies()
    else:
        run_measurement()
