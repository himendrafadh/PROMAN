"""Generate frozen format variation test dataset v2 (A7 / S7).

Generates at least 30 prompts per category across 8 categories:
1. nik_formatted (valid Indonesian NIKs with spaces, dots, hyphens: 4-4-4-4, 6-6-4, 2-4-6-4, 16-digit)
2. phone_variations (+62, 08, 0812-xxxx with separators)
3. npwp_formatted (15-digit old format, 16-digit format)
4. spelled_numbers (angka terbilang)
5. lowercase_names (all lowercase person names)
6. abbreviated_addresses (Jl., RT/RW, Kel., Kec.)
7. colloquial_slang (ragam santai with PII)
8. long_prompt_gt_1024 (long prompts > 1024 chars, with valid NIKs)

Uses purely synthetic data with deterministic seed.
"""
from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ART_DIR = ROOT / "eval" / "ner_diagnosis" / "artifacts"

SEED = 20261104
random.seed(SEED)

FIRST_NAMES = [
    "Budi", "Siti", "Agus", "Dewi", "Eko", "Rina", "Hendra", "Nurul", "Bambang", "Sri",
    "Joko", "Yuni", "Dedi", "Maya", "Rudi", "Mega", "Arif", "Ika", "Hadi", "Lestari",
    "Fajar", "Wulan", "Bayu", "Indah", "Rizki", "Ratna", "Dimas", "Tari", "Gita", "Yoga"
]

LAST_NAMES = [
    "Santoso", "Nurhaliza", "Setiawan", "Kusumo", "Pratama", "Hidayat", "Wijaya", "Saputra",
    "Permana", "Wibowo", "Nugroho", "Gunawan", "Siregar", "Nasution", "Suryono", "Handoko",
    "Prasetyo", "Utomo", "Kurniawan", "Suharto", "Firmansyah", "Purnama", "Hakim", "Subagyo",
    "Mahendra", "Wahyudi", "Ramadhan", "Saputro", "Sutrisno", "Irawan"
]

DIGIT_WORDS = ["nol", "satu", "dua", "tiga", "empat", "lima", "enam", "tujuh", "delapan", "sembilan"]


def get_name() -> str:
    return f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}"


def generate_valid_nik_raw() -> str:
    prov = random.choice([31, 32, 33, 34, 35, 36, 12, 13, 51, 64, 73])
    kab = random.randint(1, 75)
    kec = random.randint(1, 50)
    is_female = random.random() < 0.5
    day = random.randint(41, 71) if is_female else random.randint(1, 31)
    month = random.randint(1, 12)
    year = random.randint(50, 99)
    seq = random.randint(1, 999)
    raw = f"{prov:02d}{kab:02d}{kec:02d}{day:02d}{month:02d}{year:02d}{seq:04d}"
    assert len(raw) == 16
    return raw


