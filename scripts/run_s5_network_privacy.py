"""S5 Multi-Entity Network Privacy Test:
Sends >=10 synthetic prompts covering PERSON, NIK, PHONE, EMAIL, NPWP, ADDRESS,
CREDIT_CARD, and API_KEY through the browser extension (Mode B) against Mock Chat (8080)
and Mock AI Server (8001) while Backend (8000) is running.
"""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT)]

import json
import scripts.build_test_manifest as builder

EXPANDED_JSON = ROOT / "scripts/s5_expanded_cases.json"
if EXPANDED_JSON.exists():
    with open(EXPANDED_JSON, "r", encoding="utf-8") as f:
        TEST_PROMPTS = json.load(f)
        for c in TEST_PROMPTS:
            if "type" not in c:
                types = [e["type"] for e in c.get("entities", [])]
                c["type"] = "+".join(types) if types else "EXPANDED"
else:
    # Fallback to 11 synthetic test cases covering all required entity types
    TEST_PROMPTS = [
    {
        "type": "PERSON",
        "value": "Bambang Widyanto",
        "prompt": "Silakan proses pendaftaran atas nama Bambang Widyanto sekarang.",
        "expect_blocked": False,
    },
    {
        "type": "NIK_PLAIN",
        "value": "3171012804850001",
        "prompt": "Nomor KTP pemohon adalah 3171012804850001 untuk verifikasi.",
        "expect_blocked": False,
    },
    {
        "type": "NIK_SEP",
        "value": "3171-0128-0485-0002",
        "prompt": "Catatan identitas kependudukan NIK 3171-0128-0485-0002 terlampir.",
        "expect_blocked": False,
    },
    {
        "type": "PHONE_62",
        "value": "+6281298765432",
        "prompt": "Kontak WhatsApp resmi perwakilan adalah +6281298765432 hari ini.",
        "expect_blocked": False,
    },
    {
        "type": "PHONE_08",
        "value": "085712345678",
        "prompt": "Nomor telepon seluler darurat kantor 085712345678 aktif.",
        "expect_blocked": False,
    },
    {
        "type": "EMAIL",
        "value": "widyanto.pratama@perusahaanindo.co.id",
        "prompt": "Surat elektronik konfirmasi dikirim ke widyanto.pratama@perusahaanindo.co.id segera.",
        "expect_blocked": False,
    },
    {
        "type": "NPWP_15",
        "value": "01.234.567.8-901.000",
        "prompt": "Faktur pajak perusahaan memakai NPWP 01.234.567.8-901.000 resmi.",
        "expect_blocked": False,
    },
    {
        "type": "NPWP_16",
        "value": "1234-5678-9012-3456",
        "prompt": "Validasi berkas perpajakan NPWP 1234-5678-9012-3456 tercatat.",
        "expect_blocked": False,
    },
    {
        "type": "ADDRESS",
        "value": "Jl. Merpati Putih No. 88",
        "prompt": "Lokasi pengiriman paket ditujukan ke Jl. Merpati Putih No. 88, mohon segera kirim.",
        "expect_blocked": False,
    },
    {
        "type": "CREDIT_CARD",
        "value": "5521 3456 7890 1230",
        "prompt": "Pembayaran tagihan kartu kredit 5521 3456 7890 1230 disetujui.",
        "expect_blocked": False,
    },
    {
        "type": "API_KEY",
        "value": "sk-proj-9876543210abcdefghijklmnopqrstuvwxyz",
        "prompt": "Rahasia credential token server: sk-proj-9876543210abcdefghijklmnopqrstuvwxyz.",
        "expect_blocked": True,
    },
]


def wait_for_port(url: str, timeout: float = 30.0) -> bool:
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with urllib.request.urlopen(url, timeout=1.0) as resp:
                if resp.status in (200, 404):
                    return True
        except Exception:
            time.sleep(0.3)
    return False


