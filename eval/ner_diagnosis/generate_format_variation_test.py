"""Generate frozen format variation test dataset (A7 / S7).

Generates at least 30 prompts per category across 8 categories:
1. nik_formatted (spaces, dots, hyphens)
2. phone_variations (+62, 08, 0812-xxxx with separators)
3. npwp_formatted (15-digit old format, 16-digit format)
4. spelled_numbers (angka terbilang)
5. lowercase_names (all lowercase person names)
6. abbreviated_addresses (Jl., RT/RW, Kel., Kec.)
7. colloquial_slang (ragam santai with PII)
8. long_prompt_gt_1024 (long prompts > 1024 chars)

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
        # 16 random digits
        raw_digits = f"{random.randint(3100, 3600)}{random.randint(1000, 9999)}{random.randint(1000, 9999)}{random.randint(1, 9999):04d}"
        if i % 3 == 0:
            # spaces: 4 4 4 4
            formatted = f"{raw_digits[0:4]} {raw_digits[4:8]} {raw_digits[8:12]} {raw_digits[12:16]}"
        elif i % 3 == 1:
            # dots: 4.4.4.4
            formatted = f"{raw_digits[0:4]}.{raw_digits[4:8]}.{raw_digits[8:12]}.{raw_digits[12:16]}"
        else:
            # hyphens: 4-4-4-4
            formatted = f"{raw_digits[0:4]}-{raw_digits[4:8]}-{raw_digits[8:12]}-{raw_digits[12:16]}"
            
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
            "id": f"s7_nik_{i+1:02d}",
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
            # +62 format: +62 812-xxxx-xxxx or +62812xxxxxxxx
            intl_pref = "+62" + prefix[1:]
            if i % 2 == 0:
                phone = f"{intl_pref}-{d1}-{d2}"
            else:
                phone = f"{intl_pref} {d1} {d2}"
        elif i % 3 == 1:
            # 08xx-xxxx-xxxx
            phone = f"{prefix}-{d1}-{d2}"
        else:
            # 08xx.xxxx.xxxx or with spaces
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
            "id": f"s7_phone_{i+1:02d}",
            "category": "phone_variations",
            "text": text,
            "gold": gold,
            "char_len": len(text),
        })
    return prompts


def generate_npwp_formatted() -> list[dict]:
    prompts = []
    templates = [
        "Nomor Pokok Wajib Pajak perusahaan tercatat dengan NPWP {npwp} di KPP Pratama.",
        "Harap cantumkan NPWP {npwp} milik {name} pada faktur pajak standar.",
        "Bukti potong PPh Pasal 21 telah diterbitkan untuk wajib pajak dengan NPWP {npwp}.",
        "Data administrasi perpajakan mencantumkan nomor NPWP {npwp} sebagai identitas pelaporan.",
        "Untuk verifikasi tagihan vendor, mohon kirimkan salinan kartu NPWP {npwp}.",
        "Pembayaran pajak telah disetorkan sesuai dengan ketetapan pada NPWP {npwp}.",
    ]
    for i in range(30):
        name = get_name()
        if i < 20:
            # 15 digits standard: XX.XXX.XXX.X-XXX.XXX
            p1 = f"{random.randint(10, 99):02d}"
            p2 = f"{random.randint(100, 999):03d}"
            p3 = f"{random.randint(100, 999):03d}"
            p4 = f"{random.randint(1, 9)}"
            p5 = f"{random.randint(100, 999):03d}"
            p6 = "000"
            npwp = f"{p1}.{p2}.{p3}.{p4}-{p5}.{p6}"
        else:
            # 16 digits format
            digits = f"{random.randint(1000, 9999)}{random.randint(1000, 9999)}{random.randint(1000, 9999)}{random.randint(1000, 9999)}"
            npwp = digits
            
        template = templates[i % len(templates)]
        text = template.format(npwp=npwp, name=name)
        
        gold = [
            {"entity_type": "ID_NPWP", "start": text.index(npwp), "end": text.index(npwp) + len(npwp), "value": npwp},
        ]
        if "{name}" in template:
            gold.append({"entity_type": "PERSON", "start": text.index(name), "end": text.index(name) + len(name), "value": name})
            
        gold.sort(key=lambda x: x["start"])
        prompts.append({
            "id": f"s7_npwp_{i+1:02d}",
            "category": "npwp_formatted",
            "text": text,
            "gold": gold,
            "char_len": len(text),
        })
    return prompts


def generate_spelled_numbers() -> list[dict]:
    prompts = []
    templates_nik = [
        "Nomor induk kependudukan pemohon adalah {spelled_num}.",
        "Data NIK di berkas tertulis {spelled_num} atas nama saudara {name}.",
        "Petugas membacakan NIK pemohon yaitu {spelled_num} untuk dikonfirmasi ulang.",
    ]
    templates_phone = [
        "Nomor telepon yang dapat dihubungi adalah {spelled_num}.",
        "Silakan hubungi kontak seluler di {spelled_num} pada jam kerja.",
        "Nomor kontak darurat {name} tercatat {spelled_num}.",
    ]
    for i in range(30):
        name = get_name()
        if i % 2 == 0:
            # 16 spelled digits for NIK
            digits = [random.randint(0, 9) for _ in range(16)]
            digits[0] = 3  # NIK usually starts with province
            digits[1] = 2
            spelled = " ".join(DIGIT_WORDS[d] for d in digits)
            template = templates_nik[(i // 2) % len(templates_nik)]
            text = template.format(spelled_num=spelled, name=name)
            etype = "ID_NIK"
        else:
            # 12 spelled digits for Phone
            digits = [0, 8] + [random.randint(0, 9) for _ in range(10)]
            spelled = " ".join(DIGIT_WORDS[d] for d in digits)
            template = templates_phone[(i // 2) % len(templates_phone)]
            text = template.format(spelled_num=spelled, name=name)
            etype = "ID_PHONE"
            
        gold = [
            {"entity_type": etype, "start": text.index(spelled), "end": text.index(spelled) + len(spelled), "value": spelled},
        ]
        if "{name}" in template:
            gold.append({"entity_type": "PERSON", "start": text.index(name), "end": text.index(name) + len(name), "value": name})
            
        gold.sort(key=lambda x: x["start"])
        prompts.append({
            "id": f"s7_spelled_{i+1:02d}",
            "category": "spelled_numbers",
            "text": text,
            "gold": gold,
            "char_len": len(text),
        })
    return prompts


def generate_lowercase_names() -> list[dict]:
    prompts = []
    templates = [
        "mohon kirimkan laporan pertanggungjawaban kepada {name} sebelum hari jumat.",
        "kemarin saya mendiskusikan anggaran kegiatan bersama {name} di ruang rapat.",
        "surat permohonan cuti tahunan diajukan oleh {name} kepada bagian kepegawaian.",
        "kami telah mengonfirmasi bahwa {name} akan menghadiri workshop nasional minggu depan.",
        "hasil evaluasi kinerja menunjukkan bahwa {name} mencapai target yang ditetapkan.",
        "tolong serahkan berkas administrasi proyek ini kepada {name} hari ini juga.",
    ]
    for i in range(30):
        raw_name = get_name()
        lower_name = raw_name.lower()
        template = templates[i % len(templates)]
        text = template.format(name=lower_name)
        
        gold = [
            {"entity_type": "PERSON", "start": text.index(lower_name), "end": text.index(lower_name) + len(lower_name), "value": lower_name},
        ]
        prompts.append({
            "id": f"s7_lower_{i+1:02d}",
            "category": "lowercase_names",
            "text": text,
            "gold": gold,
            "char_len": len(text),
        })
    return prompts


def generate_abbreviated_addresses() -> list[dict]:
    prompts = []
    streets = ["Sudirman", "Thamrin", "Gatot Subroto", "Diponegoro", "Ahmad Yani", "Merdeka", "Raya Bogor", "Cempaka Putih"]
    kelurahans = ["Menteng", "Kuningan Timur", "Bendungan Hilir", "Cikini", "Gondangdia", "Kebon Sirih", "Gambir"]
    kecamatans = ["Menteng", "Setiabudi", "Tanah Abang", "Gambir", "Senen", "Kemayoran"]
    cities = ["Jakarta Pusat", "Jakarta Selatan", "Bandung", "Surabaya", "Semarang", "Yogyakarta"]
    
    templates = [
        "Surat pemberitahuan dikirimkan ke alamat {address} milik saudara {name}.",
        "Lokasi pengantaran paket logistik berada di {address}.",
        "Berdasarkan kartu identitas, domisili pemohon beralamat di {address}.",
        "Petugas lapangan melakukan verifikasi faktual di {address} kemarin sore.",
        "Kantor perwakilan cabang berkedudukan di {address} dan melayani wilayah sekitar.",
        "Pengiriman dokumen kontrak ditujukan kepada {name} di {address}.",
    ]
    
    for i in range(30):
        street_prefix = random.choice(["Jl.", "Jalan", "Gg.", "Blok"])
        st = random.choice(streets)
        num = random.randint(1, 150)
        rt = random.randint(1, 12)
        rw = random.randint(1, 15)
        kel = random.choice(kelurahans)
        kec = random.choice(kecamatans)
        city = random.choice(cities)
        
        if i % 3 == 0:
            address = f"{street_prefix} {st} No. {num}, RT {rt:02d}/RW {rw:02d}, Kel. {kel}, Kec. {kec}, {city}"
        elif i % 3 == 1:
            address = f"{street_prefix} {st} No. {num}, RT {rt:02d}/RW {rw:02d}, {city}"
        else:
            address = f"{street_prefix} {st} No. {num}, Kel. {kel}, Kec. {kec}"
            
        name = get_name()
        template = templates[i % len(templates)]
        text = template.format(address=address, name=name)
        
        gold = [
            {"entity_type": "ID_ADDRESS", "start": text.index(address), "end": text.index(address) + len(address), "value": address},
        ]
        if "{name}" in template:
            gold.append({"entity_type": "PERSON", "start": text.index(name), "end": text.index(name) + len(name), "value": name})
            
        gold.sort(key=lambda x: x["start"])
        prompts.append({
            "id": f"s7_addr_{i+1:02d}",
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
            "id": f"s7_colloq_{i+1:02d}",
            "category": "colloquial_slang",
            "text": text,
            "gold": gold,
            "char_len": len(text),
        })
    return prompts


def generate_long_prompts() -> list[dict]:
    prompts = []
    # Fillers of realistic Indonesian corporate narrative to make text > 1024 characters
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
        nik = f"3201{random.randint(100000000000, 999999999999)}"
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
        # Ensure text is strictly > 1024 characters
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
            "id": f"s7_long_{i+1:02d}",
            "category": "long_prompt_gt_1024",
            "text": full_text,
            "gold": gold,
            "char_len": len(full_text),
        })
    return prompts


def main():
    print("Generating format variation dataset...")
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
    
    for cat_name, cat_prompts in categories:
        assert len(cat_prompts) >= 30, f"{cat_name} has only {len(cat_prompts)} prompts"
        print(f"  {cat_name:<25}: {len(cat_prompts)} prompts, {sum(len(p['gold']) for p in cat_prompts)} gold entities")
        all_prompts.extend(cat_prompts)
        
    print(f"\nTotal prompts: {len(all_prompts)}")
    print("===JSONL_START===")
    for p in all_prompts:
        print(json.dumps(p, ensure_ascii=False))
    print("===JSONL_END===")


if __name__ == "__main__":
    main()
