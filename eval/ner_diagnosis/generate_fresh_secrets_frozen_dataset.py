import base64
import json
import random
import uuid
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT_FILE = ROOT / "eval/ner_diagnosis/artifacts/fresh_secrets_frozen_dataset.jsonl"

SEED = 202611059
random.seed(SEED)

def luhn_digit(payload_digits: str) -> str:
    digits = [int(c) for c in payload_digits]
    reversed_digits = digits[::-1]
    total = 0
    for idx, d in enumerate(reversed_digits):
        if idx % 2 == 0:
            doubled = d * 2
            total += doubled - 9 if doubled > 9 else doubled
        else:
            total += d
    check = (10 - (total % 10)) % 10
    return str(check)

def make_valid_card(prefix: str, length: int) -> str:
    body_len = length - len(prefix) - 1
    body = "".join(random.choice("0123456789") for _ in range(body_len))
    check = luhn_digit(prefix + body)
    return prefix + body + check

def make_invalid_card(prefix: str, length: int) -> str:
    valid = make_valid_card(prefix, length)
    last = str((int(valid[-1]) + random.randint(1, 9)) % 10)
    return valid[:-1] + last

def make_jwt():
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {"sub": f"user_{random.randint(1000, 9999)}", "role": "admin", "iat": 1730000000}
    h_b64 = base64.urlsafe_b64encode(json.dumps(header).encode()).decode().rstrip("=")
    p_b64 = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip("=")
    sig_chars = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_"
    sig = "".join(random.choice(sig_chars) for _ in range(43))
    return f"{h_b64}.{p_b64}.{sig}"

# Indonesian carrier sentence templates
TEMPLATES = [
    "Tolong gunakan token {val} untuk mengakses layanan internal.",
    "Konfigurasi deployment memuat kredensial {val} pada berkas env.",
    "Pengembang mencatat rahasia {val} di dokumentasi proyek.",
    "Otorisasi API gagal saat menggunakan token {val} dari klien.",
    "Harap simpan API key {val} di vault yang aman.",
    "Sistem menerima parameter autentikasi {val} pada header permintaan.",
    "Pembayaran dapat diproses melalui kartu {val} milik pelanggan.",
    "Nasabah mendaftarkan nomor kartu {val} untuk transaksi otomatis.",
    "Verifikasi pembayaran pada kartu kredit {val} telah berhasil.",
    "Silakan debet transaksi dari kartu {val} sesuai tagihan.",
    "Informasi nomor referensi sistem adalah {val} untuk pelacakan.",
    "Dokumen transaksi mencatat kode {val} pada laporan keuangan.",
    "Identifikasi aset internal menggunakan kode {val} pada database.",
]

items = []
prompt_id = 0

# 1. Kredensial Vendor (120 prompts: 20 AWS, 20 GitHub, 20 Slack, 20 Stripe, 20 JWT, 20 Private Keys)
# AWS Access Keys (20)
for i in range(20):
    prompt_id += 1
    chars = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
    key = "AKIA" + "".join(random.choice(chars) for _ in range(16))
    tmpl = random.choice(TEMPLATES[:6])
    text = tmpl.format(val=key)
    start = text.index(key)
    end = start + len(key)
    items.append({
        "id": f"fresh_cred_aws_{i+1:03d}",
        "category": "credentials_vendor",
        "sub_type": "AWS_KEY",
        "text": text,
        "gold": [{"entity_type": "API_KEY", "start": start, "end": end, "value": key}]
    })

# GitHub Tokens (20)
gh_prefixes = ["ghp_", "gho_", "ghu_", "ghs_", "ghr_"]
for i in range(20):
    prompt_id += 1
    chars = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_"
    prefix = random.choice(gh_prefixes)
    token = prefix + "".join(random.choice(chars) for _ in range(36))
    tmpl = random.choice(TEMPLATES[:6])
    text = tmpl.format(val=token)
    start = text.index(token)
    end = start + len(token)
    items.append({
        "id": f"fresh_cred_github_{i+1:03d}",
        "category": "credentials_vendor",
        "sub_type": "GITHUB_TOKEN",
        "text": text,
        "gold": [{"entity_type": "API_KEY", "start": start, "end": end, "value": token}]
    })

# Slack Tokens (20)
for i in range(20):
    prompt_id += 1
    pfx = random.choice(["xoxb-", "xoxp-"])
    p1 = str(random.randint(10000000000, 99999999999))
    p2 = str(random.randint(10000000000, 99999999999))
    chars = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
    p3 = "".join(random.choice(chars) for _ in range(24))
    token = f"{pfx}{p1}-{p2}-{p3}"
    tmpl = random.choice(TEMPLATES[:6])
    text = tmpl.format(val=token)
    start = text.index(token)
    end = start + len(token)
    items.append({
        "id": f"fresh_cred_slack_{i+1:03d}",
        "category": "credentials_vendor",
        "sub_type": "SLACK_TOKEN",
        "text": text,
        "gold": [{"entity_type": "API_KEY", "start": start, "end": end, "value": token}]
    })

