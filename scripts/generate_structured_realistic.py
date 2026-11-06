#!/usr/bin/env python3
"""
Generator script for frozen realistic structured evaluation set.
Independent test set generator created without inspecting detection/recognizer code.
Seed: 20261107
Outputs to: eval/ner_diagnosis/artifacts/structured_realistic/
"""

import os
import re
import json
import random
import string
import hashlib
import base64
import itertools
from typing import List, Dict, Tuple, Any
from faker import Faker

SEED = 20261107

OUTPUT_DIR = os.path.join("eval", "ner_diagnosis", "artifacts", "structured_realistic")

VALID_PROVINCES = [
    11, 12, 13, 14, 15, 16, 17, 18, 19, 21,
    31, 32, 33, 34, 35, 36,
    51, 52, 53,
    61, 62, 63, 64, 65,
    71, 72, 73, 74, 75, 76,
    81, 82,
    91, 92, 93, 94, 95, 96
]

# ==================== VALIDATORS ====================

def luhn_checksum(digits: List[int]) -> int:
    total = 0
    rev = digits[::-1]
    for i, d in enumerate(rev):
        if i % 2 == 1:
            d2 = d * 2
            total += (d2 - 9 if d2 > 9 else d2)
        else:
            total += d
    return total

def passes_luhn(card_str: str) -> bool:
    digits = [int(c) for c in card_str if c.isdigit()]
    if not digits:
        return False
    return luhn_checksum(digits) % 10 == 0

def validate_nik(val: str) -> bool:
    raw = re.sub(r'[\s\.\-]', '', val)
    if len(raw) != 16 or not raw.isdigit():
        return False
    prov = int(raw[:2])
    if prov not in VALID_PROVINCES:
        return False
    kab = int(raw[2:4])
    kec = int(raw[4:6])
    if kab == 0 or kec == 0:
        return False
    day = int(raw[6:8])
    month = int(raw[8:10])
    if not ((1 <= day <= 31) or (41 <= day <= 71)):
        return False
    if not (1 <= month <= 12):
        return False
    seq = int(raw[12:16])
    if seq == 0:
        return False
    return True

def validate_npwp(val: str) -> bool:
    raw = re.sub(r'[\s\.\-]', '', val)
    if not (len(raw) in (15, 16) and raw.isdigit()):
        return False
    for c in val:
        if not c.isdigit() and c not in ('.', '-', ' '):
            return False
    return True

def validate_card(val: str) -> bool:
    raw = re.sub(r'[\s\-]', '', val)
    if not raw.isdigit():
        return False
    if not passes_luhn(raw):
        return False
    if len(raw) == 16:
        is_visa = raw.startswith('4')
        is_mc = (51 <= int(raw[:2]) <= 55) or (2221 <= int(raw[:4]) <= 2720)
        return is_visa or is_mc
    elif len(raw) == 15:
        return raw.startswith('34') or raw.startswith('37')
    elif len(raw) == 14:
        return raw.startswith('36') or raw.startswith('38') or (300 <= int(raw[:3]) <= 305)
    return False

def validate_email(val: str) -> bool:
    pattern = r'^[a-zA-Z0-9]+([._%+-][a-zA-Z0-9]+)*@[a-zA-Z0-9-]+(\.[a-zA-Z0-9-]+)+$'
    if not re.match(pattern, val):
        return False
    domain = val.split('@')[1]
    tlds = ('.id', '.co.id', '.com', '.ac.id', '.go.id', '.net', '.org')
    return any(domain.endswith(tld) for tld in tlds)

def validate_phone(val: str) -> bool:
    raw = re.sub(r'[\s\-]', '', val)
    if raw.startswith('+62'):
        digits = raw[3:]
    elif raw.startswith('62'):
        digits = raw[2:]
    elif raw.startswith('08'):
        digits = raw[1:]
    else:
        return False
    return 9 <= len(digits) <= 12 and digits.isdigit()

def validate_api_key(val: str) -> bool:
    if val.startswith('sk-'):
        return len(val) >= 20 and bool(re.match(r'^sk-[A-Za-z0-9_\-]+$', val))
    if val.startswith('ghp_'):
        return len(val) == 40 and bool(re.match(r'^ghp_[A-Za-z0-9]+$', val))
    if val.startswith('AKIA'):
        return len(val) == 20 and bool(re.match(r'^AKIA[A-Z0-9]{16}$', val))
    if val.startswith('xoxb-'):
        return bool(re.match(r'^xoxb-\d+-\d+-[A-Za-z0-9]+$', val))
    if val.startswith('AIza'):
        return len(val) == 39 and bool(re.match(r'^AIzaSy[A-Za-z0-9_\-]{33}$', val))
    if val.startswith('eyJ'):
        parts = val.split('.')
        return len(parts) == 3 and all(len(p) > 5 for p in parts)
    return False

# ==================== ENTITY POOL GENERATORS ====================

def generate_nik_pool(count: int = 120) -> List[Dict[str, str]]:
    """Generate 120 NIKs: 60% (72) contiguous, 40% (48) separated."""
    res = []
    num_raw = int(count * 0.60)       # 72
    num_sep = count - num_raw         # 48
    
    formats = ['raw'] * num_raw + ['separated'] * num_sep
    random.shuffle(formats)
    
    for fmt in formats:
        prov = random.choice(VALID_PROVINCES)
        kab = random.randint(1, 25)
        kec = random.randint(1, 25)
        day = random.randint(1, 28) if random.random() < 0.5 else random.randint(41, 68)
        month = random.randint(1, 12)
        year = random.choice(list(range(55, 100)) + list(range(0, 6)))
        seq = random.randint(1, 9999)
        raw = f"{prov:02d}{kab:02d}{kec:02d}{day:02d}{month:02d}{year:02d}{seq:04d}"
        assert validate_nik(raw)
        
        if fmt == 'raw':
            val = raw
            style = 'raw'
        else:
            style = random.choice(['space_4', 'dot_4', 'dash_4', 'space_6', 'dash_6', 'dot_6'])
            if style == 'space_4':
                val = f"{raw[:4]} {raw[4:8]} {raw[8:12]} {raw[12:]}"
            elif style == 'dot_4':
                val = f"{raw[:4]}.{raw[4:8]}.{raw[8:12]}.{raw[12:]}"
            elif style == 'dash_4':
                val = f"{raw[:4]}-{raw[4:8]}-{raw[8:12]}-{raw[12:]}"
            elif style == 'space_6':
                val = f"{raw[:6]} {raw[6:12]} {raw[12:]}"
            elif style == 'dash_6':
                val = f"{raw[:6]}-{raw[6:12]}-{raw[12:]}"
            else:
                val = f"{raw[:6]}.{raw[6:12]}.{raw[12:]}"
        assert validate_nik(val)
        res.append({'type': 'NIK', 'value': val, 'format': style})
    return res

