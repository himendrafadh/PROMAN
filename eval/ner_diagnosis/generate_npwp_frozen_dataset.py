"""Generator and freezer for new NPWP evaluation dataset (Butir 6).
Generates >=30 prompts per NPWP format with gold annotations:
1. npwp_15_dot_dash (30 prompts): 99.999.999.9-999.999
2. npwp_15_spaces (30 prompts): 99 999 999 9 999 000
3. npwp_15_dots_hyphens (30 prompts): 99.999.999.9.999.000 / 99-999-999-9-999-000
4. npwp_16_spaces (30 prompts): 9999 9999 9999 9999
5. npwp_16_dots (30 prompts): 9999.9999.9999.9999
6. npwp_16_hyphens (30 prompts): 9999-9999-9999-9999
7. collision_controls (30 prompts): prompts with Phone and NIK alongside NPWP or standalone,
   strictly asserting NO entity type collisions (NPWP != NIK, NPWP != PHONE).

Total: 210 prompts.
Saves to eval/ner_diagnosis/artifacts/npwp_frozen_dataset.jsonl and npwp_manifest.json.
"""
from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "eval/ner_diagnosis/artifacts"

SEED = 20261105

PERSON_NAMES = [
    "Dedi Prasetyo", "Dewi Sartika", "Rendra Gunawan", "Ahmad Fauzi",
    "Sri Wahyuni", "Eko Supriyanto", "Lestari Anggraini", "Bambang Pamungkas",
    "Siti Rahmawati", "Bayu Wicaksono", "Tri Susanto", "Rini Astuti",
    "Agus Budiman", "Indah Permatasari", "Hadi Kusuma", "Nurul Hidayah",
    "Budi Santoso", "Siti Aminah", "Hendra Kusuma", "Joko Widodo"
]

CITIES = ["Jakarta", "Surabaya", "Bandung", "Medan", "Semarang", "Yogyakarta", "Makassar", "Denpasar"]


def gen_digits(n: int, rng: random.Random) -> str:
    return "".join(rng.choice("0123456789") for _ in range(n))


