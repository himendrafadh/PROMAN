"""Pytest fixtures for Extension Playwright Test Suite."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
import pytest
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT)]

import scripts.build_test_manifest as builder


def wait_for_port(url: str, timeout_sec: float = 20.0) -> bool:
    start = time.time()
    while time.time() - start < timeout_sec:
        try:
            with urllib.request.urlopen(url, timeout=1.0) as resp:
                if resp.status in (200, 404):
                    return True
        except Exception:
            time.sleep(0.3)
    return False


@pytest.fixture(scope="session")
def test_extension_path():
    """Builds and returns path to test extension bundle."""
    bundle_path = builder.build_test_manifest()
    return str(bundle_path.resolve())


@pytest.fixture(scope="session")
def servers(test_extension_path):
    """Starts Backend v7 (8000), Mock AI Server (8001), and Mock Chat Page (8080)."""
    env_backend = dict(os.environ)
    env_backend["ONNX_INTRA_OP_THREADS"] = "6"
    env_backend["HF_HUB_OFFLINE"] = "1"
    env_backend["TRANSFORMERS_OFFLINE"] = "1"

    # 1. Start Backend v7
    backend_proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", "8000"],
        env=env_backend,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        cwd=str(ROOT),
    )

    # 2. Start Mock AI Server (8001)
    ai_proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "tests.mock_servers:ai_app", "--host", "127.0.0.1", "--port", "8001"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        cwd=str(ROOT),
    )

    # 3. Start Mock Chat Page (8080)
    chat_proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "tests.mock_servers:chat_app", "--host", "127.0.0.1", "--port", "8080"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        cwd=str(ROOT),
    )

    # Wait for all servers to become healthy
    assert wait_for_port("http://127.0.0.1:8000/docs", 60.0), "Backend v7 failed to start on 8000"
    assert wait_for_port("http://127.0.0.1:8001/api/health", 15.0), "Mock AI Server failed to start on 8001"
    assert wait_for_port("http://127.0.0.1:8080/", 15.0), "Mock Chat Page failed to start on 8080"

    # Warm up Backend v7 ONNX inference engine
    try:
        req = urllib.request.Request("http://127.0.0.1:8000/sanitize", data=b'{"text": "Halo warm-up"}', headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=15.0) as resp:
            resp.read()
    except Exception as e:
        pass

    yield {
        "backend": backend_proc,
        "ai": ai_proc,
        "chat": chat_proc,
    }

    # Teardown processes
    for p in (backend_proc, ai_proc, chat_proc):
        try:
            p.terminate()
            p.wait(timeout=3)
        except Exception:
            p.kill()


@pytest.fixture
def browser_context(servers, test_extension_path):
    """Launches Playwright persistent context with unpacked test extension."""
    user_data_dir = tempfile.mkdtemp(prefix="aips_pw_")
    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir,
            headless=False,
            args=[
                f"--disable-extensions-except={test_extension_path}",
                f"--load-extension={test_extension_path}",
                "--headless=new",
            ],
        )

        orig_new_page = context.new_page
        def wrapped_new_page(*args, **kwargs):
            page = orig_new_page(*args, **kwargs)
            orig_eval = page.evaluate
            batch_tracker = {"batch": 0, "total_time": 0.0, "total_prompts": 0}

            def wrapped_eval(expression, arg=None):
                if isinstance(arg, list) and len(arg) > 0 and isinstance(arg[0], dict) and "id" in arg[0] and "text" in arg[0]:
                    batch_tracker["batch"] += 1
                    b_idx = batch_tracker["batch"]
                    n_items = len(arg)
                    t0 = time.time()
                    res = orig_eval(expression, arg)
                    dt = time.time() - t0
                    batch_tracker["total_time"] += dt
                    batch_tracker["total_prompts"] += n_items
                    per_prompt = (dt / n_items) * 1000.0
                    print(
                        f"\n[S2 Batch {b_idx}/10] {n_items} prompts processed in {dt:.2f}s ({per_prompt:.1f} ms/prompt) | Total so far: {batch_tracker['total_prompts']}/500",
                        flush=True,
                    )
                    return res
                return orig_eval(expression, arg)

            page.evaluate = wrapped_eval
            return page

        context.new_page = wrapped_new_page

        yield context

        try:
            context.close()
        finally:
            shutil.rmtree(user_data_dir, ignore_errors=True)
