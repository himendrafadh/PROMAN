"""Test K6 Contention Hypothesis: Quiet vs Artificial CPU Load (2 workers).

Tests the hypothesis whether CPU contention explains the higher latency observed
in the historical outlier run (median 142.31 ms, p95 318.24 ms) compared to the
quiet runs (median ~106.96 ms, p95 ~174.49 ms).

Protocol:
- Engine: IndoBERT ONNX FP32
- Threads: ONNX_INTRA_OP_THREADS = 6
- Target Chars: 1000 characters
- Warm-up: 10 requests
- Measurement: 100 sequential requests per run
- Condition 1 (Quiet): 3 runs without background load
- Condition 2 (Contention): 3 runs with 2 Python busy-loop workers
- Outlier comparison: Historical single run from reports/k6_indobert_threads6.json
"""
from __future__ import annotations

import json
import multiprocessing as mp
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def get_telemetry() -> dict:
    gov = "unknown"
    gov_path = Path("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor")
    if gov_path.exists():
        gov = gov_path.read_text().strip()

    load = list(os.getloadavg())
    temp = "unknown"
    try:
        res = subprocess.run(["sensors"], capture_output=True, text=True, timeout=2)
        for line in res.stdout.splitlines():
            if "Tctl:" in line or "CPUTIN:" in line:
                temp = line.strip()
                break
    except Exception:
        pass

    return {
        "cpu_governor": gov,
        "load_avg": load,
        "temperature": temp,
        "timestamp": time.time(),
    }


def cpu_busy_worker(stop_event: mp.Event):
    """Busy-loop worker to peg 1 CPU core."""
    x = 0
    while not stop_event.is_set():
        for i in range(50000):
            x += (i ^ 3) & 0xFFF
    _ = x


def run_single_k6_run(target_chars: int = 1000, threads: int = 6) -> dict:
    """Run a single K6 benchmark in an isolated subprocess."""
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as tmp:
        tmp_path = tmp.name

    code = f"""
import json, os, sys
from pathlib import Path
ROOT = Path('{ROOT}')
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'eval/ner_diagnosis'))

os.environ['HF_HUB_OFFLINE'] = '1'
os.environ['TRANSFORMERS_OFFLINE'] = '1'
os.environ['INFERENCE_BACKEND'] = 'onnx'
os.environ['NER_ENGINE'] = 'indobert'
os.environ['ONNX_INTRA_OP_THREADS'] = '{threads}'

from scripts.measure_k6_backend import run_benchmark
res = run_benchmark('indobert', {threads}, {target_chars}, warmup=10, n=100)
with open('{tmp_path}', 'w') as f:
    json.dump(res, f)
"""
    try:
        env = os.environ.copy()
        env["ONNX_INTRA_OP_THREADS"] = str(threads)
        env["NER_ENGINE"] = "indobert"
        env["HF_HUB_OFFLINE"] = "1"
        env["TRANSFORMERS_OFFLINE"] = "1"
        env["INFERENCE_BACKEND"] = "onnx"

        res = subprocess.run(
            [sys.executable, "-c", code],
            env=env,
            capture_output=True,
            text=True,
            cwd=str(ROOT),
            timeout=180,
        )
        if res.returncode != 0:
            raise RuntimeError(f"K6 run failed: {res.stderr}\n{res.stdout}")

        with open(tmp_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)


