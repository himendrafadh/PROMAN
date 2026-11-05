"""S5 Single Run Privacy Test:
Sends a prompt with unique synthetic markers through the browser extension (Mode B)
against Mock Chat (8080) and Mock AI Server (8001) while Backend (8000) is running.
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

import scripts.build_test_manifest as builder


def check_port_free(port: int) -> bool:
    import socket
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.3)
            return s.connect_ex(("127.0.0.1", port)) != 0
    except Exception:
        return True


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

    assert wait_for_port("http://127.0.0.1:8000/docs", 40.0)
    assert wait_for_port("http://127.0.0.1:8001/api/health", 15.0)
    assert wait_for_port("http://127.0.0.1:8080/", 15.0)

    # Warmup
    try:
        req = urllib.request.Request("http://127.0.0.1:8000/sanitize", data=b'{"text": "warmup"}', headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req)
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
            page.goto("http://127.0.0.1:8080/")

            # Set Mode B
            page.evaluate("() => { window.__AIPS_ENABLED__ = true; window.__AIPS_RESTORE__ = true; window.postMessage({ source: 'AIPS_ISOLATED', type: 'SET_ENABLED_MODE', enabled: true }, '*'); window.postMessage({ source: 'AIPS_ISOLATED', type: 'SET_RESTORE_MODE', restore: true }, '*'); }")
            page.wait_for_timeout(150)

            # Prompt with unique markers
            prompt_text = "Verifikasi data SYN_Budi_Santoso dengan nomor NIK 3171012345678901 dan email SYN_budi@contoh.id di Jakarta."
            print(f"Mengirim prompt uji S5: {prompt_text}")

            editor = page.locator("#prompt-input")
            editor.fill(prompt_text)
            page.locator("#send-btn").click()

            page.wait_for_selector("#status-indicator:has-text('Selesai')", timeout=10000)
            restored = page.locator("#response-area").inner_text()
            print(f"Respons berhasil diterima dan dipulihkan: {restored}")

            ctx.close()
    finally:
        shutil.rmtree(user_data_dir, ignore_errors=True)
        for proc in (backend, ai, chat):
            proc.terminate()
            proc.wait(2)
        print("Semua server dimatikan.")


if __name__ == "__main__":
    main()
