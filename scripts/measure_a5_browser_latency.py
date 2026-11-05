"""A5: End-to-End Browser Latency Measurement Script (AI Privacy Shield MV3 Extension)
Protocol:
- Targets: Chromium with unpacked test extension against Mock AI Chat Page (8080) and Mock AI Server (8001).
- Mode A (aips_enabled=false) vs Mode B (aips_enabled=true, aips_restore=true).
- Interleaved execution: A, B, A, B...
- Warm-up: 10 pairs
- Measurements: 100 pairs per length (100, 500, 1000 characters)
- Engines: indobert, spacy
- Metrics: Median A, p95 A, Median B, p95 B, Delta Median (B-A), p95(B) - Median(A).
- Marked as "percobaan pada v8.1-final" (official measurement at v8.2-final).
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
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


def build_prompt_of_length(target_chars: int) -> str:
    base_sentences = [
        "Halo, nama saya Budi Santoso dan saya bertugas di Jakarta. ",
        "Dokumen verifikasi anggaran telah ditinjau oleh Siti Rahmawati kemarin. ",
        "Kami merencanakan koordinasi sistem privasi bersama Hendra Gunawan minggu ini. ",
        "Seluruh proses audit harus mematuhi kepatuhan standar operasional prosedur. ",
        "Pertemuan teknis dengan Joko Widodo dijadwalkan pada hari Jumat mendatang. ",
        "Laporan akhir akan diserahkan kepada Megawati Soekarnoputri untuk persetujuan. ",
    ]
    text = ""
    idx = 0
    while len(text) < target_chars:
        text += base_sentences[idx % len(base_sentences)]
        idx += 1
    trimmed = text[:target_chars]
    if len(trimmed) > 0 and trimmed[-1] != ".":
        trimmed = trimmed[:-1] + "."
    assert len(trimmed) == target_chars, f"Expected {target_chars}, got {len(trimmed)}"
    return trimmed


class ServerManager:
    def __init__(self, ner_engine: str = "indobert", threads: int = 6):
        self.ner_engine = ner_engine
        self.threads = threads
        self.procs = []

    def start(self):
        assert check_port_free(8000), "Port 8000 busy before start"
        assert check_port_free(8001), "Port 8001 busy before start"
        assert check_port_free(8080), "Port 8080 busy before start"

        env = os.environ.copy()
        env["ONNX_INTRA_OP_THREADS"] = str(self.threads)
        env["HF_HUB_OFFLINE"] = "1"
        env["TRANSFORMERS_OFFLINE"] = "1"
        env["NER_ENGINE"] = self.ner_engine
        env["INFERENCE_BACKEND"] = "onnx"

        b_proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", "8000"],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            cwd=str(ROOT),
        )
        ai_proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "tests.mock_servers:ai_app", "--host", "127.0.0.1", "--port", "8001"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            cwd=str(ROOT),
        )
        chat_proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "tests.mock_servers:chat_app", "--host", "127.0.0.1", "--port", "8080"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            cwd=str(ROOT),
        )

        self.procs = [b_proc, ai_proc, chat_proc]

        assert wait_for_port("http://127.0.0.1:8000/docs", 40.0), "Backend failed to start"
        assert wait_for_port("http://127.0.0.1:8001/api/health", 15.0), "Mock AI Server failed to start"
        assert wait_for_port("http://127.0.0.1:8080/", 15.0), "Mock Chat Page failed to start"

        # Warm up backend once directly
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


def run_a5_for_engine(engine: str, threads: int = 6, warmup: int = 10, n: int = 100) -> dict:
    bundle_path = builder.build_test_manifest()
    mgr = ServerManager(ner_engine=engine, threads=threads)
    mgr.start()

    user_data_dir = tempfile.mkdtemp(prefix="aips_a5_")
    results = {
        "status": "percobaan pada v8.1-final",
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
            page.goto("http://127.0.0.1:8080/")

            arrival_box = [None]

            def on_req(req):
                if "8001/api/chat" in req.url:
                    arrival_box[0] = time.perf_counter()

            page.on("request", on_req)

            editor = page.locator("#prompt-input")
            send_btn = page.locator("#send-btn")

            for length in [100, 500, 1000]:
                print(f"\n=======================================================")
                print(f"[{engine.upper()}] Menguji Panjang Teks: {length} Karakter")
                print(f"=======================================================")
                prompt_text = build_prompt_of_length(length)

                # Warm-up phase (interleaved)
                print(f"Melakukan warm-up ({warmup} pasang A/B)...")
                warmup_ok = True
                for _ in range(warmup):
                    # Warm-up Mode A
                    page.evaluate("() => { window.__AIPS_ENABLED__ = false; window.postMessage({ source: 'AIPS_ISOLATED', type: 'SET_ENABLED_MODE', enabled: false }, '*'); }")
                    page.wait_for_timeout(30)
                    editor.fill(prompt_text)
                    send_btn.click()
                    page.wait_for_selector("#status-indicator:has-text('Selesai')", timeout=5000)

                    # Warm-up Mode B
                    page.evaluate("() => { window.__AIPS_ENABLED__ = true; window.__AIPS_RESTORE__ = true; window.postMessage({ source: 'AIPS_ISOLATED', type: 'SET_ENABLED_MODE', enabled: true }, '*'); window.postMessage({ source: 'AIPS_ISOLATED', type: 'SET_RESTORE_MODE', restore: true }, '*'); }")
                    page.wait_for_timeout(30)
                    editor.fill(prompt_text)
                    try:
                        send_btn.click()
                        page.wait_for_selector("#status-indicator:has-text('Selesai')", timeout=5000)
                    except Exception as e:
                        print(f"Mode B warm-up failed for length {length}: {e}")
                        warmup_ok = False
                        break

                if not warmup_ok:
                    print(f"Skipping measurement for {length} chars due to Mode B failure on engine {engine}.")
                    results["lengths"][str(length)] = {
                        "length": length,
                        "error": f"Mode B failed (expected on spaCy length >= 500/1000 due to backend segmentation assumption)",
                        "status": "FAILED",
                    }
                    continue

                # Measurement phase (interleaved)
                print(f"Mengukur latensi submit-to-arrival ({n} pasang A/B berselang-seling)...")
                latencies_a = []
                latencies_b = []

                for i in range(n):
                    # 1. Mode A
                    page.evaluate("() => { window.__AIPS_ENABLED__ = false; window.postMessage({ source: 'AIPS_ISOLATED', type: 'SET_ENABLED_MODE', enabled: false }, '*'); }")
                    page.wait_for_timeout(20)
                    editor.fill(prompt_text)
                    arrival_box[0] = None
                    t0 = time.perf_counter()
                    send_btn.click()
                    page.wait_for_selector("#status-indicator:has-text('Selesai')", timeout=5000)
                    if arrival_box[0]:
                        latencies_a.append((arrival_box[0] - t0) * 1000.0)

                    # 2. Mode B
                    page.evaluate("() => { window.__AIPS_ENABLED__ = true; window.__AIPS_RESTORE__ = true; window.postMessage({ source: 'AIPS_ISOLATED', type: 'SET_ENABLED_MODE', enabled: true }, '*'); window.postMessage({ source: 'AIPS_ISOLATED', type: 'SET_RESTORE_MODE', restore: true }, '*'); }")
                    page.wait_for_timeout(20)
                    editor.fill(prompt_text)
                    arrival_box[0] = None
                    t0 = time.perf_counter()
                    send_btn.click()
                    page.wait_for_selector("#status-indicator:has-text('Selesai')", timeout=5000)
                    if arrival_box[0]:
                        latencies_b.append((arrival_box[0] - t0) * 1000.0)

                    if (i + 1) % 25 == 0:
                        print(f"  Progress: {i + 1}/{n} iterasi selesai.")

                med_a = statistics.median(latencies_a)
                p95_a = float(np.percentile(latencies_a, 95))
                med_b = statistics.median(latencies_b)
                p95_b = float(np.percentile(latencies_b, 95))

                delta_med = med_b - med_a
                p95_b_minus_med_a = p95_b - med_a

                cell_res = {
                    "length": length,
                    "n_measured": len(latencies_a),
                    "mode_a": {
                        "median_ms": round(med_a, 2),
                        "p95_ms": round(p95_a, 2),
                        "mean_ms": round(statistics.mean(latencies_a), 2),
                        "min_ms": round(min(latencies_a), 2),
                        "max_ms": round(max(latencies_a), 2),
                    },
                    "mode_b": {
                        "median_ms": round(med_b, 2),
                        "p95_ms": round(p95_b, 2),
                        "mean_ms": round(statistics.mean(latencies_b), 2),
                        "min_ms": round(min(latencies_b), 2),
                        "max_ms": round(max(latencies_b), 2),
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
    parser = argparse.ArgumentParser(description="A5 End-to-End Browser Latency Measurement")
    parser.add_argument("--engine", choices=["indobert", "spacy", "all"], default="all")
    parser.add_argument("--threads", type=int, default=6)
    parser.add_argument("--warmup", type=int, default=10)
    parser.add_argument("--n", type=int, default=100)
    args = parser.parse_args()

    engines = ["indobert", "spacy"] if args.engine == "all" else [args.engine]

    for eng in engines:
        out_file = ROOT / "reports" / f"a5_browser_latency_{eng}.json"
        print(f"\n=================================================================")
        print(f"MEMULAI PENGUKURAN A5 BROWSER END-TO-END: {eng.upper()}")
        print(f"Status: PERCOBAAN PADA v8.1-final (Pengukuran resmi diulang pada v8.2-final)")
        print(f"=================================================================")
        res = run_a5_for_engine(eng, threads=args.threads, warmup=args.warmup, n=args.n)
        with open(out_file, "w", encoding="utf-8") as f:
            json.dump(res, f, indent=2)
        print(f"Hasil disimpan di: {out_file}")


if __name__ == "__main__":
    main()