def generate_npwp_pool(count: int = 120) -> List[Dict[str, str]]:
    """Generate 120 NPWPs: 60 15-digit (30 raw, 30 fmt), 60 16-digit (30 raw, 30 fmt)."""
    res = []
    kinds = ['15_raw'] * 30 + ['15_fmt'] * 30 + ['16_raw'] * 30 + ['16_fmt'] * 30
    random.shuffle(kinds)
    
    for kind in kinds:
        prefix2 = f"{random.randint(1, 95):02d}"
        serial6 = f"{random.randint(100000, 999999):06d}"
        chk1 = f"{random.randint(0, 9)}"
        kpp3 = f"{random.randint(101, 950):03d}"
        branch3 = random.choice(['000', '001', '002'])
        raw15 = f"{prefix2}{serial6}{chk1}{kpp3}{branch3}"
        
        if kind == '15_raw':
            val = raw15
        elif kind == '15_fmt':
            val = f"{prefix2}.{serial6[:3]}.{serial6[3:]}.{chk1}-{kpp3}.{branch3}"
        elif kind == '16_raw':
            if random.random() < 0.5:
                val = f"0{raw15}"
            else:
                nik_cand = generate_nik_pool(1)[0]['value']
                val = re.sub(r'\D', '', nik_cand)
        else:  # 16_fmt
            if random.random() < 0.5:
                val = f"0{prefix2[0]}.{prefix2[1]}{serial6[:2]}.{serial6[2:5]}.{serial6[5]}-{chk1}{kpp3[:2]}.{kpp3[2]}{branch3}"
            else:
                nik_cand = generate_nik_pool(1)[0]['value']
                n = re.sub(r'\D', '', nik_cand)
                val = f"{n[:4]}.{n[4:8]}.{n[8:12]}.{n[12:]}"
        assert validate_npwp(val)
        res.append({'type': 'NPWP', 'value': val, 'kind': kind})
    return res

def generate_luhn_number(prefix: str, length: int) -> str:
    body_len = length - len(prefix) - 1
    body = [random.randint(0, 9) for _ in range(body_len)]
    digits = [int(c) for c in prefix] + body + [0]
    s = luhn_checksum(digits)
    check_digit = (10 - (s % 10)) % 10
    digits[-1] = check_digit
    res = "".join(str(d) for d in digits)
    assert passes_luhn(res)
    assert len(res) == length
    return res

def generate_card_pool(count: int = 120) -> List[Dict[str, str]]:
    """Generate 120 CARDS: 30 Visa, 30 Mastercard, 30 Amex, 30 Diners, all passing Luhn."""
    res = []
    brands = (
        [('visa', False)] * 15 + [('visa', True)] * 15 +
        [('mastercard', False)] * 15 + [('mastercard', True)] * 15 +
        [('amex', False)] * 15 + [('amex', True)] * 15 +
        [('diners', False)] * 15 + [('diners', True)] * 15
    )
    random.shuffle(brands)
    
    for brand, formatted in brands:
        if brand == 'visa':
            raw = generate_luhn_number('4', 16)
            if not formatted:
                val = raw
            else:
                sep = random.choice([' ', '-'])
                val = f"{raw[:4]}{sep}{raw[4:8]}{sep}{raw[8:12]}{sep}{raw[12:]}"
        elif brand == 'mastercard':
            pfx = random.choice(['51', '52', '53', '54', '55', str(random.randint(2221, 2720))])
            raw = generate_luhn_number(pfx, 16)
            if not formatted:
                val = raw
            else:
                sep = random.choice([' ', '-'])
                val = f"{raw[:4]}{sep}{raw[4:8]}{sep}{raw[8:12]}{sep}{raw[12:]}"
        elif brand == 'amex':
            pfx = random.choice(['34', '37'])
            raw = generate_luhn_number(pfx, 15)
            if not formatted:
                val = raw
            else:
                sep = random.choice([' ', '-'])
                val = f"{raw[:4]}{sep}{raw[4:10]}{sep}{raw[10:]}"
        else:  # diners
            pfx = random.choice(['300', '301', '302', '303', '304', '305', '36', '38'])
            raw = generate_luhn_number(pfx, 14)
            if not formatted:
                val = raw
            else:
                sep = random.choice([' ', '-'])
                val = f"{raw[:4]}{sep}{raw[4:10]}{sep}{raw[10:]}"
        assert validate_card(val)
        assert passes_luhn(val)
        res.append({'type': 'CARD', 'value': val, 'brand': brand, 'formatted': formatted})
    return res

def generate_email_pool(fake: Faker, count: int = 120) -> List[Dict[str, str]]:
    """Generate 120 EMAILS: 30 subdomain, 30 plus sign, 20 .ac.id, 20 .id, 20 .com/.co.id."""
    res = []
    kinds = (
        ['subdomain'] * 30 +
        ['plus'] * 30 +
        ['acid'] * 20 +
        ['id_tld'] * 20 +
        ['com_coid'] * 20
    )
    random.shuffle(kinds)
    
    first_names = [
        "budi", "eko", "dian", "siti", "arif", "ratih", "hendra", "maya",
        "agus", "dewi", "rizky", "indah", "reza", "anita", "bagus", "fitri",
        "bayu", "putri", "teguh", "nur", "dimas", "ratna", "ilham", "widya",
        "aditya", "wulandari", "taufik", "tari", "fajar", "lestari"
    ]
    last_names = [
        "santoso", "wijaya", "pratama", "kusuma", "saputra", "lestari", "hidayat",
        "firmansyah", "setiawan", "nugroho", "kurniawan", "safitri", "wibowo",
        "gunawan", "prasetyo", "utomo", "susanto", "ramadhan", "handayani"
    ]
    
    for kind in kinds:
        first = random.choice(first_names)
        last = random.choice(last_names)
        username = f"{first}.{last}"
        
        if kind == 'subdomain':
            sub = random.choice(['mail', 'corp', 'internal', 'auth', 'billing', 'support', 'cs', 'portal', 'dev', 'finance'])
            dom = random.choice(['perusahaan.co.id', 'layanan.id', 'holding.com', 'bankraya.co.id', 'inovasi.id', 'tokopedia.co.id'])
            val = f"{username}@{sub}.{dom}"
        elif kind == 'plus':
            tag = random.choice(['tagihan', 'kerja', 'notif', 'pribadi', 'keuangan', 'inbox', 'daftar', 'support', 'newsletter'])
            dom = random.choice(['gmail.com', 'yahoo.com', 'outlook.co.id', 'perusahaan.co.id', 'tokopedia.co.id', 'mandiri.co.id'])
            val = f"{username}+{tag}@{dom}"
        elif kind == 'acid':
            univ = random.choice(['ui.ac.id', 'itb.ac.id', 'ugm.ac.id', 'unair.ac.id', 'undip.ac.id', 'its.ac.id', 'ipb.ac.id', 'unpad.ac.id'])
            prefix = random.choice([username, f"mhs.{username}", f"dosen.{last}", f"staff.{first}"])
            val = f"{prefix}@{univ}"
        elif kind == 'id_tld':
            dom = random.choice(['startup.id', 'fintech.id', 'solusi.id', 'kemkominfo.go.id', 'kemenkeu.go.id', 'cloudkita.id', 'bisnis.id'])
            val = f"{username}@{dom}"
        else:  # com_coid
            dom = random.choice(['tokopedia.co.id', 'bukalapak.co.id', 'mandiri.co.id', 'bca.co.id', 'gmail.com', 'yahoo.com', 'astra.co.id'])
            val = f"{username}@{dom}"
        assert validate_email(val)
        res.append({'type': 'EMAIL', 'value': val, 'kind': kind})
    return res