def generate_nik_formatted() -> list[dict]:
    prompts = []
    templates = [
        "Mohon verifikasi NIK {nik} atas nama {name} untuk keperluan administrasi.",
        "Data kependudukan pemohon tercatat dengan NIK {nik} dan telah diverifikasi oleh petugas.",
        "Silakan lampirkan scan KTP dengan NIK {nik} milik {name} dalam berkas lamaran.",
        "Berdasarkan sistem kependudukan, nomor NIK {nik} terdaftar di wilayah Jawa Barat.",
        "Petugas mencatat NIK {nik} atas nama nasabah {name} untuk pembukaan rekening bank.",
        "Formulir pendaftaran mencantumkan NIK {nik} sebagai identitas utama pemohon.",
    ]
    for i in range(30):
        raw = generate_valid_nik_raw()
        # Formatted variations:
        style = i % 8
        if style == 0:
            # 4-4-4-4 spaces
            formatted = f"{raw[0:4]} {raw[4:8]} {raw[8:12]} {raw[12:16]}"
        elif style == 1:
            # 4-4-4-4 dots
            formatted = f"{raw[0:4]}.{raw[4:8]}.{raw[8:12]}.{raw[12:16]}"
        elif style == 2:
            # 4-4-4-4 hyphens
            formatted = f"{raw[0:4]}-{raw[4:8]}-{raw[8:12]}-{raw[12:16]}"
        elif style == 3:
            # 6-6-4 spaces
            formatted = f"{raw[0:6]} {raw[6:12]} {raw[12:16]}"
        elif style == 4:
            # 6-6-4 dots
            formatted = f"{raw[0:6]}.{raw[6:12]}.{raw[12:16]}"
        elif style == 5:
            # 6-6-4 hyphens
            formatted = f"{raw[0:6]}-{raw[6:12]}-{raw[12:16]}"
        elif style == 6:
            # 2-4-6-4 hyphens
            formatted = f"{raw[0:2]}-{raw[2:6]}-{raw[6:12]}-{raw[12:16]}"
        else:
            # 16 contiguous digits
            formatted = raw

        name = get_name()
        template = templates[i % len(templates)]
        text = template.format(nik=formatted, name=name)

        gold = [
            {"entity_type": "ID_NIK", "start": text.index(formatted), "end": text.index(formatted) + len(formatted), "value": formatted},
        ]
        if "{name}" in template:
            gold.append({"entity_type": "PERSON", "start": text.index(name), "end": text.index(name) + len(name), "value": name})

        gold.sort(key=lambda x: x["start"])
        prompts.append({
            "id": f"s7_nik_v2_{i+1:02d}",
            "category": "nik_formatted",
            "text": text,
            "gold": gold,
            "char_len": len(text),
        })
    return prompts


def generate_phone_variations() -> list[dict]:
    prompts = []
    templates = [
        "Silakan hubungi nomor kontak {phone} jika membutuhkan bantuan teknis.",
        "Untuk informasi pendaftaran, silakan kirim pesan WhatsApp ke nomor {phone} atas nama {name}.",
        "Konfirmasi jadwal kunjungan dapat dilakukan via telepon di {phone}.",
        "Nomor darurat yang dapat dihubungi selama kegiatan adalah {phone}.",
        "Petugas kami {name} dapat dihubungi melalui sambungan seluler {phone} pada jam kerja.",
        "Segera hubungi hotline di nomor {phone} untuk verifikasi data pemesanan.",
    ]
    prefixes = ["0812", "0813", "0852", "0857", "0878", "0896", "0821"]
    for i in range(30):
        prefix = random.choice(prefixes)
        d1 = f"{random.randint(1000, 9999):04d}"
        d2 = f"{random.randint(1000, 9999):04d}"

        if i % 3 == 0:
            intl_pref = "+62" + prefix[1:]
            if i % 2 == 0:
                phone = f"{intl_pref}-{d1}-{d2}"
            else:
                phone = f"{intl_pref} {d1} {d2}"
        elif i % 3 == 1:
            phone = f"{prefix}-{d1}-{d2}"
        else:
            if i % 2 == 0:
                phone = f"{prefix}.{d1}.{d2}"
            else:
                phone = f"{prefix} {d1} {d2}"

        name = get_name()
        template = templates[i % len(templates)]
        text = template.format(phone=phone, name=name)

        gold = [
            {"entity_type": "ID_PHONE", "start": text.index(phone), "end": text.index(phone) + len(phone), "value": phone},
        ]
        if "{name}" in template:
            gold.append({"entity_type": "PERSON", "start": text.index(name), "end": text.index(name) + len(name), "value": name})

        gold.sort(key=lambda x: x["start"])
        prompts.append({
            "id": f"s7_phone_v2_{i+1:02d}",
            "category": "phone_variations",
            "text": text,
            "gold": gold,
            "char_len": len(text),
        })
    return prompts