def main():
    print("=" * 80)
    print("EKSPERIMEN UJI HIPOTESIS VARIASI LATENSI K6: KONDISI TENANG VS BEBAN CPU")
    print("=" * 80)

    start_telemetry = get_telemetry()
    print(f"Governor CPU : {start_telemetry['cpu_governor']}")
    print(f"Load Average : {start_telemetry['load_avg']}")
    print(f"Suhu CPU     : {start_telemetry['temperature']}")
    print("-" * 80)

    # 1. KONDISI TENANG (QUIET) - 3 RUNS
    print("\n[1/2] Menjalankan 3 Run pada KONDISI TENANG (Quiet - tanpa beban CPU luar)...")
    quiet_runs = []
    for r in range(1, 4):
        load_before = list(os.getloadavg())
        t0 = time.time()
        print(f"  Run {r}/3 (Tenang)... ", end="", flush=True)
        res = run_single_k6_run(target_chars=1000, threads=6)
        elapsed = time.time() - t0
        load_after = list(os.getloadavg())
        res["run_index"] = r
        res["load_avg_before"] = load_before
        res["load_avg_after"] = load_after
        res["wall_clock_seconds"] = round(elapsed, 2)
        quiet_runs.append(res)
        print(f"Selesai dalam {elapsed:.2f}s | Median={res['median_ms']} ms, p95={res['p95_ms']} ms | Load={load_after}")

    # 2. KONDISI BEBAN CPU TAMBAHAN (CONTENTION) - 3 RUNS
    print("\n[2/2] Menyiapkan 2 proses Python busy-loop worker untuk beban CPU tambahan...")
    stop_event = mp.Event()
    worker1 = mp.Process(target=cpu_busy_worker, args=(stop_event,), daemon=True)
    worker2 = mp.Process(target=cpu_busy_worker, args=(stop_event,), daemon=True)
    worker1.start()
    worker2.start()

    # Tunggu sebentar agar load CPU teregister
    print("  Menunggu 3 detik agar beban CPU aktif pada core...")
    time.sleep(3.0)
    load_with_workers = list(os.getloadavg())
    print(f"  Beban aktif (PID: {worker1.pid}, {worker2.pid}), Load Average saat ini: {load_with_workers}")

    contention_runs = []
    try:
        for r in range(1, 4):
            load_before = list(os.getloadavg())
            t0 = time.time()
            print(f"  Run {r}/3 (Dengan Beban 2 CPU Worker)... ", end="", flush=True)
            res = run_single_k6_run(target_chars=1000, threads=6)
            elapsed = time.time() - t0
            load_after = list(os.getloadavg())
            res["run_index"] = r
            res["load_avg_before"] = load_before
            res["load_avg_after"] = load_after
            res["wall_clock_seconds"] = round(elapsed, 2)
            contention_runs.append(res)
            print(f"Selesai dalam {elapsed:.2f}s | Median={res['median_ms']} ms, p95={res['p95_ms']} ms | Load={load_after}")
    finally:
        print("  Menghentikan kedua worker CPU...")
        stop_event.set()
        worker1.join(timeout=3)
        worker2.join(timeout=3)
        if worker1.is_alive():
            worker1.terminate()
        if worker2.is_alive():
            worker2.terminate()
        print("  Kedua worker CPU berhasil dimatikan.")

    # 3. LOAD OLD OFFICIAL OUTLIER
    old_run = {
        "source": "reports/k6_indobert_threads6.json (chars_1000)",
        "median_ms": 142.31,
        "p95_ms": 318.24,
        "p99_ms": 359.18,
        "mean_ms": 174.17,
        "min_ms": 100.96,
        "max_ms": 360.57,
        "note": "Historical single-run measurement with high tail latency (outlier maintained)",
    }

    # Hitung ringkasan statistik per kondisi
    quiet_medians = [r["median_ms"] for r in quiet_runs]
    quiet_p95s = [r["p95_ms"] for r in quiet_runs]
    contention_medians = [r["median_ms"] for r in contention_runs]
    contention_p95s = [r["p95_ms"] for r in contention_runs]

    summary = {
        "experiment_title": "Uji Hipotesis Variasi Latensi K6 (Beban CPU)",
        "machine": "AMD Ryzen 5 3500 (6 Core, 6 Thread)",
        "engine": "indobert",
        "threads": 6,
        "target_chars": 1000,
        "telemetry_start": start_telemetry,
        "telemetry_end": get_telemetry(),
        "quiet_condition": {
            "description": "Kondisi Tenang (tanpa proses beban CPU tambahan)",
            "runs": quiet_runs,
            "median_of_medians_ms": round(float(sorted(quiet_medians)[1]), 2),
            "median_range_ms": [min(quiet_medians), max(quiet_medians)],
            "median_of_p95s_ms": round(float(sorted(quiet_p95s)[1]), 2),
            "p95_range_ms": [min(quiet_p95s), max(quiet_p95s)],
        },
        "contention_condition": {
            "description": "Kondisi Beban Tambahan (2 Python busy-loop workers memperebutkan 2 dari 6 core CPU)",
            "runs": contention_runs,
            "median_of_medians_ms": round(float(sorted(contention_medians)[1]), 2),
            "median_range_ms": [min(contention_medians), max(contention_medians)],
            "median_of_p95s_ms": round(float(sorted(contention_p95s)[1]), 2),
            "p95_range_ms": [min(contention_p95s), max(contention_p95s)],
        },
        "historical_outlier": old_run,
    }

    # Simpan hasil ke JSON
    out_file = ROOT / "reports/k6_contention_experiment.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    print(f"\n[OK] Laporan hasil eksperimen disimpan ke: {out_file}")

    # Tampilkan tabel perbandingan
    print("\n" + "=" * 80)
    print("TABEL HASIL PERBANDINGAN EKSPERIMEN HIPOTESIS K6 (INDOBERT 1000 KARAKTER)")
    print("=" * 80)
    print(f"| Kondisi Pengujian | Run 1 (Med/p95) | Run 2 (Med/p95) | Run 3 (Med/p95) | Median Representatif | p95 Representatif | Catatan / Load Avg |")
    print(f"| :--- | :---: | :---: | :---: | :---: | :---: | :--- |")
    print(f"| **Kondisi Tenang** | {quiet_runs[0]['median_ms']}/{quiet_runs[0]['p95_ms']} ms | {quiet_runs[1]['median_ms']}/{quiet_runs[1]['p95_ms']} ms | {quiet_runs[2]['median_ms']}/{quiet_runs[2]['p95_ms']} ms | **{summary['quiet_condition']['median_of_medians_ms']} ms** | **{summary['quiet_condition']['median_of_p95s_ms']} ms** | Load: {quiet_runs[-1]['load_avg_after'][0]:.2f} (Stabil) |")
    print(f"| **Beban 2 CPU Worker** | {contention_runs[0]['median_ms']}/{contention_runs[0]['p95_ms']} ms | {contention_runs[1]['median_ms']}/{contention_runs[1]['p95_ms']} ms | {contention_runs[2]['median_ms']}/{contention_runs[2]['p95_ms']} ms | **{summary['contention_condition']['median_of_medians_ms']} ms** | **{summary['contention_condition']['median_of_p95s_ms']} ms** | Load: {contention_runs[-1]['load_avg_after'][0]:.2f} (Tinggi) |")
    print(f"| **Pencilan Historis (Lama)** | - | - | - | **{old_run['median_ms']} ms** | **{old_run['p95_ms']} ms** | Run tunggal awal k6_indobert_threads6.json |")
    print("=" * 80)


if __name__ == "__main__":
    main()
