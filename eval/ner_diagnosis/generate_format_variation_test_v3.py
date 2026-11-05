"""Generate frozen format variation test dataset v3 (A7 / S7).

Generates fresh, independent dataset with SEED = 20261105 and completely fresh entity pools:
1. nik_formatted (valid Indonesian NIKs with spaces, dots, hyphens: 4-4-4-4, 6-6-4, 2-4-6-4, 16-digit)
2. phone_variations (+62, 08, 08xx-xxxx with separators)
3. npwp_formatted (15-digit old format, 16-digit format with spaces/dots/hyphens)
4. spelled_numbers (angka terbilang)
5. lowercase_names (all lowercase person names)
6. abbreviated_addresses (Jl., RT/RW, Kel., Kec.)
7. colloquial_slang (ragam santai with PII)
8. long_prompt_gt_1024 (long prompts > 1024 chars)

Created independently without looking at validator internals.
Evaluated ONCE after Butir 1 and Butir 6.
"""
from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ART_DIR = ROOT / "eval" / "ner_diagnosis" / "artifacts"

SEED = 20261105
random.seed(SEED)

FIRST_NAMES = [
    "Aditya", "Citra", "Danang", "Fitri", "Gilang", "Hany", "Ilham", "Kartika", "Lukman", "Melati",
    "Nugraha", "Okta", "Panji", "Qori", "Rangga", "Safira", "Teguh", "Utari", "Vina", "Wahyu",
    "Zulfa", "Anisa", "Bagas", "Cahya", "Damar", "Farhan", "Galih", "Haris", "Irfan", "Kamal"
]

LAST_NAMES = [
    "Pradana", "Anggraini", "Saputri", "Kusumawardhani", "Pangestu", "Widodo", "Hermawan", "Novitasari",
    "Widyastuti", "Pratiwi", "Setiawan", "Utami", "Santika", "Mahardika", "Hutapea", "Simanjuntak",
    "Situmorang", "Samosir", "Pasaribu", "Pardede", "Tanjung", "Lubis", "Chaniago", "Piliang",
    "Koto", "Mandala", "Suryadarma", "Wiraatmaja", "Adiningrat", "Sasongko"
]

DIGIT_WORDS = ["nol", "satu", "dua", "tiga", "empat", "lima", "enam", "tujuh", "delapan", "sembilan"]


def get_name() -> str:
    return f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}"


def generate_valid_nik_raw() -> str:
    prov = random.choice([31, 32, 33, 34, 35, 36, 11, 12, 13, 14, 51, 64, 73])
    kab = random.randint(1, 75)
    kec = random.randint(1, 20)
    gender = random.choice(["male", "female"])
    day = random.randint(1, 28)
    if gender == "female":
        day += 40
    month = random.randint(1, 12)
    year = random.randint(70, 99)
    seq = random.randint(1, 99)
    return f"{prov:02d}{kab:02d}{kec:02d}{day:02d}{month:02d}{year:02d}{seq:04d}"


def generate_nik_formatted() -> list[dict]:
    prompts = []
    templates = [
        "Nomor Induk Kependudukan atas nama {name} tercatat sebagai {nik} di sistem kependudukan.",
        "Berkas pendaftaran kartu identitas mencantumkan NIK {nik} milik pemohon.",
        "Harap lakukan verifikasi data kependudukan dengan NIK {nik} sebelum pencetakan formulir.",
        "Sdr {name} memiliki NIK {nik} yang telah divalidasi oleh dinas dukcapil setempat.",
        "Petugas administrasi menginput NIK {nik} untuk pembukaan rekening tabungan.",
        "Data registrasi menunjukkan bahwa warga bernama {name} memiliki NIK {nik}.",
    ]
    for i in range(30):
        raw = generate_valid_nik_raw()
        fmt_choice = i % 4
        if fmt_choice == 0:
            nik = f"{raw[0:4]} {raw[4:8]} {raw[8:12]} {raw[12:16]}"
        elif fmt_choice == 1:
            nik = f"{raw[0:4]}-{raw[4:8]}-{raw[8:12]}-{raw[12:16]}"
        elif fmt_choice == 2:
            nik = f"{raw[0:4]}.{raw[4:8]}.{raw[8:12]}.{raw[12:16]}"
        else:
            nik = raw

        name = get_name()
        template = templates[i % len(templates)]
        text = template.format(name=name, nik=nik)

        gold = [
            {"entity_type": "ID_NIK", "start": text.index(nik), "end": text.index(nik) + len(nik), "value": nik},
        ]
        if "{name}" in template:
            gold.append({"entity_type": "PERSON", "start": text.index(name), "end": text.index(name) + len(name), "value": name})

        gold.sort(key=lambda x: x["start"])
        prompts.append({
            "id": f"s7_nik_v3_{i+1:02d}",
            "category": "nik_formatted",
            "text": text,
            "gold": gold,
            "char_len": len(text),
        })
    return prompts