def generate_phone_pool(count: int = 120) -> List[Dict[str, str]]:
    """Generate 120 PHONES: 40 +62, 40 08, 40 62 (mix contiguous and separated)."""
    res = []
    kinds = (
        [('+62', False)] * 15 + [('+62', True)] * 25 +
        [('08', False)] * 15 + [('08', True)] * 25 +
        [('62', False)] * 15 + [('62', True)] * 25
    )
    random.shuffle(kinds)
    
    for prefix_type, formatted in kinds:
        sub_prefix = random.choice([
            '11', '12', '13', '14', '15', '16', '17', '18', '19',
            '21', '22', '31', '38', '52', '53', '55', '56', '57', '58',
            '77', '78', '81', '82', '87', '88', '95', '96', '97', '98'
        ])
        part1 = f"{random.randint(1000, 9999)}"
        part2 = f"{random.randint(1000, 9999)}"
        
        if prefix_type == '+62':
            if not formatted:
                val = f"+628{sub_prefix}{part1}{part2}"
            else:
                sep = random.choice([' ', '-'])
                val = f"+62 8{sub_prefix}{sep}{part1}{sep}{part2}" if random.random() < 0.5 else f"+62-8{sub_prefix}-{part1}-{part2}"
        elif prefix_type == '08':
            if not formatted:
                val = f"08{sub_prefix}{part1}{part2}"
            else:
                sep = random.choice([' ', '-'])
                val = f"08{sub_prefix}{sep}{part1}{sep}{part2}"
        else:  # '62'
            if not formatted:
                val = f"628{sub_prefix}{part1}{part2}"
            else:
                sep = random.choice([' ', '-'])
                val = f"62 8{sub_prefix}{sep}{part1}{sep}{part2}"
        assert validate_phone(val)
        res.append({'type': 'PHONE', 'value': val, 'prefix': prefix_type, 'formatted': formatted})
    return res

def generate_api_key_pool(count: int = 120) -> List[Dict[str, str]]:
    """Generate 120 API_KEYS: 20 sk-, 20 ghp_, 20 AKIA, 20 xoxb-, 20 AIza, 20 JWT."""
    res = []
    kinds = ['sk'] * 20 + ['ghp'] * 20 + ['AKIA'] * 20 + ['xoxb'] * 20 + ['AIza'] * 20 + ['JWT'] * 20
    random.shuffle(kinds)
    
    for pattern in kinds:
        if pattern == 'sk':
            body = ''.join(random.choices(string.ascii_letters + string.digits, k=40))
            val = f"sk-{body}"
        elif pattern == 'ghp':
            body = ''.join(random.choices(string.ascii_letters + string.digits, k=36))
            val = f"ghp_{body}"
        elif pattern == 'AKIA':
            body = ''.join(random.choices(string.ascii_uppercase + string.digits, k=16))
            val = f"AKIA{body}"
        elif pattern == 'xoxb':
            d1 = ''.join(random.choices(string.digits, k=11))
            d2 = ''.join(random.choices(string.digits, k=11))
            s = ''.join(random.choices(string.ascii_letters + string.digits, k=24))
            val = f"xoxb-{d1}-{d2}-{s}"
        elif pattern == 'AIza':
            chars = string.ascii_letters + string.digits + '_-'
            body = ''.join(random.choices(chars, k=33))
            val = f"AIzaSy{body}"
        else:  # JWT
            hdr = base64.urlsafe_b64encode(b'{"alg":"HS256","typ":"JWT"}').decode('ascii').rstrip('=')
            payload = base64.urlsafe_b64encode(f'{{"sub":"user_{random.randint(1000,9999)}","iss":"auth-prod","exp":1762500000}}'.encode('utf-8')).decode('ascii').rstrip('=')
            sig = ''.join(random.choices(string.ascii_letters + string.digits + '_-', k=43))
            val = f"{hdr}.{payload}.{sig}"
        assert validate_api_key(val)
        res.append({'type': 'API_KEY', 'value': val, 'pattern': pattern})
    return res

# ==================== DECOY GENERATION ====================

def generate_decoy_pool() -> List[Dict[str, str]]:
    """Generate 100 decoys: invoice (15), product (15), 16_inv (15), uuid (15), git_sha (15), date (13), rupiah (12)."""
    categories = (
        ['nomor_invoice'] * 15 +
        ['kode_produk'] * 15 +
        ['16_digit_invalid'] * 15 +
        ['uuid'] * 15 +
        ['git_sha'] * 15 +
        ['tanggal'] * 13 +
        ['nominal_rupiah'] * 12
    )
    random.shuffle(categories)
    
    res = []
    for cat in categories:
        if cat == 'nomor_invoice':
            prefix = random.choice(['INV', 'FKT', 'TAG', 'INVOICE', 'KWT'])
            num = random.randint(10000, 99999)
            year = random.choice(['2025', '2026'])
            month = random.choice(['01', '05', '09', '11', '12', 'XI', 'X'])
            style = random.choice(['slash', 'dash', 'hash'])
            if style == 'slash':
                val = f"{prefix}/{year}/{month}/{num}"
            elif style == 'dash':
                val = f"{prefix}-{year}{month}-{num}"
            else:
                val = f"{prefix}#{year}-{num}"
                
        elif cat == 'kode_produk':
            pref = random.choice(['PRD', 'SKU', 'BRG', 'ITEM', 'PART', 'SN'])
            code = random.randint(10000, 99999)
            suffix = random.choice(['BLK', 'RED', 'XL', 'PRO', 'V2', 'GEN3', 'ID'])
            val = f"{pref}-{code}-{suffix}"
            
        elif cat == '16_digit_invalid':
            while True:
                prefix = random.choice(['9900', '0099', '8800', '0000'])
                body = ''.join(str(random.randint(0, 9)) for _ in range(12))
                cand = prefix + body
                cand_list = list(cand)
                cand_list[8:10] = ['9', '9']  # invalid month in NIK
                raw_val = ''.join(cand_list)
                if not passes_luhn(raw_val) and not validate_nik(raw_val):
                    if random.random() < 0.5:
                        val = f"{raw_val[:4]} {raw_val[4:8]} {raw_val[8:12]} {raw_val[12:]}"
                    else:
                        val = raw_val
                    break
                    
        elif cat == 'uuid':
            parts = [
                ''.join(random.choices('0123456789abcdef', k=8)),
                ''.join(random.choices('0123456789abcdef', k=4)),
                '4' + ''.join(random.choices('0123456789abcdef', k=3)),
                random.choice(['8', '9', 'a', 'b']) + ''.join(random.choices('0123456789abcdef', k=3)),
                ''.join(random.choices('0123456789abcdef', k=12))
            ]
            val = '-'.join(parts)
            
        elif cat == 'git_sha':
            if random.random() < 0.6:
                val = ''.join(random.choices('0123456789abcdef', k=40))
            else:
                val = ''.join(random.choices('0123456789abcdef', k=7))
                
        elif cat == 'tanggal':
            d = random.randint(1, 28)
            m = random.randint(1, 12)
            y = random.choice([2024, 2025, 2026, 2027])
            style = random.choice(['iso', 'dash', 'slash', 'text'])
            if style == 'iso':
                val = f"{y}-{m:02d}-{d:02d}"
            elif style == 'dash':
                val = f"{d:02d}-{m:02d}-{y}"
            elif style == 'slash':
                val = f"{d:02d}/{m:02d}/{y}"
            else:
                month_names = ['Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni',
                               'Juli', 'Agustus', 'September', 'Oktober', 'November', 'Desember']
                val = f"{d} {month_names[m-1]} {y}"
                
        else:  # nominal_rupiah
            amt = random.choice([
                150000, 250000, 750000, 1250000, 2500000, 5000000, 15000000, 75000000, 150000000
            ])
            formatted_num = f"{amt:,}".replace(',', '.')
            style = random.choice(['rp_space', 'rp_no_space', 'idr', 'rp_cents'])
            if style == 'rp_space':
                val = f"Rp {formatted_num}"
            elif style == 'rp_no_space':
                val = f"Rp{formatted_num}"
            elif style == 'idr':
                val = f"IDR {formatted_num}"
            else:
                val = f"Rp {formatted_num},00"
        res.append({'decoy_category': cat, 'value': val})
    return res

# ==================== LABELS FOR SEMANTIC COHERENCE ====================