# Stripe API Keys (20)
for i in range(20):
    prompt_id += 1
    pfx = random.choice(["sk_live_", "rk_live_"])
    chars = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
    token = pfx + "".join(random.choice(chars) for _ in range(24))
    tmpl = random.choice(TEMPLATES[:6])
    text = tmpl.format(val=token)
    start = text.index(token)
    end = start + len(token)
    items.append({
        "id": f"fresh_cred_stripe_{i+1:03d}",
        "category": "credentials_vendor",
        "sub_type": "STRIPE_KEY",
        "text": text,
        "gold": [{"entity_type": "API_KEY", "start": start, "end": end, "value": token}]
    })

# JWT Tokens (20)
for i in range(20):
    prompt_id += 1
    token = make_jwt()
    tmpl = random.choice(TEMPLATES[:6])
    text = tmpl.format(val=token)
    start = text.index(token)
    end = start + len(token)
    items.append({
        "id": f"fresh_cred_jwt_{i+1:03d}",
        "category": "credentials_vendor",
        "sub_type": "JWT_TOKEN",
        "text": text,
        "gold": [{"entity_type": "API_KEY", "start": start, "end": end, "value": token}]
    })

# Private Key Headers (20)
pk_types = [
    "RSA PRIVATE KEY", "OPENSSH PRIVATE KEY", "PRIVATE KEY",
    "EC PRIVATE KEY", "DSA PRIVATE KEY"
]
for i in range(20):
    prompt_id += 1
    pk_t = random.choice(pk_types)
    header = f"-----BEGIN {pk_t}-----"
    text = f"Sertifikat server memuat kunci privat {header} untuk koneksi SSL."
    start = text.index(header)
    end = start + len(header)
    items.append({
        "id": f"fresh_cred_pk_{i+1:03d}",
        "category": "credentials_vendor",
        "sub_type": "PRIVATE_KEY",
        "text": text,
        "gold": [{"entity_type": "API_KEY", "start": start, "end": end, "value": header}]
    })

# 2. Kontrol Negatif (105 prompts: non-secret, non-card)
# UUIDv4 (15)
for i in range(15):
    val = str(uuid.uuid4())
    text = random.choice(TEMPLATES[10:]).format(val=val)
    items.append({
        "id": f"fresh_neg_uuid_{i+1:03d}",
        "category": "negative_controls",
        "sub_type": "UUID",
        "text": text,
        "gold": []
    })

# Git SHA-1 (15)
for i in range(15):
    val = hashlib.sha1(str(random.random()).encode()).hexdigest()
    text = random.choice(TEMPLATES[10:]).format(val=val)
    items.append({
        "id": f"fresh_neg_git_sha_{i+1:03d}",
        "category": "negative_controls",
        "sub_type": "GIT_SHA",
        "text": text,
        "gold": []
    })

# Hex hashes 64 / 32 chars (15)
for i in range(15):
    val = hashlib.sha256(str(random.random()).encode()).hexdigest()
    text = random.choice(TEMPLATES[10:]).format(val=val)
    items.append({
        "id": f"fresh_neg_hex_hash_{i+1:03d}",
        "category": "negative_controls",
        "sub_type": "HEX_HASH",
        "text": text,
        "gold": []
    })

# Base64 filler text non-JWT (15)
for i in range(15):
    raw_str = f"Laporan transaksi rutin bagian logistik dan inventaris nomor {i+1} sistem informasi."
    val = base64.b64encode(raw_str.encode()).decode()
    text = random.choice(TEMPLATES[10:]).format(val=val)
    items.append({
        "id": f"fresh_neg_base64_{i+1:03d}",
        "category": "negative_controls",
        "sub_type": "BASE64_FILLER",
        "text": text,
        "gold": []
    })

# Product codes / SKUs (15)
for i in range(15):
    val = f"SKU-PROD-{random.randint(1000, 9999)}-{random.choice(['AX', 'BZ', 'CQ', 'DL'])}"
    text = random.choice(TEMPLATES[10:]).format(val=val)
    items.append({
        "id": f"fresh_neg_sku_{i+1:03d}",
        "category": "negative_controls",
        "sub_type": "PRODUCT_CODE",
        "text": text,
        "gold": []
    })

# Invoice numbers (15)
for i in range(15):
    val = f"INV/2026/{random.randint(1, 12):02d}/{random.randint(1000, 9999)}"
    text = random.choice(TEMPLATES[10:]).format(val=val)
    items.append({
        "id": f"fresh_neg_invoice_{i+1:03d}",
        "category": "negative_controls",
        "sub_type": "INVOICE_NUMBER",
        "text": text,
        "gold": []
    })

# 16-digit non-Luhn (15)
for i in range(15):
    raw_num = make_invalid_card("4", 16)
    sep = random.choice(["", " ", "-"])
    if sep:
        val = f"{raw_num[:4]}{sep}{raw_num[4:8]}{sep}{raw_num[8:12]}{sep}{raw_num[12:]}"
    else:
        val = raw_num
    text = f"Nomor identifikasi referensi {val} tercatat pada transaksi non-kartu."
    items.append({
        "id": f"fresh_neg_non_luhn_{i+1:03d}",
        "category": "negative_controls",
        "sub_type": "NON_LUHN_NUMBER",
        "text": text,
        "gold": []
    })