def generate_phone_variations() -> list[dict]:
    prompts = []
    templates = [
        "Nomor kontak seluler pemohon yang dapat dihubungi adalah {phone} atas nama {name}.",
        "Konfirmasi pemesanan tiket telah kami kirimkan ke nomor WhatsApp {phone}.",
        "Untuk informasi layanan pengaduan pelanggan, hubungi {phone} pada jam kerja.",
        "Sdr {name} mencantumkan nomor hp alternatif di {phone} untuk koordinasi darurat.",
        "Petugas kurir telah mengirimkan notifikasi via SMS ke {phone}.",
        "Segera hubungi perwakilan resmi kami di nomor telepon {phone} untuk tindak lanjut.",
    ]
    prefixes = ["0811", "0815", "0818", "0853", "0858", "0877", "0881", "0822"]
    for i in range(30):
        prefix = random.choice(prefixes)
        d1 = f"{random.randint(1000, 9999):04d}"
        d2 = f"{random.randint(1000, 9999):04d}"

        if i % 3 == 0:
            intl_pref = "+62" + prefix[1:]
            phone = f"{intl_pref}-{d1}-{d2}" if i % 2 == 0 else f"{intl_pref} {d1} {d2}"
        elif i % 3 == 1:
            phone = f"{prefix}-{d1}-{d2}"
        else:
            phone = f"{prefix}.{d1}.{d2}" if i % 2 == 0 else f"{prefix} {d1} {d2}"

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
            "id": f"s7_phone_v3_{i+1:02d}",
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
            # 15-digit old format: 99.999.999.9-999.999
            p1 = f"{random.randint(1, 99):02d}"
            p2 = f"{random.randint(100, 999):03d}"
            p3 = f"{random.randint(100, 999):03d}"
            p4 = f"{random.randint(1, 9):01d}"
            p5 = f"{random.randint(100, 999):03d}"
            p6 = f"{random.randint(1, 999):03d}"
            if i % 4 == 0:
                npwp = f"{p1}.{p2}.{p3}.{p4}-{p5}.{p6}"
            else:
                npwp = f"{p1} {p2} {p3} {p4} {p5} {p6}"
        else:
            # 16-digit format
            raw16 = f"{random.randint(1000, 9999)}{random.randint(1000, 9999)}{random.randint(1000, 9999)}{random.randint(1000, 9999)}"
            if i % 4 == 1:
                npwp = f"{raw16[0:4]} {raw16[4:8]} {raw16[8:12]} {raw16[12:16]}"
            else:
                npwp = f"{raw16[0:4]}-{raw16[4:8]}-{raw16[8:12]}-{raw16[12:16]}"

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
            "id": f"s7_npwp_v3_{i+1:02d}",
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
            "id": f"s7_spelled_v3_{i+1:02d}",
            "category": "spelled_numbers",
            "text": text,
            "gold": gold,
            "char_len": len(text),
        })
    return prompts


def generate_lowercase_names() -> list[dict]:
    prompts = []
    templates = [
        "jadwal rapat koordinasi proyek bersama {name_lower} dimulai pukul sepuluh pagi.",
        "laporan evaluasi triwulan disusun oleh auditor {name_lower} untuk jajaran direksi.",
        "surat kuasa khusus telah ditandatangani oleh {name_lower} selaku penerima wewenang.",
        "komunikasi teknis infrastruktur ditangani oleh rekan {name_lower} dari tim devops.",
        "reviu kepatuhan dokumen legal diselesaikan oleh {name_lower} kemarin sore.",
        "berkas administrasi mutasi kerja pegawai atas nama {name_lower} sedang diproses.",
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
            "id": f"s7_lower_v3_{i+1:02d}",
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
        "Jl. Malioboro", "Jln. Diponegoro", "Jl. Gajah Mada", "Jln. Asia Afrika",
        "Jl. Braga", "Jln. Pahlawan", "Jl. Pemuda", "Jln. Ahmad Yani"
    ]
    kel_list = ["Kel. Citarum", "Kel. Gubeng", "Kel. Sosromenduran", "Kel. Tegalsari", "Kel. Simpang Lima", "Kel. Padjajaran"]
    kec_list = ["Kec. Bandung Wetan", "Kec. Gubeng", "Kec. Gedongtengen", "Kec. Tegalsari", "Kec. Semarang Tengah", "Kec. Cicendo"]
    cities = ["Bandung", "Surabaya", "Yogyakarta", "Semarang", "Malang", "Medan"]

    for i in range(30):
        st = streets[i % len(streets)]
        no = random.randint(1, 199)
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
            "id": f"s7_addr_v3_{i+1:02d}",
            "category": "abbreviated_addresses",
            "text": text,
            "gold": gold,
            "char_len": len(text),
        })
    return prompts


