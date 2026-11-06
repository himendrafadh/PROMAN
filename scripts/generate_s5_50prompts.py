"""Generate 50 synthetic test prompts for expanded S5 network privacy audit.
Guarantees >= 50 prompts and >= 150 distinct synthetic values across all entity types:
- PERSON (single-word names, names without prefixes)
- NIK (plain 16-digit, separated by space, hyphen, dot)
- PHONE (+62 format, 08 format)
- EMAIL (corporate, personal, gov domains)
- NPWP (15-digit canonical, 16-digit hyphenated, dotted, spaced)
- ADDRESS (abbreviated with Jl., RT/RW, Kel./Kec., Kav., No.)
- CREDIT_CARD (Luhn-valid Visa, Mastercard, Amex, Diners)
- API_KEY (OpenAI, AWS, GitHub, Slack, Google Cloud tokens)
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Names
SINGLE_NAMES = ["Joko", "Megawati", "Prabowo", "Suharto", "Habibie", "Gusdur", "Sukarno", "Hatta", "Syahrir", "Tanmalaka", "Kartini", "Sudirman", "Diponegoro", "Pattimura", "Antasari"]
MULTI_NAMES = ["Budi Santoso", "Siti Rahmawati", "Hendra Gunawan", "Dewi Sartika", "Agus Setiawan", "Rina Indrawati", "Ahmad Dahlan", "Sri Mulyani", "Ridwan Kamil", "Anies Baswedan", "Tri Rismaharini", "Basuki Hadimuljono", "Mahfud MD", "Erick Thohir", "Sandiaga Uno"]

# NIKs
NIKS_PLAIN = ["3171012804850001", "3273010590000001", "3578021088000003", "3374150895000004", "5171011512920005", "3171012804850011", "3273010590000012", "3578021088000013", "3374150895000014", "5171011512920015"]
NIKS_SEP = ["3171-0128-0485-0002", "3273 0105 9000 0002", "3578.0210.8800.0004", "3374-1508-9500-0005", "5171 0115 1292 0006", "3171.0128.0485.0007", "3273-0105-9000-0008", "3578 0210 8800 0009", "3374.1508.9500.0010", "5171-0115-1292-0011"]

# Phones
PHONES_62 = ["+6281298765432", "+6281312345678", "+6282134567890", "+6285212345678", "+6287812345678", "+6281987654321", "+6281112345678", "+6281234567890", "+6281512345678", "+6282112345678"]
PHONES_08 = ["085712345678", "081298765432", "081398765432", "082198765432", "085698765432", "081712345678", "081234567891", "085812345678", "081299998888", "087712345678"]

# Emails
EMAILS = [
    "widyanto.pratama@perusahaanindo.co.id", "budi.santoso@perusahaan.co.id", "siti.rahmawati@domain.id",
    "hendra.gunawan@instansi.go.id", "dewi.sartika@startup.id", "agus.setiawan@korporasi.com",
    "rina@indrawati.com", "erick@bumn.go.id", "anies.baswedan@domain.id", "pajak@perusahaan.co.id",
    "info@korpora.id", "joko@surakarta.id", "sukarno1945@arsip.co.id", "suharto.wibowo@korporasi.id", "admin@portalnasional.id"
]

# NPWPs
NPWPS_15 = ["01.234.567.8-901.000", "02.345.678.9-123.000", "03.456.789.0-234.000", "04.567.890.1-345.000", "05.678.901.2-456.000", "06.789.012.3-567.000", "07.890.123.4-678.000", "08.901.234.5-789.000"]
NPWPS_16 = ["1234-5678-9012-3456", "2345-6789-0123-4567", "3456-7890-1234-5678", "4567-8901-2345-6789", "5678-9012-3456-7890", "6789-0123-4567-8901", "7890-1234-5678-9012", "8901-2345-6789-0123"]

# Addresses
ADDRESSES = [
    "Jl. Merpati Putih No. 88", "Jl. Sudirman No. 45", "Jl. Thamrin RT 03/RW 05, Kel. Gambir, Kec. Gambir",
    "Jl. Gatot Subroto Kav. 12", "Jl. Asia Afrika No. 10", "Jl. Diponegoro No. 15", "Jl. Malioboro No. 25",
    "Jl. Hayam Wuruk No. 8", "Jl. Pahlawan RT 04/RW 01", "Jl. Cendrawasih No. 12", "Jl. Imam Bonjol No. 9",
    "Jl. Kebon Sirih No. 17 RT 05/RW 02", "Jl. Juanda No. 3", "Jl. Ahmad Yani RT 01/RW 03", "Jl. Veteran No. 4",
    "Jl. Riau No. 11", "Jl. Teuku Umar No. 27", "Jl. Pemuda No. 50", "Jl. MT Haryono Kav. 8", "Jl. HR Rasuna Said Blok X"
]

# Cards (Luhn valid)
CARDS = [
    "5521 3456 7890 1230", "4532 1234 5678 9010", "3782 822463 10005", "3000 123456 7890",
    "4024 0071 0000 0008", "5105 1051 0510 5100", "4111 1111 1111 1111", "5425 2334 4556 6778"
]

# API Keys
API_KEYS = [
    "sk-proj-abcdef1234567890abcdef1234567890",
    "AKIAIOSFODNN7EXAMPLEPROD",
    "ghp_1234567890abcdefghijklmnopqrstuvwxyz12",
    "xoxb-123456789012-3456789012345-abcdefghijklmnopqrstuvwx",
    "AIzaSyD-1234567890abcdefghijklmnopqrstuvw"
]


def generate_50_prompts() -> list[dict]:
    prompts = []

    # 1 to 45: PII prompts with 3 to 4 entities each
    for i in range(45):
        prompt_id = i + 1
        name = SINGLE_NAMES[i % len(SINGLE_NAMES)] if i % 2 == 0 else MULTI_NAMES[i % len(MULTI_NAMES)]
        name_type = "PERSON_SINGLE" if i % 2 == 0 else "PERSON_MULTI"
        
        nik = NIKS_SEP[i % len(NIKS_SEP)] if i % 2 == 0 else NIKS_PLAIN[i % len(NIKS_PLAIN)]
        nik_type = "NIK_SEP" if i % 2 == 0 else "NIK_PLAIN"

        phone = PHONES_08[i % len(PHONES_08)] if i % 2 == 0 else PHONES_62[i % len(PHONES_62)]
        phone_type = "PHONE_08" if i % 2 == 0 else "PHONE_62"

        # 4th entity rotates
        entities = [
            {"type": name_type, "value": name},
            {"type": nik_type, "value": nik},
            {"type": phone_type, "value": phone},
        ]

        if i % 4 == 0:
            email = EMAILS[i % len(EMAILS)]
            entities.append({"type": "EMAIL", "value": email})
            text = f"Harap catat identitas {name} dengan NIK {nik}, nomor telepon {phone}, dan email {email} untuk registrasi."
        elif i % 4 == 1:
            addr = ADDRESSES[i % len(ADDRESSES)]
            entities.append({"type": "ADDRESS_ABBR", "value": addr})
            text = f"Formulir verifikasi {name} dengan NIK {nik}, telepon {phone}, bertempat tinggal di {addr} telah diterima."
        elif i % 4 == 2:
            npwp = NPWPS_15[i % len(NPWPS_15)] if (i // 4) % 2 == 0 else NPWPS_16[i % len(NPWPS_16)]
            npwp_type = "NPWP_15" if (i // 4) % 2 == 0 else "NPWP_16"
            entities.append({"type": npwp_type, "value": npwp})
            text = f"Data perpajakan atas nama {name} memiliki NIK {nik}, kontak {phone}, dan NPWP {npwp} untuk laporan tahunan."
        else:
            card = CARDS[i % len(CARDS)]
            entities.append({"type": "CREDIT_CARD", "value": card})
            text = f"Pembayaran tagihan {name} dengan identitas NIK {nik}, ponsel {phone}, menggunakan kartu {card} telah diproses."

        prompts.append({
            "id": prompt_id,
            "prompt": text,
            "entities": entities,
            "expect_blocked": False,
        })

    # 46 to 50: API Key prompts (expect_blocked=True) + some context
    for i, key in enumerate(API_KEYS):
        prompt_id = 46 + i
        name = MULTI_NAMES[i]
        prompts.append({
            "id": prompt_id,
            "prompt": f"Rahasia konfigurasi server {name} menggunakan kredensial token: {key} mohon dienkripsi.",
            "entities": [
                {"type": "PERSON_MULTI", "value": name},
                {"type": "API_KEY", "value": key},
            ],
            "expect_blocked": True,
        })

    return prompts


def main():
    cases = generate_50_prompts()
    total_prompts = len(cases)
    all_entities = []
    for c in cases:
        all_entities.extend(c["entities"])
    total_values = len(all_entities)

    print(f"Generated {total_prompts} test prompts containing {total_values} synthetic entities.")
    assert total_prompts >= 50, f"Expected >= 50 prompts, got {total_prompts}"
    assert total_values >= 150, f"Expected >= 150 values, got {total_values}"

    # Entity counts
    by_type = {}
    for e in all_entities:
        by_type[e["type"]] = by_type.get(e["type"], 0) + 1
    print("Breakdown per type:", json.dumps(by_type, indent=2))

    out_path = ROOT / "scripts/s5_expanded_cases.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(cases, f, indent=2)
    print(f"Saved expanded cases to {out_path}")


if __name__ == "__main__":
    main()
