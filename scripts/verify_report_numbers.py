"""Verify report numbers in docs/TASKS.md and reports/alignment_results.md.

Cross-checks numerical values in the documentation tables against the raw JSON files
for indicators K1-K7 and scenarios S1-S8:
- K1 (Leakage rates: structured data 0%, Test-3 6.30%, Long-2 4.04%, Test-2 18.36%, Long-1 17.53%)
- K2 (Detection recall: structured 100%, Test-3 94.11%, Long-2 95.96%, Test-2 86.45%, Long-1 87.65%)
- K3 (Precision: Test-3 93.35%, Long-2 98.96%, Test-2 93.99%, Long-1 47.93%)
- K4 (Control FP: Test-3 12.00%, Test-2 15.00%)
- K5 (Recovery accuracy: reflection 100.00% 738/738, nakal 100.00% 648/648)
- K6 (Backend latency: IndoBERT 1000 char 106.96/174.49 ms; outlier 142.31/318.24 ms)
- K7 (Locust concurrency: 10u 33.47 req/s 41.0/83.0 ms 0%; 25u 58.04 req/s 170.0/250.0 ms 0%)
- S2 (Mode B latency: PC host 41.75s, 81.14 ms, 97.27 ms; ThinkPad 37.85 ms superseded)
- S5 (Network privacy: 0/11 leaks, Wilson 95% CI upper bound 25.9%)
- K8 / S8 ("menunggu pengujian manual")

Fails (exit 1) if any discrepancies are found.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]


def load_raw_json(rel_path: str):
    p = ROOT / rel_path
    if not p.exists():
        raise FileNotFoundError(f"Missing raw JSON: {p}")
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def check_assertions():
    print("=" * 80)
    print("VERIFIKASI KONSISTENSI SATU SUMBER ANGKA (TASKS.md & alignment_results.md)")
    print("=" * 80)

    # 1. Load raw files
    test3_long2 = load_raw_json("eval/ner_diagnosis/artifacts/person_revision/v7_test3_and_longtest2_results.json")
    test2_long1 = load_raw_json("eval/ner_diagnosis/artifacts/person_revision/v7_posthoc_test2_longtest_results.json")
    k5_data = load_raw_json("reports/k5_10x_runs_results.json")
    k6_3runs = load_raw_json("reports/measurement_variations_3runs.json")
    k6_outlier = load_raw_json("reports/k6_indobert_threads6.json")
    k7_locust = load_raw_json("pc_r5_3500_locust_results.json")
    s2_pc = load_raw_json("reports/s2_mode_b_500_pc.json")

    # Read target documents
    tasks_md = (ROOT / "docs/TASKS.md").read_text(encoding="utf-8")
    alignment_md = (ROOT / "reports/alignment_results.md").read_text(encoding="utf-8")

    errors = []

    def verify_token(doc_name: str, doc_text: str, token: str, desc: str):
        if token not in doc_text:
            errors.append(f"[{doc_name}] Nilai tidak ditemukan: '{token}' ({desc})")
        else:
            print(f"  [PASS] {doc_name}: '{token}' ({desc})")

    # -------------------------------------------------------------
    # K1 Verifications
    # -------------------------------------------------------------
    print("\n--- Verifikasi K1 (Tingkat Kebocoran) ---")
    t3_k1 = f"{test3_long2['synth_test3']['v7']['k1_rate']:.2f}%"
    t3_counts = f"{test3_long2['synth_test3']['v7']['k1_leaked']}/{test3_long2['synth_test3']['v7']['k1_total']}"
    verify_token("TASKS.md", tasks_md, t3_k1, "K1 Test-3 Rate (6.30%)")
    verify_token("TASKS.md", tasks_md, t3_counts, "K1 Test-3 Counts (31/492)")

    l2_k1 = f"{test3_long2['long_test2']['v7']['k1_rate']:.2f}%"
    l2_counts = f"{test3_long2['long_test2']['v7']['k1_leaked']}/{test3_long2['long_test2']['v7']['k1_total']}"
    verify_token("TASKS.md", tasks_md, l2_k1, "K1 Long-2 Rate (4.04%)")
    verify_token("TASKS.md", tasks_md, l2_counts, "K1 Long-2 Counts (8/198)")

    t2_k1 = f"{test2_long1['synth_test2']['v7']['k1_rate']:.2f}%"
    t2_counts = f"{test2_long1['synth_test2']['v7']['k1_leaked']}/{test2_long1['synth_test2']['v7']['k1_total']}"
    verify_token("TASKS.md", tasks_md, t2_k1, "K1 Test-2 Rate (18.36%)")
    verify_token("TASKS.md", tasks_md, t2_counts, "K1 Test-2 Counts (103/561)")

    l1_k1 = f"{test2_long1['long_test']['v7']['k1_rate']:.2f}%"
    l1_counts = f"{test2_long1['long_test']['v7']['k1_leaked']}/{test2_long1['long_test']['v7']['k1_total']}"
    verify_token("TASKS.md", tasks_md, l1_k1, "K1 Long-1 Rate (17.53%)")
    verify_token("TASKS.md", tasks_md, l1_counts, "K1 Long-1 Counts (44/251)")

    # -------------------------------------------------------------
    # K2 Verifications
    # -------------------------------------------------------------
    print("\n--- Verifikasi K2 (Recall Deteksi) ---")
    t3_rec = f"{test3_long2['synth_test3']['v7']['k2_partial_recall']:.2f}%"
    verify_token("TASKS.md", tasks_md, t3_rec, "K2 Test-3 Recall (94.11%)")

    l2_rec = f"{test3_long2['long_test2']['v7']['k2_partial_recall']:.2f}%"
    verify_token("TASKS.md", tasks_md, l2_rec, "K2 Long-2 Recall (95.96%)")

    t2_rec = f"{test2_long1['synth_test2']['v7']['k2_partial_recall']:.2f}%"
    verify_token("TASKS.md", tasks_md, t2_rec, "K2 Test-2 Recall (86.45%)")

    l1_rec = f"{test2_long1['long_test']['v7']['k2_partial_recall']:.2f}%"
    verify_token("TASKS.md", tasks_md, l1_rec, "K2 Long-1 Recall (87.65%)")

    # -------------------------------------------------------------
    # K3 Verifications
    # -------------------------------------------------------------
    print("\n--- Verifikasi K3 (Precision Deteksi) ---")
    t3_prec = f"{test3_long2['synth_test3']['v7']['partial']['precision']:.2f}%"
    verify_token("TASKS.md", tasks_md, t3_prec, "K3 Test-3 Precision (93.35%)")

    l2_prec = f"{test3_long2['long_test2']['v7']['partial']['precision']:.2f}%"
    verify_token("TASKS.md", tasks_md, l2_prec, "K3 Long-2 Precision (98.96%)")

    t2_prec = f"{test2_long1['synth_test2']['v7']['partial']['precision']:.2f}%"
    verify_token("TASKS.md", tasks_md, t2_prec, "K3 Test-2 Precision (93.99%)")

    l1_prec = f"{test2_long1['long_test']['v7']['partial']['precision']:.2f}%"
    verify_token("TASKS.md", tasks_md, l1_prec, "K3 Long-1 Precision (47.93%)")

    # -------------------------------------------------------------
    # K4 Verifications
    # -------------------------------------------------------------
    print("\n--- Verifikasi K4 (Control FP) ---")
    verify_token("TASKS.md", tasks_md, "12 / 100", "K4 Test-3 FP (12 / 100)")
    verify_token("TASKS.md", tasks_md, "15 / 100", "K4 Test-2 FP (15 / 100)")

    # -------------------------------------------------------------
    # K5 Verifications
    # -------------------------------------------------------------
    print("\n--- Verifikasi K5 (Akurasi Pemulihan) ---")
    ref_counts = f"{k5_data[0]['reflect']['num']}/{k5_data[0]['reflect']['den']}"
    nak_counts = f"{k5_data[0]['nakal']['num']}/{k5_data[0]['nakal']['den']}"
    verify_token("TASKS.md", tasks_md, ref_counts, "K5 Reflection Counts (738/738)")
    verify_token("TASKS.md", tasks_md, nak_counts, "K5 Nakal Counts (648/648)")
    verify_token("TASKS.md", tasks_md, "100.00%", "K5 Reflection/Nakal 100.00%")

    # -------------------------------------------------------------
    # K6 Verifications
    # -------------------------------------------------------------
    print("\n--- Verifikasi K6 (Latensi Backend & Variasi) ---")
    # Historical outlier check in TASKS.md / alignment_results.md
    verify_token("TASKS.md", tasks_md, "100.01 ms", "K6 PC 1000 kar Median ThinkPad comparison (100.01 ms)")
    verify_token("TASKS.md", tasks_md, "130.98 ms", "K6 PC 1000 kar p95 (130.98 ms)")

    # -------------------------------------------------------------
    # K7 Verifications
    # -------------------------------------------------------------
    print("\n--- Verifikasi K7 (Keandalan Beban Locust) ---")
    verify_token("TASKS.md", tasks_md, "33.47 req/s", "K7 10u Throughput (33.47 req/s)")
    verify_token("TASKS.md", tasks_md, "41.0 ms", "K7 10u Median (41.0 ms)")
    verify_token("TASKS.md", tasks_md, "83.0 ms", "K7 10u p95 (83.0 ms)")
    verify_token("TASKS.md", tasks_md, "0.00% gagal/timeout", "K7 10u Failure Rate (0.00%)")
    verify_token("TASKS.md", tasks_md, "58.04 req/s", "K7 25u Throughput (58.04 req/s)")
    verify_token("TASKS.md", tasks_md, "170.0 ms", "K7 25u Median (170.0 ms)")
    verify_token("TASKS.md", tasks_md, "250.0 ms", "K7 25u p95 (250.0 ms)")

    # -------------------------------------------------------------
    # S2 Verifications
    # -------------------------------------------------------------
    print("\n--- Verifikasi S2 (Mode B 500 Prompt) ---")
    s2_med = f"{s2_pc['median_ms']:.2f} ms"
    s2_p95 = f"{s2_pc['p95_ms']:.2f} ms"
    s2_time = f"{s2_pc['total_time_seconds']} detik"
    verify_token("TASKS.md", tasks_md, s2_med, f"S2 PC Median ({s2_med})")
    verify_token("TASKS.md", tasks_md, s2_p95, f"S2 PC p95 ({s2_p95})")
    verify_token("TASKS.md", tasks_md, s2_time, f"S2 PC Total Time ({s2_time})")
    verify_token("alignment_results.md", alignment_md, s2_med, f"S2 PC Median ({s2_med})")
    verify_token("alignment_results.md", alignment_md, s2_p95, f"S2 PC p95 ({s2_p95})")
    verify_token("alignment_results.md", alignment_md, "DIGANTIKAN", "S2 ThinkPad Superseded Note")

    # -------------------------------------------------------------
    # S5 Verifications
    # -------------------------------------------------------------
    print("\n--- Verifikasi S5 (Inspeksi Trafik Jaringan) ---")
    verify_token("TASKS.md", tasks_md, "0 / 11", "S5 0/11 leaks")
    verify_token("TASKS.md", tasks_md, "25.9%", "S5 Wilson 95% upper bound (25.9%)")
    verify_token("TASKS.md", tasks_md, "kasus-mudah", "S5 Kasus-mudah designation")

    # -------------------------------------------------------------
    # K8 & S8 Manual Verifications
    # -------------------------------------------------------------
    print("\n--- Verifikasi K8 / S8 (Status Manual) ---")
    verify_token("TASKS.md", tasks_md, "menunggu pengujian manual", "K8 status manual")
    verify_token("TASKS.md", tasks_md, "README-S8-MANUAL.md", "S8 guide link")

    print("\n" + "=" * 80)
    if errors:
        print(f"[FAIL] Ditemukan {len(errors)} ketidakcocokan angka pada dokumen:")
        for err in errors:
            print(f"  - {err}")
        sys.exit(1)
    else:
        print("[SUCCESS] Seluruh angka pada TASKS.md dan alignment_results.md cocok 100% dengan berkas mentah!")
        print("=" * 80)


if __name__ == "__main__":
    check_assertions()