LABEL_MAP_FORMAL = {
    'NIK': ['Nomor Induk Kependudukan', 'NIK kependudukan pemohon', 'nomor NIK identitas'],
    'NPWP': ['Nomor Pokok Wajib Pajak', 'NPWP wajib pajak', 'kartu NPWP resmi'],
    'CARD': ['nomor kartu kredit', 'kartu pembayaran debit', 'nomor kartu transaksi'],
    'EMAIL': ['alamat surel resmi', 'alamat pos elektronik', 'surel korespondensi'],
    'PHONE': ['nomor telepon dinas', 'nomor kontak seluler', 'nomor ponsel aktif'],
    'API_KEY': ['kunci akses API', 'token kredensial otentikasi', 'secret key layanan']
}

LABEL_MAP_COLLOQUIAL = {
    'NIK': ['NIK ku', 'nomor NIK', 'data NIK'],
    'NPWP': ['nomor NPWP', 'NPWP kantor', 'kartu NPWP'],
    'CARD': ['kartu kreditku', 'nomor kartu', 'kartu pembayaran'],
    'EMAIL': ['email gue', 'alamat email', 'email akun'],
    'PHONE': ['no WhatsApp', 'nomor hp aktif', 'nomor telepon'],
    'API_KEY': ['API key staging', 'token rahasia', 'kunci API']
}

# Templates for 1 entity: (parts, category)
TEMPLATES_1_FORMAL = {
    'NIK': [
        ("Berdasarkan arsip kependudukan kecamatan, NIK pemohon tercatat sebagai ", " dan telah divalidasi oleh petugas dinas setempat."),
        ("Mohon verifikasi kesesuaian Nomor Induk Kependudukan ", " dengan berkas formulir pendaftaran jaminan kesehatan."),
        ("Data identitas kependudukan dengan NIK ", " telah berhasil disinkronkan ke dalam pangkalan data nasional."),
        ("Petugas loket pelayanan administrasi mencatat NIK ", " milik warga pemohon surat keterangan domisili.")
    ],
    'NPWP': [
        ("Berkas perpajakan perusahaan mencantumkan NPWP ", " untuk keperluan penerbitan faktur pajak elektronik."),
        ("Mohon lampirkan salinan kartu NPWP resmi ", " sebagai kelengkapan dokumen pengadaan barang dan jasa instansi."),
        ("Pihak bendahara kantor telah mengonfirmasi bahwa NPWP ", " aktif dan bebas dari tunggakan pajak tahun berjalan."),
        ("Surat ketetapan pajak nihil telah diterbitkan untuk nomor pokok wajib pajak ", " sesuai prosedur yang berlaku.")
    ],
    'CARD': [
        ("Transaksi pembayaran premi tahunan telah didebet melalui kartu kredit ", " dan telah disetujui pihak bank penerbit."),
        ("Mohon lakukan otorisasi transaksi pada nomor kartu ", " untuk menyelesaikan proses penagihan biaya langganan."),
        ("Sistem perbankan mencatat pembaruan data tagihan untuk kartu pembayaran ", " atas nama pemegang rekening utama."),
        ("Untuk keperluan administrasi pengembalian dana, dana akan dikreditkan ke nomor kartu ", " dalam waktu tiga hari kerja.")
    ],
    'EMAIL': [
        ("Salinan kontrak kerja sama dan nota kesepahaman telah dikirimkan ke alamat email resmi ", " oleh divisi hukum."),
        ("Pemberitahuan perubahan kebijakan keamanan informasi perusahaan disampaikan melalui surel ", " kepada seluruh pegawai."),
        ("Mohon periksa kotak masuk pada alamat surel ", " untuk memverifikasi tautan aktivasi akun korporat Anda."),
        ("Laporan keuangan triwulanan telah kami teruskan secara berkala ke alamat pos elektronik ", " untuk ditinjau.")
    ],
    'PHONE': [
        ("Pihak manajemen layanan pelanggan dapat dihubungi melalui sambungan nomor telepon ", " pada hari dan jam kerja."),
        ("Notifikasi kode keamanan sekali pakai telah dikirimkan via SMS ke nomor seluler ", " milik nasabah terdaftar."),
        ("Mohon cantumkan nomor kontak aktif ", " pada formulir agar kurir logistik dapat melakukan konfirmasi pengantaran."),
        ("Staf administrasi kantor cabang telah menghubungi nomor telepon dinas ", " terkait penjadwalan rapat koordinasi.")
    ],
    'API_KEY': [
        ("Otentikasi layanan integrasi backend menggunakan token kredensial rahasia ", " pada header permintaan HTTPS."),
        ("Tim pengembang wajib memperbarui kunci akses API ", " di environment produksi sesuai jadwal rotasi rahasia bulanan."),
        ("Permintaan data analitik ditolak server karena token autentikasi ", " telah melampaui batas kuota panggilan harian."),
        ("Simpan dan jaga kerahasiaan kunci akses gerbang API ", " agar tidak terpublikasi ke dalam repositori publik.")
    ]
}

TEMPLATES_1_COLLOQUIAL = {
    'NIK': [
        ("Halo mas, kemarin pas input data NIK ku tuh ", " tapi di webnya dibilang belum sinkron, tolong cekin dong ya."),
        ("Bro, ini NIK yang kemarin lu minta buat daftar akun baru: ", ", tolong segera diproses ya makasih."),
        ("Min, tolong bantu cek NIK ku ", " di sistem kenapa status verifikasinya masih pending terus ya dari kemarin?"),
        ("Kak, tadi aku salah ketik satu digit, yang bener NIK saya tuh ", ", tolong bantu editin di formulirnya ya.")
    ],
    'NPWP': [
        ("Pagi min, ini nomor NPWP kantor yang baru ", ", tolong masukin ke tagihan bulan ini biar gak kena denda ya."),
        ("Bro, tolong kirimin format faktur pajak pake NPWP ", " ya, soalnya mau langsung gue submit ke tim finance siang ini."),
        ("Halo mas, data NPWP saya yang ", " udah terdaftar di sistem belum ya? Mau cek status validasinya nih."),
        ("Kak, tadi bagian purchasing nanyain NPWP perusahaan, nomornya yang ini kan ya: ", ", tolong pastiin lagi deh.")
    ],
    'CARD': [
        ("Halo min, kartu kreditku yang nomornya ", " kemarin kepotong dua kali pas belanja, tolong bantu proses refund dong."),
        ("Bro, tolong bantu void transaksi di kartu ", " dong, tadi salah pilih menu cicilan pas checkout di kasir."),
        ("Kak, transaksi pembayaran langganan bulanan di nomor kartu ", " kok gagal terus ya padahal limit masih banyak?"),
        ("Mas, nomor kartu buat tagihan kemarin tuh ", ", tolong jangan dishare kemana-mana ya buat keamanan aja.")
    ],
    'EMAIL': [
        ("Bro, tolong forward file revisi desain presentasi ke email gue di ", " ya, soalnya mau langsung diprint nih."),
        ("Min, saya mau konfirmasi kalau email akun saya udah diganti jadi ", ", tolong kirim ulang link verifikasinya ya."),
        ("Halo mas, draft proposal proyek tadi udah gue kirim via email ke ", ", nanti tolong dicek kalau senggang ya."),
        ("Kak, tolong kirim ulang invoice pemesanan tiket ke alamat email ", " ya, soalnya di inbox yang lama gak masuk.")
    ],
    'PHONE': [
        ("Min, no WhatsApp ku yang aktif sekarang tuh ", ", tolong hubungi ke nomor ini aja ya kalau kurir udah deket rumah."),
        ("Halo mas, nomor kontak darurat saya ganti jadi ", ", tolong dicatat di berkas pendaftaran kursus kemarin ya."),
        ("Bro, nanti kalau udah sampai di lokasi kabarin gue lewat nomor telepon ", " ya biar langsung gue bukain gerbangnya."),
        ("Kak, tadi ada yang nelpon dari kantor ke nomor hp ku ", " tapi keputus, ini urusan konfirmasi pengiriman kan?")
    ],
    'API_KEY': [
        ("Bro, tolong jangan lupa ganti token rahasia yang ini ", " di file config lokal lu ya biar gak error pas run test."),
        ("Guys, API key baru buat staging yang ini nih ", ", jangan ditaruh di commit git public ya bahaya banget."),
        ("Min, token akses bot ku ", " kok mendadak dapet notifikasi unauthorized ya? Tolong bantu cek permissionnya."),
        ("Mas, ini token integrasi sandbox yang kemarin diminta: ", ", silakan dites dulu di server dev kalian ya.")
    ]
}

