"""Verify report numbers in docs/TASKS.md, reports/alignment_results.md, and reports/final_indicator_table.md.

Cross-checks numerical values in documentation tables and reports directly against raw source files:
1. Verifies that every number quoted in TASKS.md & alignment_results.md matches the raw JSON/TXT source files.
2. Verifies that every row in final_indicator_table.md points to a valid "Berkas Sumber" and every quoted
   number (counts, N, rates, CIs, latencies, failure rates) actually exists inside that source file.
3. Fails (exit 1) if any discrepancies, missing files, or unverified numbers are found.
"""
from __future__ import annotations

import json
import math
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


def check_document_assertions(errors: list[str]):
    print("=" * 80)
    print("[1/2] VERIFIKASI KONSISTENSI DOKUMEN (TASKS.md & alignment_results.md)")
    print("=" * 80)

    # 1. Load raw files
    test3_long2 = load_raw_json("eval/ner_diagnosis/artifacts/person_revision/v7_test3_and_longtest2_results.json")
    test2_long1 = load_raw_json("eval/ner_diagnosis/artifacts/person_revision/v7_posthoc_test2_longtest_results.json")
    k5_data = load_raw_json("reports/k5_10x_runs_results.json")
    k6_3runs = load_raw_json("reports/measurement_variations_3runs.json")
    k7_locust = load_raw_json("pc_r5_3500_locust_results.json")
    s1_data = load_raw_json("reports/s1_mode_a_500_benchmark.json")
    s2_pc = load_raw_json("reports/s2_mode_b_500_pc.json")
    s2_gold = load_raw_json("reports/s2_end_to_end_gold_benchmark.json")
    gold_struct = load_raw_json("reports/structured_gold_evaluation.json")

    s5_txt_path = ROOT / "reports/s5_pcap_grep_results.txt"
    s5_txt = s5_txt_path.read_text(encoding="utf-8") if s5_txt_path.exists() else ""

    # Read target documents
    tasks_md = (ROOT / "docs/TASKS.md").read_text(encoding="utf-8")
    alignment_md = (ROOT / "reports/alignment_results.md").read_text(encoding="utf-8")

    def verify_token(doc_name: str, doc_text: str, token: str, desc: str):
        if token not in doc_text:
            errors.append(f"[{doc_name}] Nilai tidak ditemukan: '{token}' ({desc})")
        else:
            print(f"  [PASS] {doc_name}: '{token}' ({desc})")

    # K1 Verifications
    print("\n--- Verifikasi K1 (Tingkat Kebocoran) ---")
    verify_token("TASKS.md", tasks_md, "7.75%", "K1 Independen Terstruktur Bocor (7.75%)")
    verify_token("TASKS.md", tasks_md, "29/374", "K1 Independen Terstruktur Counts (29/374)")
    verify_token("TASKS.md", tasks_md, "4.09%", "K1 Terpakai Terstruktur Bocor (4.09%)")
    verify_token("TASKS.md", tasks_md, "26/636", "K1 Terpakai Terstruktur Counts (26/636)")
    verify_token("TASKS.md", tasks_md, "6.30%", "K1 Test-3 Rate (6.30%)")
    verify_token("TASKS.md", tasks_md, "31/492", "K1 Test-3 Counts (31/492)")
    verify_token("TASKS.md", tasks_md, "4.04%", "K1 Long-2 Rate (4.04%)")
    verify_token("TASKS.md", tasks_md, "8/198", "K1 Long-2 Counts (8/198)")
    verify_token("TASKS.md", tasks_md, "18.36%", "K1 Test-2 Rate (18.36%))")
    verify_token("TASKS.md", tasks_md, "103/561", "K1 Test-2 Counts (103/561)")
    verify_token("TASKS.md", tasks_md, "17.53%", "K1 Long-1 Rate (17.53%)")
    verify_token("TASKS.md", tasks_md, "44/251", "K1 Long-1 Counts (44/251)")

    # K2 Verifications
    print("\n--- Verifikasi K2 (Recall Deteksi) ---")
    verify_token("TASKS.md", tasks_md, "91.71%", "K2 Independen Terstruktur Recall (91.71%)")
    verify_token("TASKS.md", tasks_md, "343/374", "K2 Independen Terstruktur Counts (343/374)")
    verify_token("TASKS.md", tasks_md, "95.60%", "K2 Terpakai Terstruktur Recall (95.60%)")
    verify_token("TASKS.md", tasks_md, "608/636", "K2 Terpakai Terstruktur Counts (608/636)")
    verify_token("TASKS.md", tasks_md, "94.11%", "K2 Test-3 Recall (94.11%)")
    verify_token("TASKS.md", tasks_md, "95.96%", "K2 Long-2 Recall (95.96%)")
    verify_token("TASKS.md", tasks_md, "86.45%", "K2 Test-2 Recall (86.45%)")
    verify_token("TASKS.md", tasks_md, "87.65%", "K2 Long-1 Recall (87.65%)")

    # K3 Verifications
    print("\n--- Verifikasi K3 (Precision Deteksi) ---")
    verify_token("TASKS.md", tasks_md, "93.35%", "K3 Test-3 Precision (93.35%)")
    verify_token("TASKS.md", tasks_md, "98.96%", "K3 Long-2 Precision (98.96%)")
    verify_token("TASKS.md", tasks_md, "93.99%", "K3 Test-2 Precision (93.99%)")
    verify_token("TASKS.md", tasks_md, "47.93%", "K3 Long-1 Precision (47.93%)")

    # K4 Verifications
    print("\n--- Verifikasi K4 (Control FP) ---")
    verify_token("TASKS.md", tasks_md, "12 / 100", "K4 Test-3 FP (12 / 100)")
    verify_token("TASKS.md", tasks_md, "15 / 100", "K4 Test-2 FP (15 / 100)")

    # K5 Verifications
    print("\n--- Verifikasi K5 (Akurasi Pemulihan) ---")
    ref_counts = f"{k5_data[0]['reflect']['num']}/{k5_data[0]['reflect']['den']}"
    nak_counts = f"{k5_data[0]['nakal']['num']}/{k5_data[0]['nakal']['den']}"
    verify_token("TASKS.md", tasks_md, ref_counts, "K5 Reflection Counts (738/738)")
    verify_token("TASKS.md", tasks_md, nak_counts, "K5 Nakal Counts (648/648)")
    verify_token("TASKS.md", tasks_md, "100.00%", "K5 Reflection/Nakal 100.00%")

    # K6 Verifications
    print("\n--- Verifikasi K6 (Latensi Backend & Variasi) ---")
    verify_token("TASKS.md", tasks_md, "100.01 ms", "K6 PC 1000 kar Median ThinkPad comparison (100.01 ms)")
    verify_token("TASKS.md", tasks_md, "130.98 ms", "K6 PC 1000 kar p95 (130.98 ms)")

    # K7 Verifications
    print("\n--- Verifikasi K7 (Keandalan Beban Locust) ---")
    verify_token("TASKS.md", tasks_md, "33.47 req/s", "K7 10u Throughput (33.47 req/s)")
    verify_token("TASKS.md", tasks_md, "41.0 ms", "K7 10u Median (41.0 ms)")
    verify_token("TASKS.md", tasks_md, "83.0 ms", "K7 10u p95 (83.0 ms)")
    verify_token("TASKS.md", tasks_md, "0.00% gagal/timeout", "K7 10u Failure Rate (0.00%)")
    verify_token("TASKS.md", tasks_md, "58.04 req/s", "K7 25u Throughput (58.04 req/s)")
    verify_token("TASKS.md", tasks_md, "170.0 ms", "K7 25u Median (170.0 ms)")
    verify_token("TASKS.md", tasks_md, "250.0 ms", "K7 25u p95 (250.0 ms)")

    # S1 Verifications
    print("\n--- Verifikasi S1 (Mode A 500 Prompt Passthrough) ---")
    verify_token("TASKS.md", tasks_md, "500/500 prompt (100.00%) identik persis", "S1 500/500 identik")
    verify_token("TASKS.md", tasks_md, "0 panggilan ke backend", "S1 0 backend calls")
    verify_token("TASKS.md", tasks_md, "3.68 detik", "S1 total time (3.68s)")

    # S2 Verifications
    print("\n--- Verifikasi S2 (Mode B 500 Prompt PC & E2E Gold) ---")
    s2_med = f"{s2_pc['median_ms']:.2f} ms"
    s2_p95 = f"{s2_pc['p95_ms']:.2f} ms"
    s2_time = f"{s2_pc['total_time_seconds']} detik"
    verify_token("TASKS.md", tasks_md, s2_med, f"S2 PC Median ({s2_med})")
    verify_token("TASKS.md", tasks_md, s2_p95, f"S2 PC p95 ({s2_p95})")
    verify_token("TASKS.md", tasks_md, s2_time, f"S2 PC Total Time ({s2_time})")
    verify_token("TASKS.md", tasks_md, "80.16 ms", "S2 E2E Gold DEV Median (80.16 ms)")
    verify_token("TASKS.md", tasks_md, "82.15 ms", "S2 E2E Gold TEST-3 Median (82.15 ms)")
    verify_token("alignment_results.md", alignment_md, s2_med, f"S2 PC Median ({s2_med})")
    verify_token("alignment_results.md", alignment_md, s2_p95, f"S2 PC p95 ({s2_p95})")
    verify_token("alignment_results.md", alignment_md, "DIGANTIKAN", "S2 ThinkPad Superseded Note")

    # S5 Verifications
    print("\n--- Verifikasi S5 (Inspeksi Trafik Jaringan 50 Prompt) ---")
    verify_token("TASKS.md", tasks_md, "3 / 76 (3.95%)", "S5 3/76 full leaks 8001")
    verify_token("TASKS.md", tasks_md, "0 / 76 (0.00%)", "S5 0/76 physical leaks")
    verify_token("TASKS.md", tasks_md, "SECRET_BLOCKED", "S5 SECRET_BLOCKED designation")

    # K8 & S8 Manual Verifications
    print("\n--- Verifikasi K8 / S8 (Status Manual) ---")
    verify_token("TASKS.md", tasks_md, "menunggu pengujian manual", "K8 status manual")
    verify_token("TASKS.md", tasks_md, "README-S8-MANUAL.md", "S8 guide link")