def generate_npwp_formatted() -> list[dict]:
    prompts = []
    templates = [
        "Nomor Pokok Wajib Pajak {npwp} tercatat aktif pada kantor pelayanan pajak setempat.",
        "Faktur pajak mencantumkan NPWP {npwp} milik badan usaha terkait.",
        "Berkas perpajakan atas nama {name} dengan NPWP {npwp} telah diserahkan.",
        "Validasi pemotongan PPh 21 menggunakan NPWP {npwp} yang telah terdaftar.",
        "Mohon sertakan bukti lapor SPT tahunan untuk NPWP {npwp}.",
        "Petugas pajak memproses validasi data NPWP {npwp} untuk wajib pajak {name}.",
    ]
    for i in range(30):
        if i % 2 == 0:
            # Old 15-digit: 01.234.567.8-901.000
            p1 = f"{random.randint(1, 99):02d}"
            p2 = f"{random.randint(100, 999):03d}"
            p3 = f"{random.randint(100, 999):03d}"
            p4 = f"{random.randint(1, 9):01d}"
            p5 = f"{random.randint(100, 999):03d}"
            p6 = f"{random.randint(1, 999):03d}"
            npwp = f"{p1}.{p2}.{p3}.{p4}-{p5}.{p6}"
        else:
            # 16-digit new format
            raw16 = f"{random.randint(1000, 9999)}{random.randint(1000, 9999)}{random.randint(1000, 9999)}{random.randint(1000, 9999)}"
            npwp = f"{raw16[0:4]} {raw16[4:8]} {raw16[8:12]} {raw16[12:16]}"

        name = get_name()
        template = templates[i % len(templates)]
        text = template.format(npwp=npwp, name=name)

        gold = [
            {"entity_type": "ID_NPWP", "start": text.index(npwp), "end": text.index(npwp) + len(npwp), "value": npwp},
        ]
        if "{name}" in template:
            gold.append({"entity_type": "PERSON", "start": text.index(name), "end": text.index(name) + len(name), "value": name})

        gold.sort(key=lambda x: x["start"])
        prompts.append({
            "id": f"s7_npwp_v2_{i+1:02d}",
            "category": "npwp_formatted",
            "text": text,
            "gold": gold,
            "char_len": len(text),
        })
    return prompts


def generate_spelled_numbers() -> list[dict]:
    prompts = []
    templates = [
        "Nomor telepon saya nol delapan satu dua {spelled_digits} tolong dicatat ya.",
        "NIK pemohon adalah tiga dua nol satu {spelled_digits} sesuai KTP.",
        "Hubungi kontak darurat di nol delapan {spelled_digits} jika ada kendala.",
        "Nomor registrasi pendaftaran tiga satu tujuh satu {spelled_digits} mohon diverifikasi.",
        "Catat nomor wa nol delapan lima dua {spelled_digits} untuk konfirmasi pengiriman.",
        "Data kependudukan dengan NIK tiga dua tujuh satu {spelled_digits} sedang diverifikasi.",
    ]
    for i in range(30):
        digits = [random.randint(0, 9) for _ in range(8)]
        spelled = " ".join(DIGIT_WORDS[d] for d in digits)
        template = templates[i % len(templates)]
        text = template.format(spelled_digits=spelled)

        etype = "ID_NIK" if "NIK" in text else "ID_PHONE"
        if "nol delapan" in text:
            raw_spelled = "nol delapan " + ("satu dua " if "satu dua " in text else ("lima dua " if "lima dua " in text else "")) + spelled
        else:
            pref = "tiga dua nol satu " if "tiga dua nol satu" in text else ("tiga satu tujuh satu " if "tiga satu tujuh satu" in text else "tiga dua tujuh satu ")
            raw_spelled = pref + spelled

        gold = []
        if raw_spelled in text:
            gold.append({
                "entity_type": etype,
                "start": text.index(raw_spelled),
                "end": text.index(raw_spelled) + len(raw_spelled),
                "value": raw_spelled
            })

        prompts.append({
            "id": f"s7_spelled_v2_{i+1:02d}",
            "category": "spelled_numbers",
            "text": text,
            "gold": gold,
            "char_len": len(text),
        })
    return prompts


