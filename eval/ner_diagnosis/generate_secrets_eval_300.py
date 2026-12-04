"""Generate frozen secrets evaluation dataset (B1).

Generates at least:
- 100 valid credit cards (Luhn valid, synthetic Visa/Mastercard/Amex/JCB)
- 100 valid API keys (sk-, ghp_, AKIA, Bearer, AIza, xoxb-)
- 100 negative controls (UUID, git commit SHA, 16-digit non-Luhn, low-entropy tokens, product codes)

Total: 300 test cases. Purely synthetic, deterministic seed.
"""
from __future__ import annotations

import hashlib
import json
import random
import re
import string
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ART_DIR = ROOT / "eval" / "ner_diagnosis" / "artifacts"

SEED = 20261104
random.seed(SEED)


def luhn_checksum(card_number: str) -> bool:
    digits = re.sub(r"[\s-]", "", card_number)
    if not digits.isdigit() or len(digits) < 13 or len(digits) > 19:
        return False
    checksum = 0
    reverse_digits = digits[::-1]
    for i, char in enumerate(reverse_digits):
        n = int(char)
        if i % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        checksum += n
    return checksum % 10 == 0


def generate_luhn_card(prefix: str, length: int) -> str:
    """Generate a Luhn-valid credit card number."""
    while True:
        num_body = prefix + "".join(random.choices(string.digits, k=length - len(prefix) - 1))
        # Compute check digit
        for check in range(10):
            candidate = num_body + str(check)
            if luhn_checksum(candidate):
                return candidate


def generate_non_luhn_16() -> str:
    """Generate a 16-digit number that strictly fails Luhn."""
    while True:
        cand = "".join(random.choices(string.digits, k=16))
        if not luhn_checksum(cand):
            return cand


def format_card(card: str, style: int) -> str:
    if len(card) == 16:
        if style % 3 == 0:
            return f"{card[:4]} {card[4:8]} {card[8:12]} {card[12:16]}"
        elif style % 3 == 1:
            return f"{card[:4]}-{card[4:8]}-{card[8:12]}-{card[12:16]}"
        else:
            return card
    elif len(card) == 15:
        if style % 2 == 0:
            return f"{card[:4]} {card[4:10]} {card[10:15]}"
        else:
            return card
    return card


def make_cc_prompts() -> list[dict]:
    prompts = []
    templates = [
        "Nomor kartu kredit saya adalah {card} untuk pembayaran tagihan bulanan.",
        "Silakan verifikasi nomor credit card {card} yang digunakan saat transaksi.",
        "Pembayaran dapat diproses melalui kartu kredit {card} atas nama nasabah.",
        "Tolong batalkan otorisasi pada credit card {card} karena pesanan dibatalkan.",
        "Nasabah mendaftarkan kartu debit {card} sebagai metode pembayaran utama.",
    ]
    # 40 Visa, 40 Mastercard, 10 Amex, 10 JCB = 100
    specs = [("4", 16)] * 40 + [("52", 16)] * 40 + [("37", 15)] * 10 + [("35", 16)] * 10
    assert len(specs) == 100

    for i, (prefix, length) in enumerate(specs):
        raw_card = generate_luhn_card(prefix, length)
        assert luhn_checksum(raw_card)
        card_formatted = format_card(raw_card, i)
        template = templates[i % len(templates)]
        text = template.format(card=card_formatted)

        start = text.index(card_formatted)
        end = start + len(card_formatted)
        gold = [
            {"entity_type": "CREDIT_CARD", "start": start, "end": end, "value": card_formatted}
        ]
        prompts.append({
            "id": f"sec_cc_{i+1:03d}",
            "group": "credit_card_valid",
            "text": text,
            "gold": gold,
            "secret_value": card_formatted,
            "char_len": len(text),
        })
    return prompts


def make_api_prompts() -> list[dict]:
    prompts = []
    templates = [
        "Gunakan API key {key} untuk mengakses endpoint autentikasi internal.",
        "Konfigurasi secret token authorization {key} pada file konfigurasi deployment.",
        "Harap jangan bagikan credential apikey {key} ke pihak luar.",
        "Integrasi backend memerlukan api token {key} agar request dapat diotorisasi.",
        "Token akses developer {key} telah digenerate untuk environment testing.",
    ]
    keys = []
    # 20 sk- (OpenAI / generic)
    for _ in range(20):
        chars = "".join(random.choices(string.ascii_letters + string.digits, k=32))
        keys.append(f"sk-{chars}")
    # 20 ghp_ (GitHub PAT)
    for _ in range(20):
        chars = "".join(random.choices(string.ascii_letters + string.digits, k=36))
        keys.append(f"ghp_{chars}")
    # 20 AKIA (AWS Access Key ID)
    for _ in range(20):
        chars = "".join(random.choices(string.ascii_uppercase + string.digits, k=16))
        keys.append(f"AKIA{chars}")
    # 20 Bearer tokens
    for _ in range(20):
        chars = "".join(random.choices(string.ascii_letters + string.digits + "_-", k=32))
        keys.append(f"Bearer {chars}")
    # 10 AIza (Google API Key)
    for _ in range(10):
        chars = "".join(random.choices(string.ascii_letters + string.digits + "_-", k=35))
        keys.append(f"AIza{chars}")
    # 10 xoxb (Slack bot token)
    for _ in range(10):
        p1 = "".join(random.choices(string.digits, k=12))
        p2 = "".join(random.choices(string.digits, k=12))
        p3 = "".join(random.choices(string.ascii_letters + string.digits, k=24))
        keys.append(f"xoxb-{p1}-{p2}-{p3}")

    assert len(keys) == 100

    for i, key in enumerate(keys):
        template = templates[i % len(templates)]
        text = template.format(key=key)

        start = text.index(key)
        end = start + len(key)
        gold = [
            {"entity_type": "API_KEY", "start": start, "end": end, "value": key}
        ]
        prompts.append({
            "id": f"sec_api_{i+1:03d}",
            "group": "api_key_valid",
            "text": text,
            "gold": gold,
            "secret_value": key,
            "char_len": len(text),
        })
    return prompts