def main():
    bundle_path = builder.build_test_manifest()

    env = os.environ.copy()
    env["ONNX_INTRA_OP_THREADS"] = "6"
    env["HF_HUB_OFFLINE"] = "1"
    env["TRANSFORMERS_OFFLINE"] = "1"
    env["NER_ENGINE"] = "indobert"
    env["INFERENCE_BACKEND"] = "onnx"

    print("[S5] Memulai backend (8000), mock AI (8001), dan mock chat (8080)...")
    backend = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", "8000"],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        cwd=str(ROOT),
    )
    ai = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "tests.mock_servers:ai_app", "--host", "127.0.0.1", "--port", "8001"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        cwd=str(ROOT),
    )
    chat = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "tests.mock_servers:chat_app", "--host", "127.0.0.1", "--port", "8080"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        cwd=str(ROOT),
    )

    try:
        assert wait_for_port("http://127.0.0.1:8000/docs", 40.0), "Backend 8000 failed to start"
        assert wait_for_port("http://127.0.0.1:8001/api/health", 15.0), "Mock AI 8001 failed to start"
        assert wait_for_port("http://127.0.0.1:8080/", 15.0), "Mock Chat 8080 failed to start"

        # Warmup backend
        try:
            req = urllib.request.Request(
                "http://127.0.0.1:8000/sanitize",
                data=b'{"text": "warmup"}',
                headers={"Content-Type": "application/json"},
            )
            urllib.request.urlopen(req, timeout=10.0)
        except Exception:
            pass

        user_data_dir = tempfile.mkdtemp(prefix="aips_s5_")
        try:
            with sync_playwright() as p:
                ctx = p.chromium.launch_persistent_context(
                    user_data_dir,
                    headless=False,
                    args=[
                        f"--disable-extensions-except={bundle_path}",
                        f"--load-extension={bundle_path}",
                        "--headless=new",
                    ],
                )
                page = ctx.new_page()

                print(f"[S5] Menjalankan {len(TEST_PROMPTS)} prompt uji privasi jaringan...")
                for idx, case in enumerate(TEST_PROMPTS, 1):
                    page.goto("http://127.0.0.1:8080/")
                    page.wait_for_selector("#prompt-input", timeout=5000)

                    # Ensure Mode B is enabled
                    page.evaluate(
                        "() => { "
                        "  window.__AIPS_ENABLED__ = true; "
                        "  window.__AIPS_RESTORE__ = true; "
                        "  window.postMessage({ source: 'AIPS_ISOLATED', type: 'SET_ENABLED_MODE', enabled: true }, '*'); "
                        "  window.postMessage({ source: 'AIPS_ISOLATED', type: 'SET_RESTORE_MODE', restore: true }, '*'); "
                        "}"
                    )
                    page.wait_for_timeout(100)

                    editor = page.locator("#prompt-input")
                    editor.fill(case["prompt"])
                    page.locator("#send-btn").click()

                    if case["expect_blocked"]:
                        try:
                            page.wait_for_selector("#status-indicator:has-text('Terblokir')", timeout=5000)
                            print(f"  [{idx}/{len(TEST_PROMPTS)}] {case['type']}: Terblokir (SECRET_BLOCKED) -> OK")
                        except Exception:
                            print(f"  [{idx}/{len(TEST_PROMPTS)}] {case['type']}: GAGAL TERBLOKIR (Detection Failure)")
                    else:
                        try:
                            page.wait_for_selector("#status-indicator:has-text('Selesai')", timeout=10000)
                            restored = page.locator("#response-area").inner_text()
                            print(f"  [{idx}/{len(TEST_PROMPTS)}] {case['type']}: Selesai -> Restored ({len(restored)} chars)")
                        except Exception:
                            print(f"  [{idx}/{len(TEST_PROMPTS)}] {case['type']}: GAGAL SELESAI")

                    time.sleep(0.3)

                ctx.close()
        finally:
            shutil.rmtree(user_data_dir, ignore_errors=True)
    finally:
        for proc in (backend, ai, chat):
            proc.terminate()
            try:
                proc.wait(3)
            except Exception:
                proc.kill()
        print("[S5] Semua server pengujian dimatikan.")


if __name__ == "__main__":
    main()