def build_npwp_dataset() -> list[dict]:
    rng = random.Random(SEED)
    records = []
    pid = 0

    # 1. npwp_15_dot_dash (30)
    for i in range(30):
        pid += 1
        d = [gen_digits(2, rng), gen_digits(3, rng), gen_digits(3, rng), gen_digits(1, rng), gen_digits(3, rng), gen_digits(3, rng)]
        npwp_val = f"{d[0]}.{d[1]}.{d[2]}.{d[3]}-{d[4]}.{d[5]}"
        pname = rng.choice(PERSON_NAMES)
        city = rng.choice(CITIES)
        prefix = f"Nomor Pokok Wajib Pajak milik {pname} dari {city} adalah "
        suffix = " yang telah diverifikasi oleh KPP Pratama setempat."
        text = f"{prefix}{npwp_val}{suffix}"
        
        gold = [
            {"entity_type": "PERSON", "start": text.index(pname), "end": text.index(pname) + len(pname), "value": pname},
            {"entity_type": "ID_NPWP", "start": len(prefix), "end": len(prefix) + len(npwp_val), "value": npwp_val},
        ]
        records.append({
            "id": f"npwp_bench_{pid:03d}",
            "category": "npwp_15_dot_dash",
            "format": "15-digit dot-dash",
            "text": text,
            "gold": gold,
            "char_len": len(text),
        })

    # 2. npwp_15_spaces (30)
    for i in range(30):
        pid += 1
        d = [gen_digits(2, rng), gen_digits(3, rng), gen_digits(3, rng), gen_digits(1, rng), gen_digits(3, rng), gen_digits(3, rng)]
        npwp_val = f"{d[0]} {d[1]} {d[2]} {d[3]} {d[4]} {d[5]}"
        pname = rng.choice(PERSON_NAMES)
        prefix = f"Tolong cetak faktur pajak atas nama {pname} dengan NPWP "
        suffix = " untuk pengajuan laporan SPT masa tahunan."
        text = f"{prefix}{npwp_val}{suffix}"
        
        gold = [
            {"entity_type": "PERSON", "start": text.index(pname), "end": text.index(pname) + len(pname), "value": pname},
            {"entity_type": "ID_NPWP", "start": len(prefix), "end": len(prefix) + len(npwp_val), "value": npwp_val},
        ]
        records.append({
            "id": f"npwp_bench_{pid:03d}",
            "category": "npwp_15_spaces",
            "format": "15-digit space-separated",
            "text": text,
            "gold": gold,
            "char_len": len(text),
        })

    # 3. npwp_15_dots_hyphens (30)
    for i in range(30):
        pid += 1
        d = [gen_digits(2, rng), gen_digits(3, rng), gen_digits(3, rng), gen_digits(1, rng), gen_digits(3, rng), gen_digits(3, rng)]
        sep = "." if i % 2 == 0 else "-"
        npwp_val = sep.join(d)
        pname = rng.choice(PERSON_NAMES)
        prefix = f"Konfirmasi data wajib pajak {pname} nomor pokok wajib pajak: "
        suffix = " di sistem perpajakan terpadu nasional."
        text = f"{prefix}{npwp_val}{suffix}"
        
        gold = [
            {"entity_type": "PERSON", "start": text.index(pname), "end": text.index(pname) + len(pname), "value": pname},
            {"entity_type": "ID_NPWP", "start": len(prefix), "end": len(prefix) + len(npwp_val), "value": npwp_val},
        ]
        records.append({
            "id": f"npwp_bench_{pid:03d}",
            "category": "npwp_15_dots_hyphens",
            "format": f"15-digit {sep}-separated",
            "text": text,
            "gold": gold,
            "char_len": len(text),
        })

    # 4. npwp_16_spaces (30)
    for i in range(30):
        pid += 1
        d = [gen_digits(4, rng) for _ in range(4)]
        npwp_val = f"{d[0]} {d[1]} {d[2]} {d[3]}"
        pname = rng.choice(PERSON_NAMES)
        prefix = f"Data master pajak perusahaan mencantumkan NPWP 16 digit format baru "
        suffix = f" untuk penanggung jawab {pname}."
        text = f"{prefix}{npwp_val}{suffix}"
        
        gold = [
            {"entity_type": "ID_NPWP", "start": len(prefix), "end": len(prefix) + len(npwp_val), "value": npwp_val},
            {"entity_type": "PERSON", "start": text.index(pname), "end": text.index(pname) + len(pname), "value": pname},
        ]
        records.append({
            "id": f"npwp_bench_{pid:03d}",
            "category": "npwp_16_spaces",
            "format": "16-digit space-separated",
            "text": text,
            "gold": gold,
            "char_len": len(text),
        })

    # 5. npwp_16_dots (30)
    for i in range(30):
        pid += 1
        d = [gen_digits(4, rng) for _ in range(4)]
        npwp_val = f"{d[0]}.{d[1]}.{d[2]}.{d[3]}"
        pname = rng.choice(PERSON_NAMES)
        prefix = f"Verifikasi registrasi SPT wajib pajak {pname} nomor NPWP "
        suffix = " telah disetujui kantor pajak DJP."
        text = f"{prefix}{npwp_val}{suffix}"
        
        gold = [
            {"entity_type": "PERSON", "start": text.index(pname), "end": text.index(pname) + len(pname), "value": pname},
            {"entity_type": "ID_NPWP", "start": len(prefix), "end": len(prefix) + len(npwp_val), "value": npwp_val},
        ]
        records.append({
            "id": f"npwp_bench_{pid:03d}",
            "category": "npwp_16_dots",
            "format": "16-digit dot-separated",
            "text": text,
            "gold": gold,
            "char_len": len(text),
        })

    # 6. npwp_16_hyphens (30)
    for i in range(30):
        pid += 1
        d = [gen_digits(4, rng) for _ in range(4)]
        npwp_val = f"{d[0]}-{d[1]}-{d[2]}-{d[3]}"
        pname = rng.choice(PERSON_NAMES)
        prefix = f"Harap periksa validitas potongan pajak {pname} dengan NPWP "
        suffix = " sesuai bukti potong PPh 21."
        text = f"{prefix}{npwp_val}{suffix}"
        
        gold = [
            {"entity_type": "PERSON", "start": text.index(pname), "end": text.index(pname) + len(pname), "value": pname},
            {"entity_type": "ID_NPWP", "start": len(prefix), "end": len(prefix) + len(npwp_val), "value": npwp_val},
        ]
        records.append({
            "id": f"npwp_bench_{pid:03d}",
            "category": "npwp_16_hyphens",
            "format": "16-digit hyphen-separated",
            "text": text,
            "gold": gold,
            "char_len": len(text),
        })

    # 7. collision_controls (30) - Disambiguation against NIK and PHONE
    for i in range(30):
        pid += 1
        pname = rng.choice(PERSON_NAMES)
        phone_val = f"08{rng.choice(['12', '13', '21', '52', '77', '89'])}{gen_digits(8, rng)}"
        nik_val = f"3171{gen_digits(12, rng)}"
        d = [gen_digits(2, rng), gen_digits(3, rng), gen_digits(3, rng), gen_digits(1, rng), gen_digits(3, rng), gen_digits(3, rng)]
        npwp_val = f"{d[0]}.{d[1]}.{d[2]}.{d[3]}-{d[4]}.{d[5]}"
        
        if i % 3 == 0:
            # All three present: NIK, NPWP, Phone
            text = (
                f"Data nasabah {pname}: NIK KTP {nik_val}, nomor kontak HP {phone_val}, "
                f"dan NPWP pajak {npwp_val} wajib disinkronkan ke sistem perbankan."
            )
            gold = [
                {"entity_type": "PERSON", "start": text.index(pname), "end": text.index(pname) + len(pname), "value": pname},
                {"entity_type": "ID_NIK", "start": text.index(nik_val), "end": text.index(nik_val) + len(nik_val), "value": nik_val},
                {"entity_type": "ID_PHONE", "start": text.index(phone_val), "end": text.index(phone_val) + len(phone_val), "value": phone_val},
                {"entity_type": "ID_NPWP", "start": text.index(npwp_val), "end": text.index(npwp_val) + len(npwp_val), "value": npwp_val},
            ]
        elif i % 3 == 1:
            # Standalone NIK without NPWP
            text = f"Verifikasi nomor induk kependudukan KTP atas nama {pname} adalah {nik_val} tanpa dokumen pajak."
            gold = [
                {"entity_type": "PERSON", "start": text.index(pname), "end": text.index(pname) + len(pname), "value": pname},
                {"entity_type": "ID_NIK", "start": text.index(nik_val), "end": text.index(nik_val) + len(nik_val), "value": nik_val},
            ]
        else:
            # Standalone Phone without NPWP
            text = f"Nomor telepon WhatsApp milik {pname} yang bisa dihubungi adalah {phone_val} pada jam kerja."
            gold = [
                {"entity_type": "PERSON", "start": text.index(pname), "end": text.index(pname) + len(pname), "value": pname},
                {"entity_type": "ID_PHONE", "start": text.index(phone_val), "end": text.index(phone_val) + len(phone_val), "value": phone_val},
            ]

        records.append({
            "id": f"npwp_bench_{pid:03d}",
            "category": "collision_controls",
            "format": "Disambiguation NIK/PHONE/NPWP",
            "text": text,
            "gold": gold,
            "char_len": len(text),
        })

    return records


def main():
    records = build_npwp_dataset()
    assert len(records) == 210, f"Expected 210 records, got {len(records)}"

    out_jsonl = ART / "npwp_frozen_dataset.jsonl"
    with open(out_jsonl, "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    sha256 = hashlib.sha256(out_jsonl.read_bytes()).hexdigest()

    manifest = {
        "dataset_name": "NPWP_EVAL_FROZEN_210",
        "description": "Evaluation dataset for separated NPWP formats (15-digit and 16-digit) and anti-collision checks",
        "seed": SEED,
        "total_prompts": len(records),
        "categories_count": 7,
        "prompts_per_category": 30,
        "sha256": sha256,
        "file": str(out_jsonl.name),
    }

    out_manifest = ART / "npwp_manifest.json"
    with open(out_manifest, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)

    print(f"Generated {len(records)} NPWP prompts.")
    print(f"Dataset SHA256: {sha256}")
    print(f"Manifest saved to: {out_manifest}")


if __name__ == "__main__":
    main()