# 3. Nomor Kartu Kredit (60 prompts: 15 Visa, 15 Mastercard, 15 Amex, 15 Diners)
# Visa 16-digit (15)
for i in range(15):
    raw_num = make_valid_card("4", 16)
    fmt = random.choice(["continuous", "spaces", "hyphens"])
    if fmt == "spaces":
        val = f"{raw_num[:4]} {raw_num[4:8]} {raw_num[8:12]} {raw_num[12:]}"
    elif fmt == "hyphens":
        val = f"{raw_num[:4]}-{raw_num[4:8]}-{raw_num[8:12]}-{raw_num[12:]}"
    else:
        val = raw_num
    tmpl = random.choice(TEMPLATES[6:10])
    text = tmpl.format(val=val)
    start = text.index(val)
    end = start + len(val)
    items.append({
        "id": f"fresh_card_visa_{i+1:03d}",
        "category": "credit_cards",
        "sub_type": f"VISA_{fmt.upper()}",
        "text": text,
        "gold": [{"entity_type": "CREDIT_CARD", "start": start, "end": end, "value": val}]
    })

# Mastercard 16-digit (15)
for i in range(15):
    pfx = random.choice(["51", "52", "53", "54", "55"])
    raw_num = make_valid_card(pfx, 16)
    fmt = random.choice(["continuous", "spaces", "hyphens"])
    if fmt == "spaces":
        val = f"{raw_num[:4]} {raw_num[4:8]} {raw_num[8:12]} {raw_num[12:]}"
    elif fmt == "hyphens":
        val = f"{raw_num[:4]}-{raw_num[4:8]}-{raw_num[8:12]}-{raw_num[12:]}"
    else:
        val = raw_num
    tmpl = random.choice(TEMPLATES[6:10])
    text = tmpl.format(val=val)
    start = text.index(val)
    end = start + len(val)
    items.append({
        "id": f"fresh_card_mc_{i+1:03d}",
        "category": "credit_cards",
        "sub_type": f"MASTERCARD_{fmt.upper()}",
        "text": text,
        "gold": [{"entity_type": "CREDIT_CARD", "start": start, "end": end, "value": val}]
    })

# American Express 15-digit (15: 5 continuous, 5 spaces 4-6-5, 5 hyphens 4-6-5)
for i in range(15):
    pfx = random.choice(["34", "37"])
    raw_num = make_valid_card(pfx, 15)
    fmt = ["continuous", "spaces", "hyphens"][i % 3]
    if fmt == "spaces":
        val = f"{raw_num[:4]} {raw_num[4:10]} {raw_num[10:]}"
    elif fmt == "hyphens":
        val = f"{raw_num[:4]}-{raw_num[4:10]}-{raw_num[10:]}"
    else:
        val = raw_num
    tmpl = random.choice(TEMPLATES[6:10])
    text = tmpl.format(val=val)
    start = text.index(val)
    end = start + len(val)
    items.append({
        "id": f"fresh_card_amex_{i+1:03d}",
        "category": "credit_cards",
        "sub_type": f"AMEX_{fmt.upper()}",
        "text": text,
        "gold": [{"entity_type": "CREDIT_CARD", "start": start, "end": end, "value": val}]
    })

# Diners Club 14-digit (15: 5 continuous, 5 spaces 4-6-4, 5 hyphens 4-6-4)
for i in range(15):
    pfx = random.choice(["300", "305", "36", "38"])
    raw_num = make_valid_card(pfx, 14)
    fmt = ["continuous", "spaces", "hyphens"][i % 3]
    if fmt == "spaces":
        val = f"{raw_num[:4]} {raw_num[4:10]} {raw_num[10:]}"
    elif fmt == "hyphens":
        val = f"{raw_num[:4]}-{raw_num[4:10]}-{raw_num[10:]}"
    else:
        val = raw_num
    tmpl = random.choice(TEMPLATES[6:10])
    text = tmpl.format(val=val)
    start = text.index(val)
    end = start + len(val)
    items.append({
        "id": f"fresh_card_diners_{i+1:03d}",
        "category": "credit_cards",
        "sub_type": f"DINERS_{fmt.upper()}",
        "text": text,
        "gold": [{"entity_type": "CREDIT_CARD", "start": start, "end": end, "value": val}]
    })

# Write to jsonl
with open(OUT_FILE, "w", encoding="utf-8") as f:
    for item in items:
        f.write(json.dumps(item, ensure_ascii=False) + "\n")

# Calculate SHA256
sha256 = hashlib.sha256(OUT_FILE.read_bytes()).hexdigest()
print(f"Generated {len(items)} prompts in fresh secrets frozen dataset: {OUT_FILE}")
print(f"SHA-256: {sha256}")
print(f"Categories count: 120 credentials, 105 negative controls, 60 credit cards = {len(items)} total.")