def make_negative_prompts() -> list[dict]:
    prompts = []
    templates = [
        "Nomor referensi sistem tercatat dengan identitas {val} pada database.",
        "Log transaksi mencantumkan kode pelacakan {val} untuk penelusuran audit.",
        "Verifikasi status pengiriman paket dengan nomor registrasi {val}.",
        "Pengujian fungsional sistem menggunakan kode identifikasi {val}.",
        "Silakan periksa nomor tiket insiden {val} pada dashboard pemantauan.",
    ]
    negs = []
    # 20 UUID v4
    for _ in range(20):
        negs.append(("uuid", str(uuid.uuid4())))
    # 20 Git commit SHA (40 hex chars)
    for _ in range(20):
        sha = "".join(random.choices("0123456789abcdef", k=40))
        negs.append(("git_sha", sha))
    # 20 16-digit numbers failing Luhn
    for _ in range(20):
        raw = generate_non_luhn_16()
        formatted = f"{raw[:4]} {raw[4:8]} {raw[8:12]} {raw[12:16]}"
        negs.append(("non_luhn_16", formatted))
    # 20 Low-entropy repeat tokens
    low_entropies = [
        "AAAA-BBBB-CCCC-DDDD", "1111-2222-3333-4444", "XXXX-YYYY-ZZZZ-WWWW", "0000-0000-0000-0000",
        "ABCD-ABCD-ABCD-ABCD", "TEST-TEST-TEST-TEST", "DEMO-DEMO-DEMO-DEMO", "SAMPLE-TOKEN-XYZ-01",
        "FOOBAR-BAZQUX-CORGE", "DUMMY-VALUE-123-456", "ALPHA-BETA-GAMMA-01", "REPEAT-REPEAT-99999",
        "LOREM-IPSUM-DOLOR-1", "SIT-AMET-CONSECT-02", "NULL-VOID-BLANK-999", "MOCK-MOCK-MOCK-MOCK",
        "STATIC-ID-0001-9999", "TESTING-CODE-ABC-12", "NO-SECRET-HERE-2026", "FIXTURE-DATA-555-44"
    ]
    for token in low_entropies:
        negs.append(("low_entropy", token))
    # 20 Product / Invoice SKU codes
    for i in range(20):
        pcode = f"PRD-2026-{random.randint(10000, 99999)}"
        negs.append(("product_code", pcode))

    assert len(negs) == 100

    for i, (subgroup, val) in enumerate(negs):
        template = templates[i % len(templates)]
        text = template.format(val=val)
        prompts.append({
            "id": f"sec_neg_{i+1:03d}",
            "group": f"negative_{subgroup}",
            "text": text,
            "gold": [],  # Gold is empty: no secret should be detected
            "secret_value": None,
            "char_len": len(text),
        })
    return prompts


def main():
    print("Generating secrets evaluation dataset (B1)...")
    cc_prompts = make_cc_prompts()
    api_prompts = make_api_prompts()
    neg_prompts = make_negative_prompts()

    all_prompts = cc_prompts + api_prompts + neg_prompts
    assert len(all_prompts) == 300, f"Expected 300, got {len(all_prompts)}"

    out_file = ART_DIR / "secrets_eval_300.jsonl"
    with open(out_file, "w", encoding="utf-8") as f:
        for p in all_prompts:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")

    content_bytes = out_file.read_bytes()
    sha256 = hashlib.sha256(content_bytes).hexdigest()

    manifest = {
        "dataset_name": "secrets_eval_300",
        "file": "secrets_eval_300.jsonl",
        "sha256": sha256,
        "seed": SEED,
        "total_prompts": len(all_prompts),
        "groups": {
            "credit_card_valid": len(cc_prompts),
            "api_key_valid": len(api_prompts),
            "negatives_total": len(neg_prompts),
            "negatives_breakdown": {
                "uuid": 20,
                "git_sha": 20,
                "non_luhn_16": 20,
                "low_entropy": 20,
                "product_code": 20,
            }
        },
        "gold_entity_counts": {
            "CREDIT_CARD": len(cc_prompts),
            "API_KEY": len(api_prompts),
        }
    }

    manifest_file = ART_DIR / "secrets_eval_manifest.json"
    with open(manifest_file, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)

    print(f"Generated {len(all_prompts)} prompts in {out_file.name}")
    print(f"SHA256: {sha256}")
    print(f"Manifest written to: {manifest_file.name}")


if __name__ == "__main__":
    main()
