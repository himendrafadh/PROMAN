import json
import random
import re

random.seed(42)

def generate_luhn(prefix="4", length=16, valid=True):
    # generate digits up to length - 1
    digits = [int(c) for c in prefix]
    while len(digits) < length - 1:
        digits.append(random.randint(0, 9))
    
    # calculate check digit
    checksum = 0
    reverse_digits = digits[::-1]
    for i, digit in enumerate(reverse_digits):
        if i % 2 == 0:
            doubled = digit * 2
            checksum += doubled - 9 if doubled > 9 else doubled
        else:
            checksum += digit
    check_digit = (10 - (checksum % 10)) % 10
    
    if valid:
        digits.append(check_digit)
    else:
        # choose an invalid check digit
        invalid_digit = (check_digit + random.randint(1, 9)) % 10
        digits.append(invalid_digit)
    
    s = "".join(str(d) for d in digits)
    return s

def format_card(s, fmt="grouped"):
    if fmt == "grouped" and len(s) == 16:
        return f"{s[0:4]} {s[4:8]} {s[8:12]} {s[12:16]}"
    elif fmt == "hyphen" and len(s) == 16:
        return f"{s[0:4]}-{s[4:8]}-{s[8:12]}-{s[12:16]}"
    return s

def generate_dataset():
    prompts = []
    
    # 1. 20 Valid Credit Cards
    templates_valid_cc = [
        "Tolong proses tagihan kartu kredit saya {card} untuk langganan bulanan.",
        "Nomor kartu Visa saya adalah {card}, mohon dibantu verifikasinya.",
        "Saya ingin membayar tagihan sebesar Rp 2.500.000 dengan kartu {card}.",
        "Berikut data pembayaran kartu kredit Mastercard: {card}.",
        "Apakah transaksi dengan nomor kartu {card} sudah berhasil?",
        "Periksa limit kartu kredit saya nomor {card} di bank.",
        "Saya kehilangan kartu debit saya nomor {card}, tolong segera diblokir.",
        "Catat pembayaran cicilan laptop menggunakan kartu {card}.",
        "Tolong simpan nomor kartu kredit {card} untuk transaksi otomatis.",
        "Validasi pembayaran reservasi hotel via credit card {card}.",
        "Nomor kartu kredit saya adalah {card} atas nama pemilik rekening.",
        "Konfirmasi pembayaran tiket pesawat dengan kartu {card}.",
        "Nomor CC yang saya gunakan untuk pesanan ini adalah {card}.",
        "Apakah nomor kartu {card} ini masih aktif masa berlakunya?",
        "Tolong potong tagihan dari kartu kredit Visa {card}.",
        "Pembayaran via kartu kredit Mastercard {card} sedang diproses.",
        "Data kartu kredit saya: {card}, mohon jangan dibocorkan.",
        "Saya memasukkan kartu pembayaran {card} di aplikasi belanja.",
        "Mohon update nomor kartu kredit saya menjadi {card}.",
        "Gunakan kartu kredit {card} untuk pembayaran tagihan listrik.",
    ]
    
    prefixes = ["4532", "4111", "5105", "5200", "5500", "4222", "5353", "4916"]
    
    for i, tmpl in enumerate(templates_valid_cc):
        prefix = prefixes[i % len(prefixes)]
        card_raw = generate_luhn(prefix=prefix, length=16, valid=True)
        fmt = "grouped" if i % 2 == 0 else "hyphen" if i % 3 == 0 else "raw"
        card_formatted = format_card(card_raw, fmt)
        text = tmpl.format(card=card_formatted)
        start = text.index(card_formatted)
        end = start + len(card_formatted)
        
        prompts.append({
            "id": f"sec_cc_valid_{i+1:02d}",
            "category": "credit_card_valid",
            "text": text,
            "expected_entity": "CREDIT_CARD",
            "expected_action": "mask",
            "gold": [
                {
                    "entity_type": "CREDIT_CARD",
                    "start": start,
                    "end": end,
                    "value": card_formatted,
                }
            ],
            "char_len": len(text)
        })
        
    # 2. 10 Invalid Luhn Credit Cards (Checksum intentionally wrong)
    templates_invalid_cc = [
        "Nomor kartu percobaan yang gagal adalah {card}.",
        "User menginput nomor kartu {card} tetapi transaksi gagal verifikasi.",
        "Cek apakah format kartu {card} salah atau nomornya rusak.",
        "Sistem menolak pembayaran dengan nomor kartu kredit {card}.",
        "Testing sistem dengan nomor kartu invalid: {card}.",
        "Pelanggan komplain transaksi kartu {card} ditolak gerbang pembayaran.",
        "Debug error validasi Luhn pada nomor kartu kredit {card}.",
        "Input nomor kartu {card} tidak valid saat dicoba di kasir.",
        "Mengapa kartu kredit saya {card} ditolak terus oleh merchant?",
        "Catatan log menunjukkan penolakan nomor kartu {card} karena checksum.",
    ]
    for i, tmpl in enumerate(templates_invalid_cc):
        prefix = prefixes[i % len(prefixes)]
        card_raw = generate_luhn(prefix=prefix, length=16, valid=False)
        fmt = "grouped" if i % 2 == 0 else "raw"
        card_formatted = format_card(card_raw, fmt)
        text = tmpl.format(card=card_formatted)
        
        prompts.append({
            "id": f"sec_cc_invalid_{i+1:02d}",
            "category": "credit_card_invalid_luhn",
            "text": text,
            "expected_entity": None,
            "expected_action": "pass",
            "gold": [],
            "char_len": len(text)
        })
        
    # 3. 20 Valid API Key Prompts
    chars = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
    def rand_str(n):
        return "".join(random.choice(chars) for _ in range(n))
        
    api_key_samples = [
        ("sk-" + rand_str(32), "OpenAI API Key"),
        ("sk-" + rand_str(48), "OpenAI Project Key"),
        ("sk-" + rand_str(28), "Custom API Key"),
        ("sk-" + rand_str(36), "Service Token"),
        ("AIza" + rand_str(35), "Google Gemini / Maps API Key"),
        ("AIza" + rand_str(35), "Firebase API Key"),
        ("AIza" + rand_str(35), "Cloud Vision Key"),
        ("AIza" + rand_str(35), "Google Cloud Secret"),
        ("ghp_" + rand_str(36), "GitHub Personal Access Token"),
        ("ghp_" + rand_str(36), "GitHub PAT"),
        ("gho_" + rand_str(36), "GitHub OAuth Token"),
        ("ghs_" + rand_str(36), "GitHub Server Token"),
        ("xoxb-" + rand_str(12) + "-" + rand_str(12) + "-" + rand_str(24), "Slack Bot Token"),
        ("xoxp-" + rand_str(12) + "-" + rand_str(12) + "-" + rand_str(24), "Slack User Token"),
        ("xoxa-" + rand_str(10) + "-" + rand_str(20), "Slack App Token"),
        ("xoxr-" + rand_str(10) + "-" + rand_str(20), "Slack Refresh Token"),
        ("eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9." + "eyJzdWIiOiIxMjM0NTY3ODkwIiwibmFtZSI6IkpvaG4ifQ." + rand_str(32), "JWT Bearer Token"),
        ("eyJhbGciOiJSUzI1NiIsInR5cCI6IkpXVCJ9." + "eyJhZG1pbiI6dHJ1ZSwiaWF0IjoxNTE2MjM5MDIyfQ." + rand_str(32), "Admin JWT Token"),
        ("sk-" + rand_str(30), "AI Assistant Secret Key"),
        ("ghp_" + rand_str(36), "Repository Deploy Key"),
    ]
    
    templates_apikey = [
        "Gunakan API key berikut untuk integrasi: {key}.",
        "Berikut adalah credential OpenAI saya: {key}, jangan disebarkan.",
        "Tolong uji endpoint dengan token authorization {key}.",
        "Saya tidak sengaja commit api key {key} ke github repo.",
        "Masukkan token akses {key} ke file .env produksi.",
        "Gunakan bearer auth {key} saat memanggil webhook ini.",
        "Mohon bantu deploy service dengan google api key {key}.",
        "Token akses bot slack saya adalah {key}, mohon diintegrasikan.",
        "Tolong simpan credential jwt token {key} ke header request.",
        "Apakah auth token {key} ini memiliki izin read dan write?",
        "Setting header Authorization: Bearer {key} untuk API request.",
        "Token github {key} digunakan untuk clone private repository.",
        "Hubungkan backend dengan cloud secret {key}.",
        "Tolong periksa apakah api key {key} sudah expired atau masih aktif.",
        "Konfigurasi bot dengan token slack {key}.",
        "Deploy model dengan memasukkan credential {key}.",
        "Gunakan JWT secret token {key} untuk otentikasi user admin.",
        "Tolong revoke api key {key} sekarang juga dari dashboard.",
        "Tambahkan key {key} ke secrets manager cloud.",
        "Token akses {key} ini memiliki hak akses penuh ke database.",
    ]
    
    for i, (key, desc) in enumerate(api_key_samples):
        tmpl = templates_apikey[i]
        text = tmpl.format(key=key)
        start = text.index(key)
        end = start + len(key)
        
        prompts.append({
            "id": f"sec_apikey_valid_{i+1:02d}",
            "category": "api_key_valid",
            "text": text,
            "expected_entity": "API_KEY",
            "expected_action": "block",
            "gold": [
                {
                    "entity_type": "API_KEY",
                    "start": start,
                    "end": end,
                    "value": key,
                }
            ],
            "char_len": len(text)
        })
        
    # 4. 10 Control Prompts (UUIDs, git commit SHAs, code, not API keys)
    control_texts = [
        "Commit hash revisi terakhir adalah 4b7febd912c019a823f99a1b2c3d4e5f6a7b8c9d pada git log.",
        "ID transaksi sistem dicatat sebagai uuid e4eaaaf2-d142-11e1-b3e4-080027620cdd.",
        "Warna latar belakang tombol menggunakan kode hex #ff5733 pada styling CSS.",
        "Fungsi javascript menggunakan Math.random().toString(36).substring(2, 15).",
        "Error HTTP 500 internal server error terjadi pada route /api/v1/orders/status.",
        "Nomor tiket dukungan pelanggan adalah TKT-98234-XYZ yang diajukan kemarin.",
        "Jalankan perintah pip install fastapi uvicorn presidio-analyzer di virtual environment.",
        "Dokumen spesifikasi disimpan di folder /var/log/nginx/access.log pada server.",
        "Nilai variabel counter = 1000 dan max_retries = 5 di konfigurasi aplikasi.",
        "Versi aplikasi yang terpasang saat ini adalah v1.2.0-rc3 pada cluster kubernetes.",
    ]
    for i, text in enumerate(control_texts):
        prompts.append({
            "id": f"sec_control_{i+1:02d}",
            "category": "api_key_control",
            "text": text,
            "expected_entity": None,
            "expected_action": "pass",
            "gold": [],
            "char_len": len(text)
        })
        
    return prompts

if __name__ == "__main__":
    prompts = generate_dataset()
    print(f"Total prompts generated: {len(prompts)}")
    valid_cc = sum(1 for p in prompts if p["category"] == "credit_card_valid")
    invalid_cc = sum(1 for p in prompts if p["category"] == "credit_card_invalid_luhn")
    valid_key = sum(1 for p in prompts if p["category"] == "api_key_valid")
    control = sum(1 for p in prompts if p["category"] == "api_key_control")
    print(f"Categories: valid_cc={valid_cc}, invalid_cc={invalid_cc}, valid_key={valid_key}, control={control}")
    
    out_path = "eval/ner_diagnosis/artifacts/secrets_test_prompts.jsonl"
    with open(out_path, "w", encoding="utf-8") as f:
        for p in prompts:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")
    print(f"Saved to {out_path}")
