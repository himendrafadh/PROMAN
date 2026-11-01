"""DEV-META-P2: Additional DEV evaluation set for Proposal 2 (span boundary cleanliness).
Seed = 20261102 (different from DEV=42, TEST-1=20261101, TEST-2=20270214).
Templates verified not used in DEV, TEST-1, or TEST-2.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import random
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]
ART = ROOT / "eval/ner_diagnosis/artifacts"

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

from faker import Faker
import main as api
from person_dev_experiments import post
from person_metrics import evaluate
import person_postprocessing as pp
from check_p2_logic import experimental_postprocess

SEED = 20261102
fake = Faker("id_ID")
Faker.seed(SEED)
rng = random.Random(SEED)

def canon(t: str) -> str:
    return " ".join(re.sub(r"\{[^}]*\}", "{}", t).casefold().split())

P2_TEMPLATES = [
    # 1. Names with honorifics
    ("p2_h", "H. {name} telah menghadiri pertemuan tersebut.", True),
    ("p2_hj", "Konfirmasi kehadiran dari Hj. {name} sudah diterima panitia.", True),
    ("p2_kak", "Silakan kirimkan berkas ke Kak {name} di bagian registrasi.", True),
    ("p2_mr", "Jadwal temu dengan Mr. {name} diatur jam sepuluh pagi.", True),
    ("p2_mrs", "Surat undangan untuk Mrs. {name} telah dikirimkan kemarin.", True),
    ("p2_yth", "Sampaikan laporan ini kepada Yth. {name} sekarang juga.", True),
    ("p2_sdr", "Formulir pendaftaran atas nama Sdr. {name} sedang diproses.", True),
    ("p2_dr", "Konsultasi teknis bersama Dr. {name} akan dimulai siang ini.", True),
    ("p2_prof", "Materi pelatihan dipersiapkan oleh Prof. {name} untuk kelas besok.", True),
    # 2. Standalone titles / pronouns (negative controls, should NOT detect PERSON)
    ("p2_ctrl_yth", "Surat pengantar ini ditujukan kepada Yth. di tempat.", False),
    ("p2_ctrl_sdr", "Pemberitahuan resmi telah dikirimkan kepada Sdr. di kantor cabang.", False),
    ("p2_ctrl_dr", "Silakan langsung berkonsultasi dengan Dr. spesialis yang bertugas.", False),
    ("p2_ctrl_prof", "Pihak universitas menyambut kedatangan Prof. tamu di auditorium.", False),
    ("p2_ctrl_gw", "gw mau tanya jadwal kegiatan minggu depan seperti apa ya?", False),
    ("p2_ctrl_lu", "lu udah tau belum soal pengumuman kelulusan kemarin?", False),
    # 3. Common-word surnames (should NOT be trimmed)
    ("p2_surname_putri", "Laporan pertanggungjawaban diserahkan oleh {name} selaku bendahara.", True),
    ("p2_surname_raja", "Rapat koordinasi dipimpin oleh {name} selaku penanggung jawab.", True),
    ("p2_surname_bulan", "Pemberian penghargaan kepada {name} atas prestasinya minggu lalu.", True),
    ("p2_surname_sari", "Dokumen kerja sama ditandatangani oleh {name} hari ini.", True),
    ("p2_surname_dewi", "Pihak penyelenggara menghubungi {name} untuk verifikasi data.", True),
]

def generate_dev_meta_p2(n_prompts=100):
    # Verify template exclusivity
    manifest_t1 = json.loads((ART / "synth_test_manifest.json").read_text(encoding="utf-8"))
    manifest_t2 = json.loads((ART / "synth_test2_manifest.json").read_text(encoding="utf-8"))
    
    # DEV templates from synthetic_person_eval
    from synthetic_person_eval import (
        FORMAL_TEMPLATES, COLLOQUIAL_TEMPLATES, MIXED_TEMPLATES,
        COMMON_CONTROL_TEMPLATES, ENTITY_CONTROL_TEMPLATES, GENERIC_CONTROL_TEMPLATES, EXTRA_TEMPLATES
    )
    dev_templates = (
        FORMAL_TEMPLATES + COLLOQUIAL_TEMPLATES + MIXED_TEMPLATES +
        COMMON_CONTROL_TEMPLATES + ENTITY_CONTROL_TEMPLATES + GENERIC_CONTROL_TEMPLATES +
        list(EXTRA_TEMPLATES.values())
    )
    
    existing = (
        {canon(t) for t in dev_templates} |
        {canon(t) for t in manifest_t1["template_definitions"].values()} |
        {canon(t) for t in manifest_t2["template_definitions"].values()}
    )
    
    new_templates = [canon(t[1]) for t in P2_TEMPLATES]
    collisions = [t for t in new_templates if t in existing]
    assert not collisions, f"Collisions found: {collisions}"
    print("DEV-META-P2 templates verified 100% collision-free with DEV, TEST-1, and TEST-2!")

    records = []
    pid = 0
    while len(records) < n_prompts:
        tpl_id, template, has_name = rng.choice(P2_TEMPLATES)
        if has_name:
            if "surname" in tpl_id:
                surname = tpl_id.split("_")[-1].capitalize()
                first = fake.first_name()
                name = f"{first} {surname}"
            else:
                name = f"{fake.first_name()} {fake.last_name()}"
            text = template.format(name=name)
            start = text.index(name)
            end = start + len(name)
            gold = [{"entity_type": "PERSON", "start": start, "end": end, "value": name}]
            records.append({
                "id": pid,
                "text": text,
                "gold_person": gold,
                "control": False,
                "template_id": tpl_id,
            })
        else:
            records.append({
                "id": pid,
                "text": template,
                "gold_person": [],
                "control": True,
                "template_id": tpl_id,
            })
        pid += 1
    return records

def main():
    records = generate_dev_meta_p2(100)
    print(f"Generated {len(records)} DEV-META-P2 records.")
    
    # Save dataset
    out_path = ART / "dev_meta_p2.jsonl"
    out_path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8")
    
    # Evaluate with Baseline postprocessing (before P2)
    # Collect raw Presidio results
    print("Running model inference on DEV-META-P2...")
    raw_records = []
    for r in records:
        raw = api.analyzer.analyze(text=r["text"], entities=api.ENTITY_TYPES, language=api.LANGUAGE, score_threshold=0.0)
        raw_records.append(dict(r, raw_all=[
            dict(entity_type=res.entity_type, start=res.start, end=res.end, score=float(res.score))
            for res in raw
        ]))
        
    config_base = dict(legacy=False, threshold=0.50, merge_adjacent=True, filter_lexical_mentions=True)
    
    # Before P2
    preds_before = post(raw_records, config_base, api)
    m_before = evaluate(preds_before)
    
    # After P2
    pp.postprocess_person_results = experimental_postprocess
    preds_after = post(raw_records, config_base, api)
    m_after = evaluate(preds_after)
    
    print("\n================== DEV-META-P2 RESULTS ==================")
    print(f"BEFORE P2:")
    print(f"  Strict:  P={m_before['strict']['precision']:.4f}, R={m_before['strict']['recall']:.4f}, F1={m_before['strict']['f1']:.4f}")
    print(f"  Partial: P={m_before['partial']['precision']:.4f}, R={m_before['partial']['recall']:.4f}, F1={m_before['partial']['f1']:.4f}")
    print(f"  Leakage: {m_before['fragment_leakage']['leaked']}/{m_before['fragment_leakage']['total']} ({m_before['fragment_leakage']['rate']:.4f})")
    print(f"  K4:      {m_before['k4']['person']}/{m_before['k4']['control_total']} ({m_before['k4']['person_rate']:.4f})")
    
    print(f"\nAFTER P2:")
    print(f"  Strict:  P={m_after['strict']['precision']:.4f}, R={m_after['strict']['recall']:.4f}, F1={m_after['strict']['f1']:.4f}")
    print(f"  Partial: P={m_after['partial']['precision']:.4f}, R={m_after['partial']['recall']:.4f}, F1={m_after['partial']['f1']:.4f}")
    print(f"  Leakage: {m_after['fragment_leakage']['leaked']}/{m_after['fragment_leakage']['total']} ({m_after['fragment_leakage']['rate']:.4f})")
    print(f"  K4:      {m_after['k4']['person']}/{m_after['k4']['control_total']} ({m_after['k4']['person_rate']:.4f})")
    print("=========================================================")
    
    summary = {
        "dataset": "DEV-META-P2",
        "seed": SEED,
        "n_records": len(records),
        "before_p2": m_before,
        "after_p2": m_after,
        "strict_f1_delta": float(m_after["strict"]["f1"] - m_before["strict"]["f1"]),
        "partial_f1_delta": float(m_after["partial"]["f1"] - m_before["partial"]["f1"]),
        "leakage_delta": int(m_after["fragment_leakage"]["leaked"] - m_before["fragment_leakage"]["leaked"]),
        "k4_person_delta": int(m_after["k4"]["person"] - m_before["k4"]["person"]),
    }
    (ART / "dev_meta_p2_results.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print("Results saved to dev_meta_p2_results.json")

if __name__ == "__main__":
    main()
