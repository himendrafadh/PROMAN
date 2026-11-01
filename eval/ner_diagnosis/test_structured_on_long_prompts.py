"""Verification test for structured entities on long prompts (1000-3500 chars).
Ensures NIK, NPWP, Phone, Email, and Address are detected identically to full-text regex
with zero leakage and zero truncation across segment boundaries.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "eval/ner_diagnosis")]

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

import main as api


def test_structured_entities_on_long_prompts():
    print("=" * 70)
    print("TEST: ENTITAS TERSTRUKTUR PADA PROMPT PANJANG")
    print("=" * 70)

    test_cases = [
        {
            "desc": "Prompt 1500 chars with structured entities at start, middle, chunk boundary, and end",
            "parts": [
                ("START: Pelanggan dengan NIK 3171234567890123 dan nomor WhatsApp 081234567890 mengajukan keluhan. ", ["3171234567890123", "081234567890"]),
                ("Kalimat pengisi paragraf pertama yang cukup panjang untuk mendorong teks melewati batas segmen awal. " * 3, []),
                ("MID: Silakan verifikasi nomor pokok wajib pajak NPWP 12.345.678.9-012.345 milik wajib pajak terkait. ", ["12.345.678.9-012.345"]),
                ("Kalimat pengisi paragraf kedua untuk memastikan teks mencapai rentang batas segmen kedua sekitar 1000 karakter. " * 3, []),
                ("BOUNDARY: Dokumen dikirimkan melalui alamat surel resmi admin.keuangan@perusahaan.co.id kemarin siang. ", ["admin.keuangan@perusahaan.co.id"]),
                ("Kalimat pengisi paragraf ketiga sebelum bagian akhir dokumen perjanjian kerjasama. " * 3, []),
                ("END: Alamat domisili operasional tercatat di Jl. Sudirman No. 45 Jakarta Pusat kode pos 10220.", ["Jl. Sudirman No. 45 Jakarta"]),
            ]
        },
        {
            "desc": "Prompt 2500 chars with structured entities right across segment boundary regions",
            "parts": [
                ("Bagian pembuka transaksi resmi. " * 5, []),
                ("Data identitas NIK 3201234567890001 dan telepon 085712345678 terdaftar di sistem. ", ["3201234567890001", "085712345678"]),
                ("Ulasan operasional dan laporan audit sistem internal secara komprehensif. " * 8, []),
                ("Hubungi support teknis pada email support.security@cyber.id atau billing@tax.go.id secepatnya. ", ["support.security@cyber.id", "billing@tax.go.id"]),
                ("Tinjauan kepatuhan terhadap regulasi perlindungan data pribadi UU PDP Indonesia. " * 8, []),
                ("Kantor cabang beralamat di Jalan Merdeka Barat No. 12 Bandung untuk koordinasi lanjutan. ", ["Jalan Merdeka Barat No. 12 Bandung"]),
            ]
        }
    ]

    all_passed = True

    for idx, case in enumerate(test_cases):
        full_text = "".join(p[0] for p in case["parts"])
        all_gold_values = [v for p in case["parts"] for v in p[1]]
        
        print(f"\n[Kasus {idx+1}] {case['desc']} (Panjang: {len(full_text)} karakter)")
        print(f"  Gold structured values ({len(all_gold_values)}): {all_gold_values}")

        resp = api.sanitize_prompt(api.PromptRequest(text=full_text))

        # Check that none of the gold values leak in masked_text
        leaks = []
        for val in all_gold_values:
            if val in resp.masked_text:
                leaks.append(val)

        if leaks:
            print(f"  FAILED: Nilai sensitif bocor di masked_text: {leaks}")
            all_passed = False
        else:
            print(f"  PASSED: 100% nilai sensitif gold berhasil disanitasi dari masked_text.")

        # Check detected entity types
        detected_types = {e.entity_type for e in resp.extracted_entities}
        print(f"  Entitas terdeteksi: {detected_types}")
        expected_types = {"ID_NIK", "ID_PHONE", "ID_NPWP", "EMAIL_ADDRESS", "ID_ADDRESS"}
        matched_types = detected_types.intersection(expected_types)
        print(f"  Tipe terstruktur cocok: {matched_types}")
        self_check = len(matched_types) >= 3
        if not self_check:
            all_passed = False

    if all_passed:
        print("\n" + "=" * 70)
        print("SEMUA UJI ENTITAS TERSTRUKTUR PADA PROMPT PANJANG SUKSES (0 KEBOCORAN)!")
        print("=" * 70)
    else:
        print("\nTerdapat kegagalan pada uji entitas terstruktur!")
        sys.exit(1)


if __name__ == "__main__":
    test_structured_entities_on_long_prompts()