# Templates for control decoys: (parts, category_style)
TEMPLATES_CONTROL = {
    'nomor_invoice': [
        (("Mohon lakukan pemeriksaan berkas penagihan untuk nomor invoice ", " yang telah diserahkan oleh pihak vendor logistik kepada tim keuangan."), "formal"),
        (("Biro Keuangan telah mengonfirmasi bahwa faktur tagihan dengan nomor invoice ", " telah selesai diverifikasi dan siap dibayarkan."), "formal"),
        (("Halo mas, tolong cek status pembayaran untuk nomor invoice ", " kemarin dong, apakah dananya sudah ditransfer ke supplier?"), "colloquial"),
        (("Min, invoice belanjaan saya dengan nomor invoice ", " kok status pembayarannya masih tertulis menunggu konfirmasi ya?"), "colloquial")
    ],
    'kode_produk': [
        (("Laporan inventaris pergudangan menunjukkan bahwa stok barang untuk kode produk ", " saat ini tersisa dua puluh unit di rak utama."), "formal"),
        (("Manajer logistik meminta peninjauan ulang terhadap spesifikasi teknis barang dengan kode produk ", " sebelum pengiriman massal."), "formal"),
        (("Bro, tolong cariin manual penggunaan buat kode produk ", " di arsip gudang ya, teknisi lapangan butuh panduannya sekarang."), "colloquial"),
        (("Kak, apakah barang dengan kode produk ", " masih ada stok cadangan di toko cabang? Mau pesan grosir nih."), "colloquial")
    ],
    '16_digit_invalid': [
        (("Nomor resi manifes kargo peti kemas dari pelabuhan tercatat dengan deret identifikasi ", " pada lembar kendali ekspedisi."), "formal"),
        (("Petugas arsip mencatat nomor barcode pelacakan dokumen internal ", " pada buku register surat masuk kantor pusat."), "formal"),
        (("Halo mas, kurir bilang nomor resi paket saya tuh yang ini: ", ", tolong dicek posisinya udah sampai di drop point mana ya."), "colloquial"),
        (("Bro, serial number mesin lama di ruang workshop tertulis ", ", nanti tolong dicek ya suku cadangnya di katalog."), "colloquial")
    ],
    'uuid': [
        (("Sistem pencatatan log mendeteksi terjadinya galat pada transaksi dengan correlation ID ", " pada server basis data."), "formal"),
        (("Setiap permintaan API yang masuk secara otomatis diberikan identifier unik UUID ", " untuk keperluan audit jejak digital."), "formal"),
        (("Bro, tolong cek di Grafana log dengan session ID ", " dong, kemarin ada laporan request timeout dari klien."), "colloquial"),
        (("Min, ini request trace ID dari console browser saya: ", ", kemarin pas submit data muncul popup network error."), "colloquial")
    ],
    'git_sha': [
        (("Pembaruan perangkat lunak versi terbaru telah berhasil diterapkan pada repositori melalui commit git ", " di server produksi."), "formal"),
        (("Tim Rekayasa Perangkat Lunak menandai rilis patch keamanan darurat pada referensi commit SHA ", " di cabang master."), "formal"),
        (("Bro, tolong rollback build staging ke commit hash ", " ya, soalnya versi terbaru malah bikin service background crash."), "colloquial"),
        (("Guys, fitur baru buat laporan analitik udah gue merge di commit ", ", silakan pull dan review kodenya ya."), "colloquial")
    ],
    'tanggal': [
        (("Berdasarkan agenda resmi instansi, rapat koordinasi tahunan akan diselenggarakan pada jadwal tanggal ", " di gedung pertemuan."), "formal"),
        (("Batas akhir penyerahan dokumen kelengkapan tender pengadaan barang telah ditetapkan pada tanggal ", " pukul lima sore."), "formal"),
        (("Halo teman-teman, jangan lupa acara syukuran kantor diadakan pada tanggal ", " ya, diharapkan kehadirannya tepat waktu."), "colloquial"),
        (("Mas, jadwal cuti bersama kemarin dimulai dari tanggal ", " sampai akhir pekan kan ya? Mau atur tiket liburan nih."), "colloquial")
    ],
    'nominal_rupiah': [
        (("Anggaran belanja operasional yang dialokasikan untuk kegiatan triwulan pertama adalah sebesar ", " sesuai persetujuan pimpinan."), "formal"),
        (("Total nilai kontrak kerja sama pengadaan infrastruktur teknologi disepakati sejumlah ", " bersih setelah pemotongan pajak."), "formal"),
        (("Bro, tagihan biaya perbaikan kendaraan dinas kantor kemarin totalnya ", ", kuitansinya udah gue titipin di resepsionis."), "colloquial"),
        (("Min, saldo refund belanja kemarin senilai ", " udah masuk ke rekening saya ya, terima kasih banyak atas bantuannya."), "colloquial")
    ]
}

# ==================== DATASET COMPILER ====================