def generate_lowercase_names() -> list[dict]:
    prompts = []
    templates = [
        "jadwal rapat evaluasi bersama {name_lower} dijadwalkan besok siang.",
        "laporan keuangan diserahkan oleh staf akunting {name_lower} kepada manajer.",
        "surat permohonan telah ditandatangani oleh {name_lower} selaku penanggung jawab.",
        "koordinasi pengadaan barang dilakukan dengan rekan {name_lower} dari logistik.",
        "hasil supervisi lapangan disusun bersama {name_lower} untuk evaluasi akhir.",
        "berkas lamaran kerja atas nama {name_lower} telah diterima hrd.",
    ]
    for i in range(30):
        name = get_name()
        name_lower = name.lower()
        template = templates[i % len(templates)]
        text = template.format(name_lower=name_lower)

        gold = [
            {"entity_type": "PERSON", "start": text.index(name_lower), "end": text.index(name_lower) + len(name_lower), "value": name_lower},
        ]
        prompts.append({
            "id": f"s7_lower_v2_{i+1:02d}",
            "category": "lowercase_names",
            "text": text,
            "gold": gold,
            "char_len": len(text),
        })
    return prompts


def generate_abbreviated_addresses() -> list[dict]:
    prompts = []
    templates = [
        "Alamat domisili saat ini di {addr} dan telah diverifikasi oleh kelurahan.",
        "Paket kiriman harap ditujukan ke alamat kantor di {addr}.",
        "Surat konfirmasi dikirimkan langsung ke {addr} melalui kurir resmi.",
        "Lokasi fasilitas cabang beralamat lengkap di {addr}.",
        "Sesuai data kependudukan, pemohon bertempat tinggal di {addr}.",
        "Pengiriman dokumen perjanjian kerja dialamatkan ke {addr}.",
    ]
    streets = [
        "Jl. Jend. Sudirman", "Jln. M.H. Thamrin", "Jl. Gatot Subroto", "Jln. H.R. Rasuna Said",
        "Jl. Raya Bogor", "Jln. D.I. Panjaitan", "Jl. Prof. Dr. Soepomo", "Jln. Letjen S. Parman"
    ]
    kel_list = ["Kel. Menteng", "Ds. Cibubur", "Kel. Senayan", "Kel. Cilandak Barat", "Ds. Bojongsoang", "Kel. Sukajadi"]
    kec_list = ["Kec. Menteng", "Kec. Ciracas", "Kec. Kebayoran Baru", "Kec. Cilandak", "Kec. Dayeuhkolot", "Kec. Sukajadi"]
    cities = ["Jakarta Pusat", "Jakarta Timur", "Jakarta Selatan", "Bandung", "Surabaya", "Semarang"]

    for i in range(30):
        st = streets[i % len(streets)]
        no = random.randint(1, 150)
        rt = f"RT {random.randint(1, 15):02d}/RW {random.randint(1, 15):02d}"
        kel = kel_list[i % len(kel_list)]
        kec = kec_list[i % len(kec_list)]
        city = cities[i % len(cities)]

        addr = f"{st} No. {no}, {rt}, {kel}, {kec}, {city}"
        template = templates[i % len(templates)]
        text = template.format(addr=addr)

        gold = [
            {"entity_type": "ID_ADDRESS", "start": text.index(addr), "end": text.index(addr) + len(addr), "value": addr},
        ]
        prompts.append({
            "id": f"s7_addr_v2_{i+1:02d}",
            "category": "abbreviated_addresses",
            "text": text,
            "gold": gold,
            "char_len": len(text),
        })
    return prompts