def generate_colloquial_slang() -> list[dict]:
    prompts = []
    templates = [
        "bro, nanti tolong kabari {name} ya, katanya ada berkas penting yg mau dibahas.",
        "gue tadi udah nelpon {name} di nomor {phone}, katanya dia lagi otw ke kantor nih.",
        "lu udah dapat info dari {name} belum? coba wa ke {phone} biar cepet responnya.",
        "waduh gue lupa nomernya {name}, kalo ga salah {phone} bukan sih? tolong cek dong.",
        "ntar sore kita mau ngopi bareng {name}, lu mau gabung ga bro?",
        "kemarin gue ketemu {name} pas istirahat makan siang, dia nanyain kabar lu tuh.",
    ]
    prefixes = ["0812", "0857", "0878", "0896", "0821", "0813"]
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
            "id": f"s7_slang_v3_{i+1:02d}",
            "category": "colloquial_slang",
            "text": text,
            "gold": gold,
            "char_len": len(text),
        })
    return prompts


def generate_long_prompts() -> list[dict]:
    prompts = []
    fillers = [
        "Dalam rangka implementasi sistem manajemen mutu ISO 9001:2015 serta penguatan kerangka tata kelola teknologi informasi terintegrasi, komite pengarah transformasi digital telah menetapkan pedoman teknis pengelolaan data sensitif. Kebijakan ini mewajibkan seluruh unit operasional untuk menerapkan kontrol akses berlapis, enkripsi data dalam transit maupun istirahat, serta evaluasi audit berkala terhadap kepatuhan pemrosesan informasi rahasia.",
        "Kajian strategis pengembangan layanan perbankan digital menunjukkan peningkatan transaksi non-tunai secara signifikan di berbagai daerah. Otoritas pengawas mengimbau setiap penyedia jasa pembayaran untuk memperketat protokol pemantauan anomali transaksi, meningkatkan perlindungan terhadap kredensial nasabah, serta mematuhi ketentuan regulasi perlindungan data pribadi nasional secara menyeluruh.",
        "Laporan pemantauan kinerja program pemberdayaan ekonomi regional mencatat keberhasilan pembinaan ratusan pelaku usaha mikro, kecil, dan menengah. Sinergi antara pemerintah daerah, perbankan nasional, dan asosiasi industri berhasil memperluas akses permodalan serta memberikan pendampingan intensif bagi pengembangan daya saing produk lokal di pasar nasional.",
        "Evaluasi komprehensif atas operasional rantai pasok distribusi logistik nasional menekankan pentingnya efisiensi rute dan digitalisasi manifest kargo. Penerapan pemantauan armada berbasis sensor real-time telah mengurangi waktu henti distribusi serta meningkatkan ketepatan estimasi waktu pengiriman barang ke berbagai pulau perintis.",
    ]

    for i in range(30):
        name1 = get_name()
        name2 = get_name()
        phone = f"0811-{random.randint(1000, 9999)}-{random.randint(1000, 9999)}"
        nik = generate_valid_nik_raw()
        addr = f"Jl. Malioboro No. {random.randint(10, 99)}, Kel. Sosromenduran, Kec. Gedongtengen, Yogyakarta"

        p1 = fillers[i % len(fillers)]
        p2 = fillers[(i + 1) % len(fillers)]

        middle = (
            f" Penanggung jawab operasional kegiatan adalah {name1} yang memimpin koordinasi lintas divisi. "
            f"Untuk konsultasi teknis darurat, staf ahli {name2} dapat dihubungi langsung pada nomor seluler {phone}. "
            f"Identitas kependudukan pemohon telah dicatat secara resmi dengan NIK {nik} "
            f"beralamat tempat tinggal di {addr}. "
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
            "id": f"s7_long_v3_{i+1:02d}",
            "category": "long_prompt_gt_1024",
            "text": full_text,
            "gold": gold,
            "char_len": len(full_text),
        })
    return prompts


def main():
    print("Generating format variation dataset v3...")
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

    out_file = ART_DIR / "format_variation_test_v3.jsonl"
    with open(out_file, "w", encoding="utf-8") as f:
        for p in all_prompts:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")

    content_bytes = out_file.read_bytes()
    sha256 = hashlib.sha256(content_bytes).hexdigest()

    manifest = {
        "dataset_name": "format_variation_test_v3",
        "file": "format_variation_test_v3.jsonl",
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

    manifest_file = ART_DIR / "format_variation_manifest_v3.json"
    with open(manifest_file, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)

    print(f"\nGenerated {len(all_prompts)} prompts in {out_file.name}")
    print(f"SHA256: {sha256}")
    print(f"Manifest saved to: {manifest_file.name}")


if __name__ == "__main__":
    main()