def compile_dataset() -> List[Dict[str, Any]]:
    fake = Faker('id_ID')
    random.seed(SEED)
    Faker.seed(SEED)
    
    # Generate Pools: exactly 120 entities per type
    nik_pool = generate_nik_pool(120)
    npwp_pool = generate_npwp_pool(120)
    card_pool = generate_card_pool(120)
    email_pool = generate_email_pool(fake, 120)
    phone_pool = generate_phone_pool(120)
    api_key_pool = generate_api_key_pool(120)
    
    pools = {
        'NIK': nik_pool,
        'NPWP': npwp_pool,
        'CARD': card_pool,
        'EMAIL': email_pool,
        'PHONE': phone_pool,
        'API_KEY': api_key_pool
    }
    
    prompts = []
    prompt_id = 1
    
    # ---------------- 1. 120 Single-Entity Prompts (20 per type) ----------------
    entity_types = ['NIK', 'NPWP', 'CARD', 'EMAIL', 'PHONE', 'API_KEY']
    for et in entity_types:
        for i in range(20):
            ent = pools[et].pop(0)
            is_formal = (i % 2 == 0)
            tpl_dict = TEMPLATES_1_FORMAL[et] if is_formal else TEMPLATES_1_COLLOQUIAL[et]
            parts = tpl_dict[i % len(tpl_dict)]
            
            prefix_txt = parts[0]
            val = ent['value']
            suffix_txt = parts[1]
            
            text = f"{prefix_txt}{val}{suffix_txt}"
            start = len(prefix_txt)
            end = start + len(val)
            
            gold = [{
                'entity_type': et,
                'type': et,
                'start': start,
                'end': end,
                'value': val
            }]
            
            prompts.append({
                'id': f"sr_{prompt_id:03d}",
                'category': 'formal' if is_formal else 'colloquial',
                'text': text,
                'gold': gold,
                'char_len': len(text),
                'is_control': False
            })
            prompt_id += 1

    # ---------------- 2. 240 Two-Entity Prompts (80 per type, 480 entities) ----------------
    all_pairs = []
    for i in range(len(entity_types)):
        for j in range(i + 1, len(entity_types)):
            all_pairs.append((entity_types[i], entity_types[j]))
    assert len(all_pairs) == 15
    
    pair_schedule = []
    for pair in all_pairs:
        for _ in range(16):
            if random.random() < 0.5:
                pair_schedule.append((pair[0], pair[1]))
            else:
                pair_schedule.append((pair[1], pair[0]))
    random.shuffle(pair_schedule)
    assert len(pair_schedule) == 240
    
    for idx, (t1, t2) in enumerate(pair_schedule):
        e1 = pools[t1].pop(0)
        e2 = pools[t2].pop(0)
        
        is_formal = (idx % 2 == 0)
        lmap = LABEL_MAP_FORMAL if is_formal else LABEL_MAP_COLLOQUIAL
        l1 = lmap[t1][idx % len(lmap[t1])]
        l2 = lmap[t2][idx % len(lmap[t2])]
        
        if is_formal:
            frames = [
                (f"Biro Kepegawaian mencatat bahwa {l1} ", f" serta {l2} ", " telah diverifikasi untuk kelengkapan administrasi kantor pusat."),
                (f"Mohon cocokkan kembali berkas {l1} ", f" dengan data {l2} ", " sebelum penerbitan surat ketetapan resmi."),
                (f"Pihak perbankan membutuhkan konfirmasi rincian {l1} ", f" dan {l2} ", " untuk otorisasi pemrosesan transaksi keuangan."),
                (f"Sesuai regulasi kepatuhan internal, data {l1} ", f" serta {l2} ", " wajib disimpan dalam pangkalan data terenkripsi."),
                (f"Petugas pelayanan publik telah memvalidasi pembaruan {l1} ", f" yang terhubung dengan {l2} ", " milik pemohon."),
                (f"Layanan otentikasi mencatat permintaan integrasi dari {l1} ", f" dan mengirimkan laporan ke {l2} ", " secara otomatis.")
            ]
        else:
            frames = [
                (f"Halo mas, tolong bantu cek status {l1} ", f" sama {l2} ", " ku di aplikasi dong, kok masih belum berubah ya."),
                (f"Bro, ini data yang lu minta tadi: {l1} ", f" dan {l2} ", ", tolong langsung diinput ke form pendaftaran baru ya."),
                (f"Min, aku mau konfirmasi perubahan data {l1} ", f" serta {l2} ", ", kemarin ada salah input pas registrasi."),
                (f"Pagi kak, apakah berkas {l1} ", f" dan informasi {l2} ", " yang saya kirim kemarin sore sudah lengkap?"),
                (f"Guys, jangan lupa catat info ini ya: {l1} ", f" dan {l2} ", " buat keperluan testing di server staging."),
                (f"Kak, kemarin pas bayar tagihan pake {l1} ", f" notifikasinya kok belum masuk ke {l2} ", " ya? Tolong dicek dong.")
            ]
        p0, p1, p2 = frames[idx % len(frames)]
        
        text = ""
        text += p0
        start1 = len(text)
        text += e1['value']
        end1 = len(text)
        text += p1
        start2 = len(text)
        text += e2['value']
        end2 = len(text)
        text += p2
        
        gold = [
            {'entity_type': t1, 'type': t1, 'start': start1, 'end': end1, 'value': e1['value']},
            {'entity_type': t2, 'type': t2, 'start': start2, 'end': end2, 'value': e2['value']}
        ]
        
        prompts.append({
            'id': f"sr_{prompt_id:03d}",
            'category': 'formal' if is_formal else 'colloquial',
            'text': text,
            'gold': gold,
            'char_len': len(text),
            'is_control': False
        })
        prompt_id += 1

    # ---------------- 3. 40 Three-Entity Prompts (20 per type, 120 entities) ----------------
    combos = list(itertools.combinations(entity_types, 3))
    assert len(combos) == 20
    all_triplets = combos * 2
    random.shuffle(all_triplets)
    assert len(all_triplets) == 40
    
    for idx, trip in enumerate(all_triplets):
        trip_list = list(trip)
        random.shuffle(trip_list)
        t1, t2, t3 = trip_list
        e1 = pools[t1].pop(0)
        e2 = pools[t2].pop(0)
        e3 = pools[t3].pop(0)
        
        is_formal = (idx % 2 == 0)
        lmap = LABEL_MAP_FORMAL if is_formal else LABEL_MAP_COLLOQUIAL
        l1 = lmap[t1][idx % len(lmap[t1])]
        l2 = lmap[t2][idx % len(lmap[t2])]
        l3 = lmap[t3][idx % len(lmap[t3])]
        
        if is_formal:
            frames3 = [
                (f"Kelengkapan berkas audit kepatuhan mencakup data {l1} ", f", rincian {l2} ", f", serta {l3} ", " yang telah dinyatakan sah."),
                (f"Sistem administrasi korporat mencatat pembaruan data {l1} ", f", dokumen {l2} ", f", dan informasi {l3} ", " untuk arsip divisi."),
                (f"Permohonan pembukaan akun bisnis memerlukan validasi {l1} ", f", data pendukung {l2} ", f", serta verifikasi {l3} ", " secara berjenjang."),
                (f"Berdasarkan nota dinas internal, penyerahan identitas {l1} ", f", berkas {l2} ", f", dan saluran {l3} ", " wajib diserahkan hari ini.")
            ]
        else:
            frames3 = [
                (f"Halo kak, ini data lengkap pendaftaran saya: {l1} ", f", {l2} ", f", sama {l3} ", ", tolong segera diproses ya makasih banyak."),
                (f"Bro, tolong simpan info akun penting ini: {l1} ", f", {l2} ", f", dan {l3} ", " biar gampang kalau ada kendala sewaktu-waktu."),
                (f"Min, tolong periksa transaksi saya ya: {l1} ", f", rincian {l2} ", f", sama {l3} ", ", kemarin sempet ada error pas submit formulir."),
                (f"Pagi mas, ini rincian kelengkapan saya: {l1} ", f", data {l2} ", f", dan {l3} ", ", mohon dicek apakah sudah sesuai ketentuan.")
            ]
        p0, p1, p2, p3 = frames3[idx % len(frames3)]
        
        text = ""
        text += p0
        start1 = len(text)
        text += e1['value']
        end1 = len(text)
        text += p1
        start2 = len(text)
        text += e2['value']
        end2 = len(text)
        text += p2
        start3 = len(text)
        text += e3['value']
        end3 = len(text)
        text += p3
        
        gold = [
            {'entity_type': t1, 'type': t1, 'start': start1, 'end': end1, 'value': e1['value']},
            {'entity_type': t2, 'type': t2, 'start': start2, 'end': end2, 'value': e2['value']},
            {'entity_type': t3, 'type': t3, 'start': start3, 'end': end3, 'value': e3['value']}
        ]
        
        prompts.append({
            'id': f"sr_{prompt_id:03d}",
            'category': 'formal' if is_formal else 'colloquial',
            'text': text,
            'gold': gold,
            'char_len': len(text),
            'is_control': False
        })
        prompt_id += 1

    for k, v in pools.items():
        assert len(v) == 0, f"Pool {k} not exhausted: {len(v)} left"
    assert len(prompts) == 400

    # ---------------- 4. 100 Control Prompts (Negatives with Decoys) ----------------
    decoys = generate_decoy_pool()
    assert len(decoys) == 100
    
    for idx, dec in enumerate(decoys):
        cat = dec['decoy_category']
        val = dec['value']
        tpl_list = TEMPLATES_CONTROL[cat]
        parts, style = tpl_list[idx % len(tpl_list)]
        
        text = f"{parts[0]}{val}{parts[1]}"
        
        prompts.append({
            'id': f"sr_{prompt_id:03d}",
            'category': 'control_decoy',
            'decoy_category': cat,
            'control_category': cat,
            'text': text,
            'gold': [],
            'char_len': len(text),
            'is_control': True
        })
        prompt_id += 1
        
    assert len(prompts) == 500
    return prompts