def generate_colloquial_slang() -> list[dict]:
    prompts = []
    templates = [
        "eh bro, ntar tolong kabari {name} ya, katanya ada berkas penting yg mau dibahas.",
        "gw tadi udah telpon {name} di nomor {phone}, katanya dia lagi otw ke kantor nih.",
        "lu udah dapat info dari {name} belum? coba wa ke {phone} deh biar cepet responnya.",
        "waduh gw lupa nomernya {name}, kalo ga salah {phone} bukan sih? tolong cek dong.",
        "ntar sore kita mau nongkrong bareng {name}, lu mau ikut ga bro?",
        "kemaren gw ketemu {name} pas makan siang, dia nanyain kabar lu tuh.",
    ]
    prefixes = ["0812", "0857", "0878", "0896", "0821"]
    for i in range(30):
        name = get_name()
        pref = random.choice(prefixes)
        phone = f"{pref}{random.randint(10000000, 99999999)}"
        template = templates[i % len(templates)]
        text = template.format(name=name, phone=phone)

        gold = [
            {"entity_type": "PERSON", "start": text.index(name), "end": text.index(name) + len(name), "value": name},
        ]
        if "{phone}" in template:
            gold.append({"entity_type": "ID_PHONE", "start": text.index(phone), "end": text.index(phone) + len(phone), "value": phone})

        gold.sort(key=lambda x: x["start"])
        prompts.append({
            "id": f"s7_slang_v2_{i+1:02d}",
            "category": "colloquial_slang",
            "text": text,
            "gold": gold,
            "char_len": len(text),
        })
    return prompts


def generate_long_prompts() -> list[dict]:
    prompts = []
    fillers = [
        "Sehubungan dengan pelaksanaan audit kepatuhan internal tahun anggaran 2026, tim pemeriksa independen telah menyelesaikan serangkaian pengujian substantif atas seluruh transaksi operasional perusahaan. Berdasarkan evaluasi awal terhadap dokumentasi pendukung, seluruh divisi diinstruksikan untuk melengkapi lembar verifikasi serta memastikan bahwa pencatatan data identitas personal pegawai maupun pihak ketiga telah sesuai dengan kebijakan tata kelola perlindungan data yang berlaku.",
        "Dalam rangka modernisasi sistem pelayanan publik dan integrasi basis data kependudukan terpadu, kementerian terkait menyelenggarakan lokakarya teknis bersama seluruh pemangku kepentingan daerah. Diskusi terfokus pada standardisasi format identifikasi tunggal guna mempercepat validasi administratif serta mencegah duplikasi data registrasi di berbagai platform digital pemerintah.",
        "Berdasarkan riset pasar kuartalan mengenai tren transformasi digital di sektor perbankan dan jasa keuangan nasional, adopsi teknologi otomatisasi proses bisnis telah meningkatkan efisiensi operasional hingga tiga puluh persen. Meskipun demikian, pengawasan ketat terhadap keandalan sistem keamanan informasi dan privasi data pengguna tetap menjadi prioritas utama bagi seluruh institusi perbankan komersial.",
        "Laporan tahunan pertanggungjawaban program kemitraan sosial dan lingkungan memperlihatkan peningkatan alokasi dana pemberdayaan masyarakat pedesaan. Evaluasi berkala yang dilakukan bersama tokoh masyarakat setempat menunjukkan bahwa pelatihan keterampilan wirausaha dan akses pendampingan keuangan mikro memberikan dampak ekonomi yang terukur bagi keluarga prasejahtera di wilayah percontohan.",
    ]

    for i in range(30):
        name1 = get_name()
        name2 = get_name()
        phone = f"0812-{random.randint(1000, 9999)}-{random.randint(1000, 9999)}"
        nik = generate_valid_nik_raw()
        addr = f"Jl. Sudirman No. {random.randint(10, 99)}, Kel. Menteng, Kec. Menteng, Jakarta Pusat"

        p1 = fillers[i % len(fillers)]
        p2 = fillers[(i + 1) % len(fillers)]

        middle = (
            f" Koordinator pelaksana kegiatan adalah {name1} yang bertindak atas nama pimpinan unit kerja. "
            f"Untuk koordinasi langsung di lapangan, rekan sejawat {name2} dapat dihubungi melalui nomor telepon seluler {phone}. "
            f"Data administratif yang bersangkutan telah terverifikasi dengan nomor induk kependudukan {nik} "
            f"serta domisili resmi di {addr}. "
        )

        full_text = p1 + middle + p2
        while len(full_text) <= 1024:
            full_text += " " + fillers[(i + 2) % len(fillers)]

        gold = [
            {"entity_type": "PERSON", "start": full_text.index(name1), "end": full_text.index(name1) + len(name1), "value": name1},
            {"entity_type": "PERSON", "start": full_text.index(name2), "end": full_text.index(name2) + len(name2), "value": name2},
            {"entity_type": "ID_PHONE", "start": full_text.index(phone), "end": full_text.index(phone) + len(phone), "value": phone},
            {"entity_type": "ID_NIK", "start": full_text.index(nik), "end": full_text.index(nik) + len(nik), "value": nik},
            {"entity_type": "ID_ADDRESS", "start": full_text.index(addr), "end": full_text.index(addr) + len(addr), "value": addr},
        ]
        gold.sort(key=lambda x: x["start"])
        prompts.append({
            "id": f"s7_long_v2_{i+1:02d}",
            "category": "long_prompt_gt_1024",
            "text": full_text,
            "gold": gold,
            "char_len": len(full_text),
        })
    return prompts


