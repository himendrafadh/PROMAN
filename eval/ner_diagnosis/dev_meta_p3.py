"""DEV-META-P3: Additional DEV evaluation set for Proposal 3 (token-level PER probability recovery).
Seed = 20261103 (different from DEV=42, TEST-1=20261101, TEST-2=20270214).
Templates verified not used in DEV, TEST-1, or TEST-2.
Monitors recovery of misclassified PERSON names and monitors FP on capitalized brands/organizations.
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

import torch
torch.set_num_threads(2)
import numpy as np
from faker import Faker

import main as api
from person_dev_experiments import post
from person_metrics import evaluate
import person_postprocessing as pp
from check_p2_logic import experimental_postprocess
from sweep_p3 import get_org_loc_and_per_probs

# Ensure P2 postprocessing is active
pp.postprocess_person_results = experimental_postprocess

SEED = 20261103
fake = Faker("id_ID")
Faker.seed(SEED)
rng = random.Random(SEED)

def canon(t: str) -> str:
    return " ".join(re.sub(r"\{[^}]*\}", "{}", t).casefold().split())

P3_TEMPLATES = [
    # 1. Names prone to ORG/LOC misclassification (prepositions / organizational contexts)
    ("p3_pos_01", "Kami menjadwalkan kunjungan kerja bersama {name} ke kantor perwakilan.", "pos"),
    ("p3_pos_02", "Penyusunan anggaran diserahkan sepenuhnya kepada {name} bulan ini.", "pos"),
    ("p3_pos_03", "Tiket penerbangan untuk {name} sudah dipesan melalui bagian operasional.", "pos"),
    ("p3_pos_04", "Laporan audit internal disusun oleh tim pimpinan {name} kemarin.", "pos"),
    ("p3_pos_05", "Pertemuan penting antara pimpinan dan {name} berlangsung lancar.", "pos"),
    ("p3_pos_06", "Surat kuasa khusus telah diberikan kepada {name} untuk negosiasi kontrak.", "pos"),
    ("p3_pos_07", "Daftar inventaris aset diserahkan langsung oleh {name} kepada auditor.", "pos"),
    ("p3_pos_08", "Pemberitahuan perubahan struktur organisasi disampaikan oleh {name} kemarin.", "pos"),
    # 2. Hard Negatives: Capitalized organizations, brands, and places in identical contexts
    ("p3_hn_01", "Kami menjadwalkan kunjungan kerja bersama {brand} ke kantor perwakilan.", "hn"),
    ("p3_hn_02", "Penyusunan anggaran diserahkan sepenuhnya kepada {brand} bulan ini.", "hn"),
    ("p3_hn_03", "Tiket penerbangan untuk {brand} sudah dipesan melalui bagian operasional.", "hn"),
    ("p3_hn_04", "Laporan audit internal disusun oleh tim pimpinan {brand} kemarin.", "hn"),
    ("p3_hn_05", "Pertemuan penting antara pimpinan dan {brand} berlangsung lancar.", "hn"),
    ("p3_hn_06", "Surat kuasa khusus telah diberikan kepada {brand} untuk negosiasi kontrak.", "hn"),
    ("p3_hn_07", "Daftar inventaris aset diserahkan langsung oleh {brand} kepada auditor.", "hn"),
    ("p3_hn_08", "Pemberitahuan perubahan struktur organisasi disampaikan oleh {brand} kemarin.", "hn"),
    # 3. Unambiguous controls
    ("p3_ctrl_01", "Bagaimana prosedur permohonan izin cuti tahunan bagi pegawai baru?", "ctrl"),
    ("p3_ctrl_02", "Di mana dokumen pedoman operasional standar dapat diunduh sekarang?", "ctrl"),
]

BRANDS = [
    "Google Indonesia", "Bank Mandiri", "Garuda Indonesia", "PT Telkom Indonesia",
    "Shopee Indonesia", "Tokopedia", "Astra International", "BCA Finance",
    "Universitas Indonesia", "Institut Teknologi Bandung", "Pertamina Lubricants",
    "Indosat Ooredoo", "Unilever Indonesia", "Bank Rakyat Indonesia"
]

def generate_dev_meta_p3(n_prompts=100):
    manifest_t1 = json.loads((ART / "synth_test_manifest.json").read_text(encoding="utf-8"))
    manifest_t2 = json.loads((ART / "synth_test2_manifest.json").read_text(encoding="utf-8"))
    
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
    
    new_templates = [canon(t[1]) for t in P3_TEMPLATES]
    collisions = [t for t in new_templates if t in existing]
    assert not collisions, f"Collisions found: {collisions}"
    print("DEV-META-P3 templates verified 100% collision-free with DEV, TEST-1, and TEST-2!")

    records = []
    pid = 0
    while len(records) < n_prompts:
        tpl_id, template, kind = rng.choice(P3_TEMPLATES)
        if kind == "pos":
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
                "kind": "pos",
                "template_id": tpl_id,
            })
        elif kind == "hn":
            brand = rng.choice(BRANDS)
            text = template.format(brand=brand)
            records.append({
                "id": pid,
                "text": text,
                "gold_person": [],
                "control": True,
                "control_subtype": "non_person_entity",
                "kind": "hn",
                "template_id": tpl_id,
            })
        else:
            records.append({
                "id": pid,
                "text": template,
                "gold_person": [],
                "control": True,
                "control_subtype": "safe_generic",
                "kind": "ctrl",
                "template_id": tpl_id,
            })
        pid += 1
    return records

def main():
    records = generate_dev_meta_p3(100)
    print(f"Generated {len(records)} DEV-META-P3 records (pos, hard-negative brands, controls).")
    
    out_path = ART / "dev_meta_p3.jsonl"
    out_path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8")
    
    # Run model inference to get raw outputs and org/loc candidates
    print("Running model inference on DEV-META-P3...")
    raw_records = []
    cands_list = []
    for r in records:
        raw = api.analyzer.analyze(text=r["text"], entities=api.ENTITY_TYPES, language=api.LANGUAGE, score_threshold=0.0)
        cands = get_org_loc_and_per_probs(r["text"])
        raw_records.append(dict(r, raw_all=[
            dict(entity_type=res.entity_type, start=res.start, end=res.end, score=float(res.score))
            for res in raw
        ]))
        cands_list.append(cands)
        
    config = dict(legacy=False, threshold=0.50, merge_adjacent=True, filter_lexical_mentions=True)
    
    # 1. Baseline: P2 only (no recovery)
    preds_p2_only = post(raw_records, config, api)
    m_p2_only = evaluate(preds_p2_only)
    
    # 2. P2 + P3 (with recovery threshold = 0.14)
    THRESHOLD_P3 = 0.14
    recovered_records = []
    for r, cands in zip(raw_records, cands_list):
        raw = list(r["raw_all"])
        for c in cands:
            if c["max_per_prob"] >= THRESHOLD_P3:
                raw.append({
                    "entity_type": "PERSON",
                    "start": c["start"],
                    "end": c["end"],
                    "score": max(c["max_per_prob"], 0.50),
                })
        recovered_records.append(dict(r, raw_all=raw))
        
    preds_p2_p3 = post(recovered_records, config, api)
    m_p2_p3 = evaluate(preds_p2_p3)
    
    # Count FP on Hard Negatives (brands)
    hn_records_p2 = [r for r in preds_p2_only if r.get("kind") == "hn"]
    hn_records_p3 = [r for r in preds_p2_p3 if r.get("kind") == "hn"]
    hn_fp_p2 = sum(bool([p for p in r["pred_all"] if p["entity_type"] == "PERSON"]) for r in hn_records_p2)
    hn_fp_p3 = sum(bool([p for p in r["pred_all"] if p["entity_type"] == "PERSON"]) for r in hn_records_p3)
    
    print("\n================== DEV-META-P3 RESULTS ==================")
    print(f"P2 ONLY (No P3 recovery):")
    print(f"  Strict:   P={m_p2_only['strict']['precision']:.4f}, R={m_p2_only['strict']['recall']:.4f}, F1={m_p2_only['strict']['f1']:.4f}")
    print(f"  Partial:  P={m_p2_only['partial']['precision']:.4f}, R={m_p2_only['partial']['recall']:.4f}, F1={m_p2_only['partial']['f1']:.4f}")
    print(f"  Leakage:  {m_p2_only['fragment_leakage']['leaked']}/{m_p2_only['fragment_leakage']['total']} ({m_p2_only['fragment_leakage']['rate']:.4f})")
    print(f"  HN FP:    {hn_fp_p2}/{len(hn_records_p2)} ({hn_fp_p2/len(hn_records_p2):.4f})")
    
    print(f"\nP2 + P3 (Recovery thr={THRESHOLD_P3}):")
    print(f"  Strict:   P={m_p2_p3['strict']['precision']:.4f}, R={m_p2_p3['strict']['recall']:.4f}, F1={m_p2_p3['strict']['f1']:.4f}")
    print(f"  Partial:  P={m_p2_p3['partial']['precision']:.4f}, R={m_p2_p3['partial']['recall']:.4f}, F1={m_p2_p3['partial']['f1']:.4f}")
    print(f"  Leakage:  {m_p2_p3['fragment_leakage']['leaked']}/{m_p2_p3['fragment_leakage']['total']} ({m_p2_p3['fragment_leakage']['rate']:.4f})")
    print(f"  HN FP:    {hn_fp_p3}/{len(hn_records_p3)} ({hn_fp_p3/len(hn_records_p3):.4f})")
    print("=========================================================")
    
    summary = {
        "dataset": "DEV-META-P3",
        "seed": SEED,
        "n_records": len(records),
        "recovery_threshold": THRESHOLD_P3,
        "p2_only": m_p2_only,
        "p2_p3": m_p2_p3,
        "hn_fp_p2": hn_fp_p2,
        "hn_fp_p3": hn_fp_p3,
        "n_hn": len(hn_records_p2),
        "strict_f1_delta": float(m_p2_p3["strict"]["f1"] - m_p2_only["strict"]["f1"]),
        "partial_f1_delta": float(m_p2_p3["partial"]["f1"] - m_p2_only["partial"]["f1"]),
        "leakage_delta": int(m_p2_p3["fragment_leakage"]["leaked"] - m_p2_only["fragment_leakage"]["leaked"]),
    }
    (ART / "dev_meta_p3_results.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print("Results saved to dev_meta_p3_results.json")

if __name__ == "__main__":
    main()
