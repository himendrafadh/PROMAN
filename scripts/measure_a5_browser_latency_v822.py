#!/usr/bin/env python3
"""A5: End-to-End Browser Latency Measurement Script (AI Privacy Shield MV3 Extension) - v8.2.2-final
Protocol:
- Targets: Chromium with unpacked test extension against Mock AI Chat Page (8080) and Mock AI Server (8001).
- Mode A (aips_enabled=false) vs Mode B (aips_enabled=true, aips_restore=true).
- Interleaved execution: A, B, A, B...
- Warm-up: 10 pairs
- Measurements: 100 pairs per length (100, 500, 1000 characters)
- Engine: indobert, threads=6
- Output: reports/a5_browser_latency_indobert_v822.json
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import socket
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.request
import numpy as np
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT)]

import scripts.build_test_manifest as builder


def check_port_free(port: int) -> bool:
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


def build_prompt_of_length(target_chars: int) -> str:
    base_sentences = [
        "Halo, nama saya Budi Santoso dan saya bertugas di Jakarta. ",
        "Dokumen verifikasi anggaran telah ditinjau oleh Siti Rahmawati kemarin. ",
        "Kami merencanakan koordinasi sistem privasi bersama Hendra Gunawan minggu ini. ",
        "Informasi kependudukan memerlukan validasi ulang oleh Ahmad Fauzi segera. ",
        "Setiap anggota tim dipimpin oleh Rina Anggraini untuk menyelesaikan laporan. ",
    ]
    cur = ""
    idx = 0
    while len(cur) < target_chars:
        cur += base_sentences[idx % len(base_sentences)]
        idx += 1
    return cur[:target_chars]


class ServerManager:
    def __init__(self, ner_engine: str = "indobert", threads: int = 6):
        self.ner_engine = ner_engine
        self.threads = threads
        self.procs = []

    def start(self):
        assert check_port_free(8000), "Port 8000 occupied"
        assert check_port_free(8001), "Port 8001 occupied"
        assert check_port_free(8080), "Port 8080 occupied"

        env = os.environ.copy()
        env["NER_ENGINE"] = self.ner_engine
        env["INFERENCE_BACKEND"] = "onnx"
        env["ONNX_INTRA_OP_THREADS"] = str(self.threads)
        env["HF_HUB_OFFLINE"] = "1"
        env["TRANSFORMERS_OFFLINE"] = "1"

        p_be = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", "8000"],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            cwd=str(ROOT),
        )
        self.procs.append(p_be)

        p_ai = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "tests.mock_servers:ai_app", "--host", "127.0.0.1", "--port", "8001"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            cwd=str(ROOT),
        )
        self.procs.append(p_ai)

        p_chat = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "tests.mock_servers:chat_app", "--host", "127.0.0.1", "--port", "8080"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            cwd=str(ROOT),
        )
        self.procs.append(p_chat)

        assert wait_for_port("http://127.0.0.1:8000/docs", 30.0), "Backend not ready"
        assert wait_for_port("http://127.0.0.1:8001/api/health", 15.0), "Mock AI not ready"
        assert wait_for_port("http://127.0.0.1:8080/", 15.0), "Mock Chat not ready"

        try:
            req = urllib.request.Request(
                "http://127.0.0.1:8000/sanitize",
                data=b'{"text": "Halo warm-up"}',
                headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=10.0) as resp:
                resp.read()
        except Exception:
            pass

    def stop(self):
        for p in self.procs:
            try:
                p.terminate()
                p.wait(timeout=3)
            except Exception:
                p.kill()
        self.procs = []
        time.sleep(1.0)
        assert check_port_free(8000), "Port 8000 not clean after shutdown"
        assert check_port_free(8001), "Port 8001 not clean after shutdown"
        assert check_port_free(8080), "Port 8080 not clean after shutdown"


def run_a5_for_engine(engine: str = "indobert", threads: int = 6, warmup: int = 10, n: int = 100) -> dict:
    bundle_path = builder.build_test_manifest()
    mgr = ServerManager(ner_engine=engine, threads=threads)
    mgr.start()

    user_data_dir = tempfile.mkdtemp(prefix="aips_a5_v822_")
    results = {
        "status": "pengukuran resmi pada v8.2.2-final",
        "engine": engine,
        "threads": threads,
        "warmup": warmup,
        "n": n,
        "lengths": {},
    }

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

            lengths = [100, 500, 1000]

            def execute_single_fetch(prompt_text: str, mode: str) -> float:
                page.goto("http://127.0.0.1:8080/")
                page.wait_for_selector("#prompt-input", timeout=5000)

                enabled_val = "true" if mode == "B" else "false"
                restore_val = "true" if mode == "B" else "false"
                page.evaluate(
                    f"() => {{ "
                    f"  window.__AIPS_ENABLED__ = {enabled_val}; "
                    f"  window.__AIPS_RESTORE__ = {restore_val}; "
                    f"  window.postMessage({{ source: 'AIPS_ISOLATED', type: 'SET_ENABLED_MODE', enabled: {enabled_val} }}, '*'); "
                    f"  window.postMessage({{ source: 'AIPS_ISOLATED', type: 'SET_RESTORE_MODE', restore: {restore_val} }}, '*'); "
                    f"}}"
                )
                page.wait_for_timeout(50)

                editor = page.locator("#prompt-input")
                editor.fill(prompt_text)

                t0 = time.perf_counter()
                page.locator("#send-btn").click()

                page.wait_for_selector("#status-indicator:has-text('Selesai')", timeout=15000)
                elapsed_ms = (time.perf_counter() - t0) * 1000.0

                resp_text = page.locator("#response-area").inner_text()
                assert len(resp_text) > 0, "Empty response received!"
                return elapsed_ms

            for length in lengths:
                prompt_sample = build_prompt_of_length(length)
                print(f"\n--- Mengukur panjang {length} karakter ({engine}, threads={threads}) ---")

                print(f"  Warm-up {warmup} pasang...")
                for w in range(warmup):
                    execute_single_fetch(prompt_sample, "A")
                    time.sleep(0.05)
                    execute_single_fetch(prompt_sample, "B")
                    time.sleep(0.05)

                mode_a_latencies = []
                mode_b_latencies = []

                print(f"  Mengukur {n} pasang interleave (A/B)...")
                for i in range(1, n + 1):
                    t_a = execute_single_fetch(prompt_sample, "A")
                    mode_a_latencies.append(t_a)
                    time.sleep(0.05)

                    t_b = execute_single_fetch(prompt_sample, "B")
                    mode_b_latencies.append(t_b)
                    time.sleep(0.05)

                    if i % 25 == 0:
                        med_a = statistics.median(mode_a_latencies)
                        med_b = statistics.median(mode_b_latencies)
                        print(f"    [{i}/{n}] Median A: {med_a:.2f} ms | Median B: {med_b:.2f} ms | Delta: {med_b - med_a:.2f} ms")

                med_a = statistics.median(mode_a_latencies)
                p95_a = float(np.percentile(mode_a_latencies, 95))
                mean_a = statistics.mean(mode_a_latencies)

                med_b = statistics.median(mode_b_latencies)
                p95_b = float(np.percentile(mode_b_latencies, 95))
                mean_b = statistics.mean(mode_b_latencies)

                delta_med = med_b - med_a
                p95_b_minus_med_a = p95_b - med_a

                cell_res = {
                    "length": length,
                    "n_measured": n,
                    "mode_a": {
                        "median_ms": round(med_a, 2),
                        "p95_ms": round(p95_a, 2),
                        "mean_ms": round(mean_a, 2),
                        "min_ms": round(min(mode_a_latencies), 2),
                        "max_ms": round(max(mode_a_latencies), 2),
                    },
                    "mode_b": {
                        "median_ms": round(med_b, 2),
                        "p95_ms": round(p95_b, 2),
                        "mean_ms": round(mean_b, 2),
                        "min_ms": round(min(mode_b_latencies), 2),
                        "max_ms": round(max(mode_b_latencies), 2),
                    },
                    "delta_median_b_minus_a_ms": round(delta_med, 2),
                    "p95_b_minus_median_a_ms": round(p95_b_minus_med_a, 2),
                }

                results["lengths"][str(length)] = cell_res
                print(f"Hasil {length} karakter:")
                print(f"  Mode A (Passthrough): Median={cell_res['mode_a']['median_ms']} ms, p95={cell_res['mode_a']['p95_ms']} ms")
                print(f"  Mode B (Sanitized)  : Median={cell_res['mode_b']['median_ms']} ms, p95={cell_res['mode_b']['p95_ms']} ms")
                print(f"  Selisih Median (B-A): {cell_res['delta_median_b_minus_a_ms']} ms")
                print(f"  p95(B) - Median(A)  : {cell_res['p95_b_minus_median_a_ms']} ms")

            ctx.close()
    finally:
        shutil.rmtree(user_data_dir, ignore_errors=True)
        mgr.stop()

    return results


def main():
    out_file = ROOT / "reports" / "a5_browser_latency_indobert_v822.json"
    print("=================================================================")
    print("MEMULAI PENGUKURAN A5 BROWSER END-TO-END (INDOBERT, 6 THREADS) - v8.2.2-final")
    print("=================================================================")
    res = run_a5_for_engine("indobert", threads=6, warmup=10, n=100)
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(res, f, indent=2)
    print(f"\nHasil A5 disimpan di: {out_file}")


if __name__ == "__main__":
    main()