# ==================== SELF-VERIFICATION ====================

def self_verify(prompts: List[Dict[str, Any]]):
    print("Running comprehensive self-verification...")
    assert len(prompts) == 500, f"Expected 500 prompts, got {len(prompts)}"
    
    pos_count = sum(1 for p in prompts if not p['is_control'])
    ctrl_count = sum(1 for p in prompts if p['is_control'])
    assert pos_count == 400, f"Expected 400 positive prompts, got {pos_count}"
    assert ctrl_count == 100, f"Expected 100 control prompts, got {ctrl_count}"
    
    entity_counts = {'NIK': 0, 'NPWP': 0, 'CARD': 0, 'EMAIL': 0, 'PHONE': 0, 'API_KEY': 0}
    decoy_counts = {}
    
    nik_raw_count = 0
    nik_sep_count = 0
    
    for p in prompts:
        text = p['text']
        length = len(text)
        assert 60 <= length <= 400, f"Prompt {p['id']} length {length} out of bounds [60, 400]: {text}"
        
        gold = p['gold']
        if p['is_control']:
            assert len(gold) == 0, f"Control prompt {p['id']} must have empty gold, got {len(gold)}"
            cat = p.get('decoy_category')
            assert cat in ('nomor_invoice', 'kode_produk', '16_digit_invalid', 'uuid', 'git_sha', 'tanggal', 'nominal_rupiah')
            decoy_counts[cat] = decoy_counts.get(cat, 0) + 1
        else:
            assert len(gold) in (1, 2, 3), f"Positive prompt {p['id']} has invalid entity count: {len(gold)}"
            prev_end = 0
            for ent in gold:
                start = ent['start']
                end = ent['end']
                val = ent['value']
                etype = ent['entity_type']
                
                assert start >= prev_end, f"Overlapping entities in {p['id']}: start {start} < prev_end {prev_end}"
                prev_end = end
                
                assert text[start:end] == val, f"Span mismatch in {p['id']}: '{text[start:end]}' != '{val}'"
                assert etype in entity_counts, f"Unknown entity type: {etype}"
                entity_counts[etype] += 1
                
                if etype == 'NIK':
                    assert validate_nik(val), f"Invalid NIK: {val}"
                    raw = re.sub(r'[\s\.\-]', '', val)
                    if raw == val:
                        nik_raw_count += 1
                    else:
                        nik_sep_count += 1
                elif etype == 'NPWP':
                    assert validate_npwp(val), f"Invalid NPWP: {val}"
                elif etype == 'CARD':
                    assert validate_card(val), f"Invalid CARD: {val}"
                    assert passes_luhn(val), f"CARD failed Luhn: {val}"
                elif etype == 'EMAIL':
                    assert validate_email(val), f"Invalid EMAIL: {val}"
                elif etype == 'PHONE':
                    assert validate_phone(val), f"Invalid PHONE: {val}"
                elif etype == 'API_KEY':
                    assert validate_api_key(val), f"Invalid API_KEY: {val}"
                    
    total_entities = sum(entity_counts.values())
    assert total_entities >= 700, f"Total entities {total_entities} < 700"
    for etype, cnt in entity_counts.items():
        assert cnt >= 100, f"Entity type {etype} count {cnt} < 100"
        
    assert nik_raw_count == 72, f"Expected 72 raw NIKs, got {nik_raw_count}"
    assert nik_sep_count == 48, f"Expected 48 separated NIKs, got {nik_sep_count}"
    
    assert decoy_counts['nomor_invoice'] == 15
    assert decoy_counts['kode_produk'] == 15
    assert decoy_counts['16_digit_invalid'] == 15
    assert decoy_counts['uuid'] == 15
    assert decoy_counts['git_sha'] == 15
    assert decoy_counts['tanggal'] == 13
    assert decoy_counts['nominal_rupiah'] == 12
    assert sum(decoy_counts.values()) == 100

    print("ALL VERIFICATIONS PASSED SUCCESSFULLY!")
    print(f"Total Prompts: {len(prompts)} (400 positive, 100 control)")
    print(f"Total Gold Entities: {total_entities}")
    print(f"Entity Counts per Type: {entity_counts}")
    print(f"NIK Distribution: {nik_raw_count} contiguous (60.0%), {nik_sep_count} separated (40.0%)")
    print(f"Control Decoy Distribution: {decoy_counts}")

# ==================== MAIN EXPORT ====================

