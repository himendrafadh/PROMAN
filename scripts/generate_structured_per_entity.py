#!/usr/bin/env python3
"""
Skrip Pembangkit reports/structured_per_entity.json
Menghasilkan catatan per-entitas untuk evaluasi K1 (kebocoran) dan K2 (recall deteksi)
pada seluruh himpunan data terstruktur:
1. format_variation_test_v3.jsonl (Independen - variasi format v3)
2. fresh_secrets_frozen_dataset.jsonl (Independen - token rahasia & kartu)
3. secrets_eval_300.jsonl (Terpakai - himpunan rahasia awal 300 prompt)
4. format_variation_test_v2.jsonl (Terpakai - variasi format v2)
5. format_variation_test.jsonl (Terpakai - variasi format v1)
6. npwp_frozen_dataset.jsonl (Terpakai - uji regresi NPWP 210 prompt)

Menyimpan hasil ke reports/structured_per_entity.json.
Nilai asli mentah disamarkan untuk mematuhi aturan privasi.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path
from collections import Counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

os.environ.setdefault("TLDEXTRACT_CACHE", str(Path(tempfile.gettempdir()) / "tldextract"))
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ["INFERENCE_BACKEND"] = "onnx"

import main as api

TARGET_STRUCTURED_TYPES = {
    "ID_NIK",
    "ID_NPWP",
    "EMAIL_ADDRESS",
    "ID_PHONE",
    "CREDIT_CARD",
    "API_KEY",
}


def mask_secret(val: str) -> str:
    if len(val) <= 6:
        return val[0] + "***" + val[-1] if len(val) > 1 else "***"
    return val[:3] + "..." + val[-3:]


def get_format_category(record: dict, ent: dict, set_name: str) -> str:
    cat = record.get("category") or record.get("group")
    if cat:
        return str(cat)
    # Deteksi format dari teks atau tipe jika tidak ada kategori eksplisit
    val = ent.get("value", "")
    t = ent.get("entity_type") or ent.get("type")
    if t == "CREDIT_CARD":
        clean_digits = "".join(ch for ch in val if ch.isdigit())
        if len(clean_digits) == 15 and val.startswith(("34", "37")):
            return "amex_15_digits"
        elif len(clean_digits) == 14 and val.startswith(("300", "305", "36", "38")):
            return "diners_14_digits"
        elif len(clean_digits) == 16:
            return "cc_16_digits"
        return "credit_card"
    elif t == "API_KEY":
        if val.startswith("ghp_") or val.startswith("gho_") or val.startswith("ghs_"):
            return "github_pat"
        elif val.startswith("xoxb-") or val.startswith("xoxp-"):
            return "slack_token"
        elif val.startswith("sk_live_") or val.startswith("rk_live_") or val.startswith("sk_test_"):
            return "stripe_key"
        elif val.startswith("AKIA"):
            return "aws_access_key"
        elif "ey" in val and val.count(".") == 2:
            return "jwt_token"
        return "api_key_vendor"
    return "general"


def process_dataset(filepath: Path, set_label: str) -> list[dict]:
    if not filepath.exists():
        print(f"[WARN] File not found: {filepath}")
        return []

    with open(filepath, "r", encoding="utf-8") as f:
        records = [json.loads(line) for line in f if line.strip()]

    dataset_entities = []

    for r_idx, r in enumerate(records):
        # Lewati kontrol negatif jika tidak memiliki entitas emas
        pid = r.get("id") or f"{set_label}_{r_idx+1}"
        text = r.get("text", "")
        golds = r.get("gold") or r.get("entities") or []

        # Jalankan sanitasi backend
        resp = api.sanitize_prompt(api.PromptRequest(text=text))
        masked_text = resp.masked_text
        extracted = resp.extracted_entities

        for e_idx, g in enumerate(golds):
            t = g.get("entity_type") or g.get("type")
            if t not in TARGET_STRUCTURED_TYPES:
                continue

            val = g.get("value")
            start = g.get("start")
            end = g.get("end")

            if not val and start is not None and end is not None:
                val = text[start:end]

            if not val:
                continue

            cat_format = get_format_category(r, g, set_label)

            # Cek apakah terdeteksi oleh recognizer tipenya
            # Tipe cocok dan overlap rentang karakter
            detected_as_same_type = any(
                p.entity_type == t and (
                    (start is not None and end is not None and max(p.start, start) < min(p.end, end))
                    or (val in text[p.start:p.end] or text[p.start:p.end] in val)
                )
                for p in extracted
            )

            # Cek apakah terdeteksi oleh tipe lain (misal NIK terdeteksi sebagai CREDIT_CARD)
            detected_as_other_type = None
            for p in extracted:
                if p.entity_type != t and (
                    (start is not None and end is not None and max(p.start, start) < min(p.end, end))
                    or (val in text[p.start:p.end] or text[p.start:p.end] in val)
                ):
                    detected_as_other_type = p.entity_type
                    break

            # Cek kebocoran: apakah nilai string penuh muncul di masked_text
            leaked_full = val in masked_text

            # Cek kebocoran parsial: substring >= 8 karakter atau >= 50% panjang nilai
            val_strip = val.strip()
            leaked_partial = False
            threshold = max(8, len(val_strip) // 2)
            if len(val_strip) >= 8:
                for s_i in range(len(val_strip) - threshold + 1):
                    sub = val_strip[s_i : s_i + threshold]
                    # Abaikan awalan umum non-sensitif
                    if sub in {"+628", "0812", "0813", "0821", "0852", "0878", "0896", "0857"}:
                        continue
                    if sub in masked_text:
                        leaked_partial = True
                        break

            keterangan = "Normal"
            if detected_as_same_type and not leaked_full:
                keterangan = "Terdeteksi dan Terlindungi"
            elif detected_as_other_type and not leaked_full:
                keterangan = f"Terlindung Silang (Sebagai {detected_as_other_type})"
            elif not detected_as_same_type and not leaked_full:
                keterangan = "Terlindung (Aturan / Pengganti Lain)"
            elif leaked_full:
                keterangan = "Bocor Penuh ke Teks Masking"

            ent_record = {
                "set": set_label,
                "id_prompt": str(pid),
                "tipe": t,
                "kategori_format": cat_format,
                "nilai_tersamar": mask_secret(val),
                "panjang_nilai": len(val),
                "terdeteksi": detected_as_same_type,
                "tipe_terdeteksi": t if detected_as_same_type else detected_as_other_type,
                "bocor": leaked_full,
                "bocor_parsial": leaked_partial,
                "keterangan": keterangan,
            }
            dataset_entities.append(ent_record)

    return dataset_entities


def main():
    print("=" * 80)
    print("MEMBANGKITKAN reports/structured_per_entity.json...")
    print("=" * 80)

    datasets_to_process = [
        # 1. Himpunan Independen
        (ROOT / "eval/ner_diagnosis/artifacts/format_variation_test_v3.jsonl", "format_variation_v3"),
        (ROOT / "eval/ner_diagnosis/artifacts/fresh_secrets_frozen_dataset.jsonl", "fresh_secrets"),
        # 2. Himpunan Terpakai / Eksplorasi
        (ROOT / "eval/ner_diagnosis/artifacts/secrets_eval_300.jsonl", "secrets_eval_300"),
        (ROOT / "eval/ner_diagnosis/artifacts/format_variation_test_v2.jsonl", "format_variation_v2"),
        (ROOT / "eval/ner_diagnosis/artifacts/format_variation_test.jsonl", "format_variation_v1"),
        (ROOT / "eval/ner_diagnosis/artifacts/npwp_frozen_dataset.jsonl", "npwp_frozen"),
    ]

    all_entities = []
    summary_by_set = {}

    for path, label in datasets_to_process:
        print(f"Memproses {label} ({path.name})...")
        ents = process_dataset(path, label)
        all_entities.extend(ents)

        # Hitung statistik per set
        tot = len(ents)
        detected = sum(1 for e in ents if e["terdeteksi"])
        leaked = sum(1 for e in ents if e["bocor"])
        fn = tot - detected

        type_counts = Counter(e["tipe"] for e in ents)
        type_leaks = Counter(e["tipe"] for e in ents if e["bocor"])
        type_fn = Counter(e["tipe"] for e in ents if not e["terdeteksi"])

        summary_by_set[label] = {
            "total_entities": tot,
            "detected": detected,
            "fn": fn,
            "recall_pct": round(detected / tot * 100, 2) if tot > 0 else 0.0,
            "leaked": leaked,
            "leakage_pct": round(leaked / tot * 100, 2) if tot > 0 else 0.0,
            "per_type_total": dict(type_counts),
            "per_type_leaked": dict(type_leaks),
            "per_type_fn": dict(type_fn),
        }
        print(f"  -> Total: {tot}, Terdeteksi: {detected}, FN: {fn}, Bocor: {leaked}")
        for t in sorted(type_counts.keys()):
            print(f"     * {t:15s}: N={type_counts[t]}, Bocor={type_leaks[t]}, FN={type_fn[t]}")

    out_file = ROOT / "reports/structured_per_entity.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(all_entities, f, indent=2, ensure_ascii=False)

    print(f"\n[SUKSES] {len(all_entities)} entitas tersimpan di {out_file}")

    # Tampilkan verifikasi selisih v3
    v3_ents = [e for e in all_entities if e["set"] == "format_variation_v3"]
    print("\n--- Ringkasan format_variation_v3 (Bukti Berkas Mentah) ---")
    v3_types = Counter(e["tipe"] for e in v3_ents)
    v3_leaks = Counter(e["tipe"] for e in v3_ents if e["bocor"])
    v3_fns = Counter(e["tipe"] for e in v3_ents if not e["terdeteksi"])
    print(f"Distribusi Tipe Emas Aktual: {dict(v3_types)}")
    print(f"Kebocoran Aktual (Penuh):   {dict(v3_leaks)} (Total = {sum(v3_leaks.values())})")
    print(f"False Negative (Tak Deteksi): {dict(v3_fns)} (Total = {sum(v3_fns.values())})")

    # Verifikasi seluruh kebocoran adalah spelled_numbers
    leaked_v3 = [e for e in v3_ents if e["bocor"]]
    leaked_cats = Counter(e["kategori_format"] for e in leaked_v3)
    print(f"Kategori dari {len(leaked_v3)} Entitas Bocor di v3: {dict(leaked_cats)}")
    assert sum(leaked_cats.values()) == leaked_cats.get("spelled_numbers", 0), "Ada kebocoran di luar spelled_numbers!"
    print("Verifikasi: 100% kebocoran di v3 adalah spelled_numbers!")


if __name__ == "__main__":
    main()