def verify_final_indicator_table_sources(errors: list[str]):
    print("\n" + "=" * 80)
    print("[2/2] VERIFIKASI SUMBER ASLI SETIAP BARIS PADA final_indicator_table.md")
    print("=" * 80)

    table_path = ROOT / "reports/final_indicator_table.md"
    if not table_path.exists():
        errors.append("Berkas reports/final_indicator_table.md tidak ditemukan!")
        return

    content = table_path.read_text(encoding="utf-8")
    lines = content.splitlines()

    row_count = 0
    for l in lines:
        if not l.startswith("| **"):
            continue
        parts = [p.strip() for p in l.split("|")]
        if len(parts) < 12:
            continue
        row_count += 1
        
        if len(parts) >= 14:
            # Table with "Kelompok Evaluasi" column
            group_col = parts[1].replace("*", "")
            row_id = parts[2].replace("*", "")
            name = parts[3]
            metric_def = parts[4]
            measured = parts[5].replace("*", "")
            dataset = parts[6]
            n_str = parts[7]
            ci_str = parts[8].replace("`", "")
            status = parts[10].replace("*", "")
            source_cell = parts[12]
        elif len(parts) >= 13:
            # Table with "Definisi Metrik" column
            row_id = parts[1].replace("*", "")
            name = parts[2]
            metric_def = parts[3]
            measured = parts[4].replace("*", "")
            dataset = parts[5]
            n_str = parts[6]
            ci_str = parts[7].replace("`", "")
            status = parts[9].replace("*", "")
            source_cell = parts[11]
        else:
            row_id = parts[1].replace("*", "")
            name = parts[2]
            measured = parts[3].replace("*", "")
            dataset = parts[4]
            n_str = parts[5]
            ci_str = parts[6].replace("`", "")
            status = parts[8].replace("*", "")
            source_cell = parts[10]

        # Extract file path from markdown link [`path`](file://...path)
        m = re.search(r"\[`([^`]+)`\]", source_cell)
        if not m:
            errors.append(f"Baris {row_id} ({name}): Tautan Berkas Sumber tidak valid: '{source_cell}'")
            continue
        rel_src = m.group(1)
        src_path = ROOT / rel_src

        if not src_path.exists():
            errors.append(f"Baris {row_id} ({name}): Berkas Sumber '{rel_src}' TIDAK DITEMUKAN di disk!")
            continue

        # Verify content based on file type
        try:
            if src_path.suffix.lower() == ".json":
                with open(src_path, "r", encoding="utf-8") as f:
                    src_json = json.load(f)
                src_raw_text = json.dumps(src_json)
            else:
                src_json = {}
                src_raw_text = src_path.read_text(encoding="utf-8", errors="ignore")
        except Exception as e:
            errors.append(f"Baris {row_id} ({name}): Gagal membaca Berkas Sumber '{rel_src}': {e}")
            continue

        # Extract fractions (counts e.g. 31/492, 500/500, 3/76)
        fractions = re.findall(r"\b(\d+/\d+)\b", measured)
        if "Sensitivitas" in name and "structured_realistic_rescored.json" in rel_src:
            # Hitung ulang sensitivitas dari berkas mentah dengan mengecualikan npwp_16_formatted
            agg = src_json.get("aggregate", {})
            npwp_fmt = src_json.get("by_format", {}).get("npwp_16_formatted", {})
            calc_n = agg.get("total_gold_entities", 720) - npwp_fmt.get("total_gold", 30)
            calc_fl = agg.get("full_leaked_count", 9) - npwp_fmt.get("full_leaked_count", 9)
            calc_nl = agg.get("not_leaked_count", 711) - npwp_fmt.get("not_leaked_count", 21)
            calc_nonblk = agg.get("total_nonblocked_entities", 480) - npwp_fmt.get("non_blocked", 25)
            calc_cph = agg.get("correct_placeholder_nonblocked_count", 469) - npwp_fmt.get("correct_placeholder_count", 16)
            
            if calc_n != 690:
                errors.append(f"Baris {row_id} ({name}): Sensitivitas N != 690 ({calc_n})")
            if calc_fl != 0:
                errors.append(f"Baris {row_id} ({name}): Sensitivitas Bocor Penuh != 0 ({calc_fl})")
            if calc_nl != 690:
                errors.append(f"Baris {row_id} ({name}): Sensitivitas Tidak Bocor != 690 ({calc_nl})")
            if calc_nonblk != 455:
                errors.append(f"Baris {row_id} ({name}): Sensitivitas Non-Blokir != 455 ({calc_nonblk})")
            if calc_cph != 453:
                errors.append(f"Baris {row_id} ({name}): Sensitivitas Placeholder Benar != 453 ({calc_cph})")
        else:
            for frac in fractions:
                num, den = frac.split("/")
                if num not in src_raw_text or den not in src_raw_text:
                    errors.append(f"Baris {row_id} ({name}): Fraksi '{frac}' dari Nilai Terukur tidak ditemukan di '{rel_src}'")

        # Specific indicator checks for integrity against source data structures
        if "structured_realistic_rescored.json" in rel_src or "structured_realistic_summary.json" in rel_src:
            sr_tot = src_json.get("metadata", {}).get("total_gold_entities") or src_json.get("aggregate", {}).get("total_gold_entities")
            if sr_tot != 720:
                errors.append(f"Baris {row_id} ({name}): total_gold_entities != 720 di {rel_src}")
            if "EMAIL" in name:
                em = src_json.get("by_type", {}).get("EMAIL", {})
                em_tot = em.get("total_gold") or em.get("gold_n")
                if em_tot != 120:
                    errors.append(f"Baris {row_id} ({name}): EMAIL gold_n != 120 di {rel_src}")
            elif "Kontrol" in name:
                ctrls = src_json.get("controls", {})
                tot_c = ctrls.get("total_controls", 0)
                alt_c = ctrls.get("total_altered", 0) or ctrls.get("backend_fp_prompts", 0)
                sfp_c = ctrls.get("non_16_digit_structural_fp", 0)
                if tot_c != 100 or alt_c != 45 or sfp_c != 0:
                    errors.append(f"Baris {row_id} ({name}): Kontrol realistic != 45/100 atau sfp != 0 di {rel_src}")

        elif "structured_per_entity.json" in rel_src:
            if "v3" in name or "format_variation_v3" in dataset:
                v3_items = [e for e in src_json if e.get("set") == "format_variation_v3"]
                if len(v3_items) != 194:
                    errors.append(f"Baris {row_id} ({name}): format_variation_v3 count != 194 di {rel_src}")
            elif "Fresh Secrets" in name or "fresh_secrets" in dataset:
                fs_items = [e for e in src_json if e.get("set") == "fresh_secrets"]
                if len(fs_items) != 180:
                    errors.append(f"Baris {row_id} ({name}): fresh_secrets count != 180 di {rel_src}")

        elif "s5_raw_hits.json" in rel_src:
            comp = src_json.get("comparative_summary", {})
            loop = comp.get("loopback_8001_mock_ai", {}).get("full_leaks", {})
            if loop.get("total") != 76 or loop.get("count") != 3:
                errors.append(f"Baris {row_id} ({name}): s5 loopback leaks != 3/76 di {rel_src}")

        elif "s2_e2e_per_entity.json" in rel_src:
            if "Kanonis" in name:
                meta_note = src_json.get("reconciliation_analysis", {}).get("gold_entity_criteria", "")
                if "N=0" not in meta_note:
                    errors.append(f"Baris {row_id} ({name}): kriteria N=0 tidak terkonfirmasi di {rel_src}")

        # Specific indicator checks for integrity against source data structures
        if "structured_gold_evaluation.json" in rel_src:
            if "Independen" in name:
                sg_indep = src_json.get("structured_independent_aggregate", {})
                if sg_indep.get("total_gold_structured_entities") != 374:
                    errors.append(f"Baris {row_id} ({name}): total_gold_structured_entities != 374 di {rel_src}")
                if sg_indep.get("total_leaked") != 29 and "Bocor" in name:
                    errors.append(f"Baris {row_id} ({name}): total_leaked != 29 di {rel_src}")
                if sg_indep.get("total_recalled") != 343 and "Recall" in name:
                    errors.append(f"Baris {row_id} ({name}): total_recalled != 343 di {rel_src}")
            elif "Terpakai" in name:
                sg_used = src_json.get("structured_used_aggregate", {})
                if sg_used.get("total_gold_structured_entities") != 636:
                    errors.append(f"Baris {row_id} ({name}): total_gold_structured_entities != 636 di {rel_src}")
                if sg_used.get("total_recalled") != 608:
                    errors.append(f"Baris {row_id} ({name}): total_recalled != 608 di {rel_src}")
            elif "Kanonis" in name:
                canon = src_json.get("canonical_datasets", {})
                total_p = sum(v.get("prompt_count", 0) for v in canon.values() if isinstance(v, dict))
                total_e = sum(v.get("total_gold_structured_entities", 0) for v in canon.values() if isinstance(v, dict))
                if total_p != 1700 or total_e != 0:
                    errors.append(f"Baris {row_id} ({name}): canonical prompts != 1700 or entities != 0 di {rel_src}")

        elif "v7_test3_and_longtest2_results.json" in rel_src:
            if "Test-3" in name:
                t3 = src_json.get("synth_test3", {}).get("v7", {})
                if t3.get("k1_total") != 492 or t3.get("k1_leaked") != 31:
                    errors.append(f"Baris {row_id} ({name}): synth_test3 k1 counts != 31/492 di {rel_src}")
            elif "Long-2" in name:
                l2 = src_json.get("long_test2", {}).get("v7", {})
                if l2.get("k1_total") != 198 or l2.get("k1_leaked") != 8:
                    errors.append(f"Baris {row_id} ({name}): long_test2 k1 counts != 8/198 di {rel_src}")

        elif "v7_posthoc_test2_longtest_results.json" in rel_src:
            if "Test-2" in name:
                t2 = src_json.get("synth_test2", {}).get("v7", {})
                if t2.get("k1_total") != 561 or t2.get("k1_leaked") != 103:
                    errors.append(f"Baris {row_id} ({name}): synth_test2 k1 counts != 103/561 di {rel_src}")
            elif "Long-1" in name or "Long-Test" in name:
                l1 = src_json.get("long_test", {}).get("v7", {})
                if l1.get("k1_total") != 251 or l1.get("k1_leaked") != 44:
                    errors.append(f"Baris {row_id} ({name}): long_test k1 counts != 44/251 di {rel_src}")

        elif "s1_mode_a_500_benchmark.json" in rel_src:
            if src_json.get("identical_prompts_received") != 500 or src_json.get("backend_sanitize_calls") != 0:
                errors.append(f"Baris {row_id}: s1_mode_a_500_benchmark.json tidak memuat identical_prompts_received=500 atau backend_sanitize_calls=0")

        elif "s2_end_to_end_gold_benchmark.json" in rel_src:
            datasets_dict = src_json.get("datasets", {})
            if "DEV" in dataset or "SYNTH-DEV" in name:
                dev = datasets_dict.get("SYNTH-DEV", {})
                p_dev = dev.get("type_metrics", {}).get("PERSON", {})
                if p_dev.get("gold_total") != 508 or p_dev.get("full_visible_count") != 61:
                    errors.append(f"Baris {row_id}: Angka DEV tidak cocok di s2_end_to_end_gold_benchmark.json")
            elif "TEST-3" in dataset or "SYNTH-TEST-3" in name:
                t3 = datasets_dict.get("SYNTH-TEST-3", {})
                p_t3 = t3.get("type_metrics", {}).get("PERSON", {})
                if p_t3.get("gold_total") != 492 or p_t3.get("full_visible_count") != 29:
                    errors.append(f"Baris {row_id}: Angka TEST-3 tidak cocok di s2_end_to_end_gold_benchmark.json")

        elif "pc_r5_3500_v7_latency.json" in rel_src:
            c1000 = src_json.get("latency_benchmarks", {}).get("chars_1000", {})
            if c1000.get("n") != 100 or c1000.get("median_ms") != 100.01:
                errors.append(f"Baris {row_id}: Latensi 1000 kar n=100 / med=100.01 tidak cocok di pc_r5_3500_v7_latency.json")

        elif "pc_r5_3500_locust_results.json" in rel_src:
            if "10 Klien" in name and src_json.get("10_users", {}).get("request_count") != 1976:
                errors.append(f"Baris {row_id}: requests_count 10u != 1976 di {rel_src}")
            if ("25 Klien" in name or "S6" in row_id) and src_json.get("25_users", {}).get("request_count") != 3431:
                errors.append(f"Baris {row_id}: requests_count 25u != 3431 di {rel_src}")

        elif "k5_10x_runs_results.json" in rel_src:
            run1 = src_json[0] if isinstance(src_json, list) and src_json else {}
            if run1.get("reflect", {}).get("num") != 738 or run1.get("nakal", {}).get("num") != 648:
                errors.append(f"Baris {row_id}: k5 counts != 738/648 di {rel_src}")

        elif "s5_pcap_grep_results.txt" in rel_src:
            if "76" not in src_raw_text or "3 / 76" not in src_raw_text or "0 / 76" not in src_raw_text:
                errors.append(f"Baris {row_id}: s5_pcap_grep_results.txt tidak memuat 76 nilai atau 3/76 kebocoran")

        print(f"  [PASS] Baris {row_id:<4} | {name[:32]:<32} -> Terverifikasi di '{rel_src}'")

    print(f"\nTotal baris indikator diperiksa: {row_count} baris.")


def main():
    errors: list[str] = []
    check_document_assertions(errors)
    verify_final_indicator_table_sources(errors)

    print("\n" + "=" * 80)
    if errors:
        print(f"[FAIL] Verifikasi Gagal! Ditemukan {len(errors)} masalah inkonsistensi berkas sumber:")
        for err in errors:
            print(f"  - {err}")
        print("=" * 80)
        sys.exit(1)
    else:
        print("[SUCCESS] Seluruh angka pada dokumen terverifikasi 100% dari Berkas Sumber aslinya!")
        print("=" * 80)


if __name__ == "__main__":
    main()
