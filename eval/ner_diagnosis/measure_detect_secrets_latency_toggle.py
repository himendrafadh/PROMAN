import json
import os
import sys
import tempfile
import time
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT)]

os.environ.setdefault("TLDEXTRACT_CACHE", str(Path(tempfile.gettempdir()) / "tldextract"))
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

# Prepare realistic 1000-character prompt
sample_1000 = (
    "Laporan ini mendokumentasikan hasil pengujian sistem keamanan dan privasi data AI-PromptSecurity "
    "yang dirancang untuk mencegah kebocoran informasi identitas pribadi (PII) dan kredensial rahasia "
    "pada interaksi prompt peramban web menuju model bahasa besar (LLM). Dalam implementasi produksi, "
    "setiap prompt pengguna dianalisis secara berurutan menggunakan arsitektur hybrid yang menggabungkan "
    "model transformer token-classification terakselerasi ONNX Runtime CPU dan modul recognizer berbasis "
    "ekspresi reguler Presidio. Pengujian dilakukan secara berkala untuk mengevaluasi kinerja deteksi pada "
    "berbagai variasi teks dokumen panjang, termasuk penanganan singkatan alamat, teks kolokial, nama orang, "
    "nomor pokok wajib pajak, nomor induk kependudukan, nomor kartu kredit, serta token otentikasi vendor API. "
    "Seluruh proses sanitasi dan pemulihan dirancang agar berjalan dengan latensi sub-detik yang sangat stabil, "
    "sehingga pengalaman interaksi pengguna pada situs web AI komersial tetap responsif dan bebas hambatan."
)
assert len(sample_1000) >= 1000, f"Length is {len(sample_1000)}, need >= 1000"
sample_1000 = sample_1000[:1000]

import main as api

def benchmark_with_toggle(enable_ds: bool, n=100, warmup=10):
    api.ENABLE_DETECT_SECRETS = enable_ds
    
    # Warmup
    for _ in range(warmup):
        req = api.PromptRequest(text=sample_1000)
        api.sanitize_prompt(req)
        
    latencies_ms = []
    for _ in range(n):
        t0 = time.perf_counter()
        req = api.PromptRequest(text=sample_1000)
        api.sanitize_prompt(req)
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)
        
    arr = np.array(latencies_ms)
    return {
        "enabled": enable_ds,
        "sample_length_chars": len(sample_1000),
        "requests_count": n,
        "warmup_count": warmup,
        "median_ms": round(float(np.median(arr)), 3),
        "mean_ms": round(float(np.mean(arr)), 3),
        "p95_ms": round(float(np.percentile(arr, 95)), 3),
        "min_ms": round(float(np.min(arr)), 3),
        "max_ms": round(float(np.max(arr)), 3),
    }

print("Running benchmark WITH detect-secrets layer (ENABLE_DETECT_SECRETS=True)...")
res_with = benchmark_with_toggle(True)

print("Running benchmark WITHOUT detect-secrets layer (ENABLE_DETECT_SECRETS=False)...")
res_without = benchmark_with_toggle(False)

overhead_median_ms = round(res_with["median_ms"] - res_without["median_ms"], 3)
overhead_p95_ms = round(res_with["p95_ms"] - res_without["p95_ms"], 3)

out = {
    "prompt_length_chars": 1000,
    "with_detect_secrets": res_with,
    "without_detect_secrets": res_without,
    "overhead_ms": {
        "median_delta_ms": overhead_median_ms,
        "p95_delta_ms": overhead_p95_ms,
    },
    "machine_spec": "LENOVO ThinkPad (21J3A000CD), AMD Ryzen 7 PRO 7840U w/ Radeon 780M Graphics (8C/16T, 3.3 GHz), 16 GB LPDDR5x (13.65 GB usable), Windows 11 Home (Build 26200), ONNX threads = 8, AC Power Online",
}

out_path = ROOT / "reports/detect_secrets_latency_toggle.json"
out_path.write_text(json.dumps(out, indent=2), encoding="utf-8")
print(f"Results saved to {out_path}")
print(f"With DS: median={res_with['median_ms']} ms, p95={res_with['p95_ms']} ms")
print(f"Without DS: median={res_without['median_ms']} ms, p95={res_without['p95_ms']} ms")
print(f"Overhead: median={overhead_median_ms} ms, p95={overhead_p95_ms} ms")