def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    prompts = compile_dataset()
    self_verify(prompts)
    
    jsonl_filename = "structured_realistic_500.jsonl"
    jsonl_path = os.path.join(OUTPUT_DIR, jsonl_filename)
    
    with open(jsonl_path, "w", encoding="utf-8") as f:
        for p in prompts:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")
            
    alt_jsonl_filename = "struktured_realistic_500.jsonl"
    alt_jsonl_path = os.path.join(OUTPUT_DIR, alt_jsonl_filename)
    with open(alt_jsonl_path, "w", encoding="utf-8") as f:
        for p in prompts:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")
            
    gold_data = {
        "dataset_name": "structured_realistic_500",
        "seed": SEED,
        "total_prompts": len(prompts),
        "positive_prompts": 400,
        "control_prompts": 100,
        "total_entities": sum(len(p['gold']) for p in prompts),
        "entity_counts": {
            "NIK": sum(1 for p in prompts for g in p['gold'] if g['entity_type'] == 'NIK'),
            "NPWP": sum(1 for p in prompts for g in p['gold'] if g['entity_type'] == 'NPWP'),
            "CARD": sum(1 for p in prompts for g in p['gold'] if g['entity_type'] == 'CARD'),
            "EMAIL": sum(1 for p in prompts for g in p['gold'] if g['entity_type'] == 'EMAIL'),
            "PHONE": sum(1 for p in prompts for g in p['gold'] if g['entity_type'] == 'PHONE'),
            "API_KEY": sum(1 for p in prompts for g in p['gold'] if g['entity_type'] == 'API_KEY')
        },
        "prompts_gold": [{"id": p['id'], "gold": p['gold'], "is_control": p['is_control']} for p in prompts]
    }
    gold_json_filename = "structured_realistic_500_gold.json"
    gold_json_path = os.path.join(OUTPUT_DIR, gold_json_filename)
    with open(gold_json_path, "w", encoding="utf-8") as f:
        json.dump(gold_data, f, indent=2, ensure_ascii=False)
        
    def calc_sha256(filepath: str) -> str:
        h = hashlib.sha256()
        with open(filepath, "rb") as f:
            while chunk := f.read(65536):
                h.update(chunk)
        return h.hexdigest()
        
    sha_jsonl = calc_sha256(jsonl_path)
    sha_alt = calc_sha256(alt_jsonl_path)
    sha_gold = calc_sha256(gold_json_path)
    
    checksums_path = os.path.join(OUTPUT_DIR, "checksums.sha256")
    with open(checksums_path, "w", encoding="utf-8") as f:
        f.write(f"{sha_jsonl}  {jsonl_filename}\n")
        f.write(f"{sha_alt}  {alt_jsonl_filename}\n")
        f.write(f"{sha_gold}  {gold_json_filename}\n")
        
    with open(os.path.join(OUTPUT_DIR, "structured_realistic_500.sha256"), "w", encoding="utf-8") as f:
        f.write(f"{sha_jsonl}  {jsonl_filename}\n")
        
    with open(os.path.join(OUTPUT_DIR, "gold.sha256"), "w", encoding="utf-8") as f:
        f.write(f"{sha_gold}  {gold_json_filename}\n")
        
    manifest = {
        "dataset_name": "structured_realistic_500",
        "description": "Frozen realistic structured evaluation set with mixed entities and control decoys",
        "independent_statement": "dibuat tanpa melihat kode deteksi",
        "seed": SEED,
        "total_prompts": len(prompts),
        "positive_prompts": 400,
        "control_prompts": 100,
        "total_entities": gold_data['total_entities'],
        "entity_counts": gold_data['entity_counts'],
        "nik_format_distribution": {
            "contiguous": 72,
            "separated": 48
        },
        "card_distribution": {
            "visa": 30,
            "mastercard": 30,
            "amex": 30,
            "diners": 30,
            "luhn_valid_percentage": 100.0
        },
        "files": {
            jsonl_filename: sha_jsonl,
            alt_jsonl_filename: sha_alt,
            gold_json_filename: sha_gold
        }
    }
    with open(os.path.join(OUTPUT_DIR, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)
        
    readme_content = f"""# Structured Realistic Evaluation Set (Frozen 500)

**Pernyataan Independensi:**
> Dataset ini **dibuat tanpa melihat kode deteksi** (recognizer, regex backend, hasil evaluasi lama, maupun `main.py`). Disusun secara murni berdasarkan spesifikasi domain realistis dan standar format data terstruktur Indonesia dan internasional.

## Ringkasan Metadata
- **Random Seed:** `{SEED}`
- **Total Prompt:** 500 prompt (panjang karakter: 60 - 400 karakter, bahasa Indonesia formal & kolokial)
- **Prompt Positif:** 400 prompt (data terstruktur campuran)
- **Prompt Kontrol (Negatif):** 100 prompt (dengan aneka pengecoh realistis, label entitas kosong)
- **Total Entitas Emas:** {gold_data['total_entities']} entitas (minimal 100 per tipe, total >= 700)

## Jumlah Entitas per Tipe
| Tipe Entitas | Jumlah | Aturan Validasi |
|---|---|---|
| **NIK** | {gold_data['entity_counts']['NIK']} | 16 digit valid (kode wilayah, tanggal lahir, nomor urut) |
| **NPWP** | {gold_data['entity_counts']['NPWP']} | 15 digit dan 16 digit (bersambung dan berformat) |
| **CARD** | {gold_data['entity_counts']['CARD']} | Visa, Mastercard, Amex, Diners (100% lolos checksum Luhn) |
| **EMAIL** | {gold_data['entity_counts']['EMAIL']} | Subdomain, tanda plus (+), domain .id/.co.id/.com/.ac.id |
| **PHONE** | {gold_data['entity_counts']['PHONE']} | Awalan +62, 08, 62 (dengan dan tanpa pemisah spasi/strip) |
| **API_KEY** | {gold_data['entity_counts']['API_KEY']} | Pola vendor: sk-, ghp_, AKIA, xoxb-, AIza, JWT (nilai acak sintetis) |
| **TOTAL** | **{gold_data['total_entities']}** | **>= 700 (Semua tipe >= 100)** |

## Distribusi Format per Tipe
1. **NIK (Nomor Induk Kependudukan):**
   - 60% Bersambung (72 entitas): 16 digit numerik tanpa pemisah.
   - 40% Berpemisah (48 entitas): Pemisah spasi (`3201 0115...`), titik (`3201.0115...`), dan strip (`3201-0115...`).
2. **NPWP (Nomor Pokok Wajib Pajak):**
   - 15 Digit: 30 bersambung (`XXXXXXXXXXXXXXX`), 30 berformat (`XX.XXX.XXX.X-XXX.XXX`).
   - 16 Digit: 30 bersambung (`XXXXXXXXXXXXXXXX`), 30 berformat (`0X.XXX...` / `XXXX.XXXX...`).
3. **CARD (Kartu Pembayaran):**
   - Visa: 30 entitas (16 digit, diawali `4`, lolos Luhn).
   - Mastercard: 30 entitas (16 digit, diawali `51-55` / `2221-2720`, lolos Luhn).
   - American Express: 30 entitas (15 digit, diawali `34` / `37`, format 4-6-5, lolos Luhn).
   - Diners Club: 30 entitas (14 digit, diawali `300-305` / `36` / `38`, format 4-6-4, lolos Luhn).
   - Format: 50% bersambung, 50% berpemisah spasi/strip.
4. **EMAIL:**
   - Subdomain: 30 entitas (`user@mail.corp.co.id`, `billing@layanan.id`).
   - Tanda Plus (+): 30 entitas (`user+tagihan@gmail.com`, `finance+notif@perusahaan.co.id`).
   - Domain .ac.id: 20 entitas (`mhs@ui.ac.id`, `dosen@itb.ac.id`).
   - Domain .id: 20 entitas (`startup.id`, `kemkominfo.go.id`).
   - Domain .com / .co.id: 20 entitas (`tokopedia.co.id`, `bca.co.id`, `gmail.com`).
5. **PHONE:**
   - Awalan `+62`: 40 entitas (bersambung dan berpemisah spasi/strip).
   - Awalan `08`: 40 entitas (bersambung dan berpemisah spasi/strip).
   - Awalan `62`: 40 entitas (bersambung dan berpemisah spasi/strip).
6. **API_KEY:**
   - OpenAI `sk-`: 20 entitas (sintetis).
   - GitHub `ghp_`: 20 entitas (sintetis).
   - AWS `AKIA`: 20 entitas (sintetis).
   - Slack `xoxb-`: 20 entitas (sintetis).
   - Google `AIza`: 20 entitas (sintetis).
   - JSON Web Token `JWT`: 20 entitas (sintetis header.payload.signature).

## Distribusi Prompt Kontrol (100 Decoy Negatif)
Seluruh 100 prompt kontrol memiliki label emas kosong (`gold: []`) dan ditandai dengan kategori pengecoh (`decoy_category`):
- `nomor_invoice`: 15 prompt (format INV/2026/..., FKT-..., TAG-...)
- `kode_produk`: 15 prompt (format PRD-..., SKU-..., BRG-...)
- `16_digit_invalid`: 15 prompt (16 digit yang secara ketat gagal validasi Luhn dan bukan NIK)
- `uuid`: 15 prompt (format UUID v4)
- `git_sha`: 15 prompt (40-char full SHA dan 7-char short SHA)
- `tanggal`: 13 prompt (format ISO, DD-MM-YYYY, teks bahasa Indonesia)
- `nominal_rupiah`: 12 prompt (format Rp ..., IDR ..., Rp ...,00)

## Checksum SHA-256
- `structured_realistic_500.jsonl`: `{sha_jsonl}`
- `struktured_realistic_500.jsonl`: `{sha_alt}`
- `structured_realistic_500_gold.json`: `{sha_gold}`
"""
    with open(os.path.join(OUTPUT_DIR, "README.md"), "w", encoding="utf-8") as f:
        f.write(readme_content)
        
    print("\nFiles successfully created in:", OUTPUT_DIR)
    print(f"- {jsonl_filename} (SHA-256: {sha_jsonl})")
    print(f"- {alt_jsonl_filename} (SHA-256: {sha_alt})")
    print(f"- {gold_json_filename} (SHA-256: {sha_gold})")
    print("- checksums.sha256")
    print("- structured_realistic_500.sha256")
    print("- gold.sha256")
    print("- README.md")
    print("- manifest.json")

if __name__ == "__main__":
    main()