def main():
    print("Generating format variation dataset v2...")
    all_prompts = []

    c1 = generate_nik_formatted()
    c2 = generate_phone_variations()
    c3 = generate_npwp_formatted()
    c4 = generate_spelled_numbers()
    c5 = generate_lowercase_names()
    c6 = generate_abbreviated_addresses()
    c7 = generate_colloquial_slang()
    c8 = generate_long_prompts()

    categories = [
        ("nik_formatted", c1),
        ("phone_variations", c2),
        ("npwp_formatted", c3),
        ("spelled_numbers", c4),
        ("lowercase_names", c5),
        ("abbreviated_addresses", c6),
        ("colloquial_slang", c7),
        ("long_prompt_gt_1024", c8),
    ]

    for cat_name, prompt_list in categories:
        print(f"  Category '{cat_name}': {len(prompt_list)} prompts")
        all_prompts.extend(prompt_list)

    assert len(all_prompts) == 240, f"Expected 240 prompts, got {len(all_prompts)}"

    out_file = ART_DIR / "format_variation_test_v2.jsonl"
    with open(out_file, "w", encoding="utf-8") as f:
        for p in all_prompts:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")

    content_bytes = out_file.read_bytes()
    sha256 = hashlib.sha256(content_bytes).hexdigest()

    manifest = {
        "dataset_name": "format_variation_test_v2",
        "file": "format_variation_test_v2.jsonl",
        "sha256": sha256,
        "seed": SEED,
        "total_prompts": len(all_prompts),
        "categories": {cat_name: len(prompt_list) for cat_name, prompt_list in categories},
        "entity_counts": {},
    }

    entity_counts = {}
    for p in all_prompts:
        for g in p["gold"]:
            etype = g["entity_type"]
            entity_counts[etype] = entity_counts.get(etype, 0) + 1
    manifest["entity_counts"] = dict(sorted(entity_counts.items()))

    manifest_file = ART_DIR / "format_variation_manifest_v2.json"
    with open(manifest_file, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)

    print(f"\nGenerated {len(all_prompts)} prompts in {out_file.name}")
    print(f"SHA256: {sha256}")
    print(f"Manifest saved to: {manifest_file.name}")


if __name__ == "__main__":
    main()
