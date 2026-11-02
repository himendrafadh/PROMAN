"""Build brand-new test datasets with new seeds:
1. SYNTH-TEST-3 (500 prompts, seed 2027)
2. LONG-TEST-2 (100 prompts, 1000-3500 chars, seed 2028)

Disjointness guarantees:
- Complete name pool disjoint from SYNTH-DEV, SYNTH-TEST-1, SYNTH-TEST-2, LONG-DEV, LONG-TEST.
- Complete template strings and rendered texts disjoint from all previous test sets.
- Strict SHA-256 freezing before evaluation.
"""
from __future__ import annotations

import hashlib
import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "eval/ner_diagnosis")]
ART = ROOT / "eval/ner_diagnosis/artifacts"

SEED_SYNTH = 2027
SEED_LONG = 2028

# --------------------------------------------------------------------------
# 1. Load prior names, tokens, and texts to enforce 100% strict disjointness
# --------------------------------------------------------------------------
all_prior_names = set()
all_prior_tokens = set()
all_prior_texts = set()

prior_files = [
    "synthetic_person_prompts.jsonl",
    "synth_test_frozen.jsonl",
    "synth_test2_frozen.jsonl",
    "long_dev_50_prompts.jsonl",
    "long_test_100_prompts.jsonl",
]

for fn in prior_files:
    p = ART / fn
    if not p.exists():
        continue
    with open(p, "r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            d = json.loads(line)
            all_prior_texts.add(d["text"].strip().lower())
            ents = d.get("gold", d.get("gold_person", d.get("entities", [])))
            for e in ents:
                val = ""
                if isinstance(e, dict):
                    val = e.get("value", "")
                elif isinstance(e, (list, tuple)) and len(e) >= 4:
                    val = e[3]
                if val:
                    all_prior_names.add(val.lower())
                    for tok in val.lower().split():
                        all_prior_tokens.add(tok)

print(f"Loaded {len(all_prior_names)} prior names, {len(all_prior_tokens)} prior tokens, {len(all_prior_texts)} prior texts.")

# --------------------------------------------------------------------------
# 2. Fresh, verified Indonesian name pools (disjoint from all prior tokens)
# --------------------------------------------------------------------------
RAW_FIRST_NAMES = [
    "Bagas", "Daffa", "Erlangga", "Fikri", "Haris", "Ilham", "Krisna", "Lucky", "Naufal", "Oki",
    "Sandi", "Tegar", "Zaki", "Annisa", "Gita", "Qonita", "Rania", "Tiara", "Ulfa", "Widya",
    "Dimas", "Gilang", "Hafiz", "Iqbal", "Pandu", "Rendy", "Satria", "Taufik", "Vina", "Winda",
    "Zahra", "Bella", "Citra", "Dinda", "Farida", "Hana", "Intan", "Jelita", "Kania", "Laras",
    "Maya", "Nadia", "Olivia", "Vanya", "Yasmin", "Zaskia", "Agung", "Damar", "Kamal", "Lukman",
    "Mukhlis", "Nizam", "Pramono", "Bramantyo", "Chandra", "Fadli", "Alya", "Bunga", "Cantika", "Hesti",
    "Jihan", "Novi", "Okta", "Puspa", "Suci", "Tari", "Yulia", "Zulfa", "Adnan", "Alif",
    "Arya", "Danu", "Faris", "Ghaisan", "Haekal", "Ihsan", "Kenji", "Luthfi", "Nabil", "Rasyid",
]

RAW_LAST_NAMES = [
    "Adiwijaya", "Baskoro", "Cendekia", "Dananjaya", "Febrian", "Gunardi", "Haryono", "Irawadi",
    "Jayaningrat", "Kuswanto", "Lesmana", "Mahendradatta", "Oktavian", "Pambudi", "Qomari", "Rahardian",
    "Sadikin", "Tedjokusumo", "Utomo", "Wardana", "Xavier", "Yudhoyono", "Zulkarnaen", "Anugrah",
    "Bintoro", "Cahyadi", "Darmawan", "Efendi", "Firmansyah", "Gumilang", "Hakim", "Iskandar",
    "Junaedi", "Kurniawan", "Lazuardi", "Mulyono", "Nurdin", "Octavianus", "Permadi", "Ramadhan",
    "Saputro", "Triyono", "Utama", "Wibowo", "Yulianto", "Zulkifli", "Alamsyah", "Budiman",
    "Chaniago", "Dewantara", "Fadillah", "Ginanjar", "Hardiansyah", "Indrawan", "Jatmiko", "Kuntoro",
    "Lukito", "Mahardika", "Natakusuma", "Prawiro", "Rachman", "Subagyo", "Tanjung", "Wiranata",
    "Yudistira", "Zainuddin", "Arifin", "Batubara", "Djojohadikusumo", "Hasibuan", "Saragih", "Tambunan",
]

RAW_MIDDLE_NAMES = [
    "Kencana", "Purnama", "Bintang", "Wijayakusuma", "Satrianegara", "Danendra", "Mahasura",
    "Prawironegoro", "Ciptaning", "Kusumawardhani", "Prameswari", "Laksmitadewi",
]

# Strictly filter to tokens that never appeared in any prior dataset
FRESH_FIRST_NAMES = [n for n in RAW_FIRST_NAMES if n.lower() not in all_prior_tokens]
FRESH_LAST_NAMES = [n for n in RAW_LAST_NAMES if n.lower() not in all_prior_tokens]
FRESH_MIDDLE_NAMES = [n for n in RAW_MIDDLE_NAMES if n.lower() not in all_prior_tokens]

print(f"Verified fresh pools: {len(FRESH_FIRST_NAMES)} first, {len(FRESH_LAST_NAMES)} last, {len(FRESH_MIDDLE_NAMES)} middle names.")
assert len(FRESH_FIRST_NAMES) >= 30, "Insufficient fresh first names"
assert len(FRESH_LAST_NAMES) >= 30, "Insufficient fresh last names"

# Verify 0 token overlap
for n in FRESH_FIRST_NAMES + FRESH_LAST_NAMES + FRESH_MIDDLE_NAMES:
    assert n.lower() not in all_prior_tokens, f"Token leak: {n}"

# --------------------------------------------------------------------------
# 3. New templates for SYNTH-TEST-3 (disjoint from all prior datasets)
# --------------------------------------------------------------------------
def T(text: str, position: str, register: str, fixed_title: str = "") -> dict:
    return {
        "text": text,
        "position": position,
        "register": register,
        "has_list": "{name3}" in text,
        "fixed_title": fixed_title,
    }

FORMAL_TEMPLATES_V7 = [
    T("Surat keputusan pengangkatan resmi ditandatangani oleh {title}{name} di hadapan notaris.{extra}", "after_preposition", "formal"),
    T("Berdasarkan rekomendasi tertulis, pihak auditor meminta klarifikasi dari {title}{name} hari ini.{extra}", "after_preposition", "formal"),
    T("{title}{name} bertindak sebagai penanggung jawab utama dalam proyek perluasan fasilitas produksi.{extra}", "initial", "formal"),
    T("Kementerian telah menugaskan {title}{name} untuk memimpin delegasi perundingan bilateral.{extra}", "after_verb", "formal"),
    T("Seluruh berkas verifikasi tender diserahkan langsung kepada {title}{name} kemarin siang.{extra}", "after_preposition", "formal"),
    T("Panitia pengadaan barang menetapkan {title}{name} sebagai koordinator uji kelayakan teknis.{extra}", "after_verb", "formal"),
    T("Daftar narasumber seminar nasional mencakup {title}{name}, {name2}, dan {name3}.", "in_list", "formal"),
    T("Tanda tangan digital milik {title}{name} telah tersemat pada lembar pengesahan anggaran.{extra}", "possessive", "formal"),
    T("Catatan evaluasi kinerja {title}{name} telah diperbarui di portal manajemen kepegawaian.{extra}", "possessive", "formal"),
    T("Pemberitahuan pemanggilan saksi ahli dialamatkan secara khusus kepada {title}{name}.{extra}", "final", "formal"),
    T("Pemberian plakat penghargaan diserahkan kepada Bapak {name} selaku tokoh masyarakat.{extra}", "after_title_only", "formal", fixed_title="Bapak"),
    T("Kepada yang terhormat {title}{name}, mohon kesediaannya menghadiri sesi wawancara akhir.{extra}", "quoted_or_addressed", "formal"),
]

COLLOQUIAL_TEMPLATES_V7 = [
    T("{name} barusan kabarin katanya udah otw ke kafe dekat stasiun.{extra}", "initial", "colloquial"),
    T("{name} tadi nitip map dokumen warna biru di meja resepsionis.{extra}", "initial", "colloquial"),
    T("gue semalem nggak sengaja ketemu {name} pas lagi jajan martabak.{extra}", "after_verb", "colloquial"),
    T("coba forward pesannya ke {name} biar dia langsung baca.{extra}", "after_preposition", "colloquial"),
    T("makanan titipan jangan lupa dikasihin ke {name} sebelum dia pulang ya.{extra}", "after_preposition", "colloquial"),
    T("yang jaga stan festival besok gantian antara {name}, {name2}, sama {name3} ya.", "in_list", "colloquial"),
    T("kunci kosan {name} kemarin ketinggalan di gantungan pintu warung.{extra}", "possessive", "colloquial"),
    T("tiket konser {name} untung aja udah sempet ke-print tadi pagi.{extra}", "possessive", "colloquial"),
    T("paket kiriman dari ekspedisi udah diambilin sama {name}.{extra}", "final", "colloquial"),
    T("eh {name}, tolong tanyain dosennya kapan mulai kelas pengganti dong.{extra}", "quoted_or_addressed", "colloquial"),
    T("tadi pas briefing pagi Mas {name} udah ngingetin soal target revisi.{extra}", "after_title_only", "colloquial", fixed_title="Mas"),
    T("nanti sore kita mampir bareng {name} ke toko buku seberang taman.{extra}", "after_preposition", "colloquial"),
]

MIXED_TEMPLATES_V7 = [
    T("{title}{name} will lead our product review session this upcoming Thursday.{extra}", "initial", "code_mixed_en"),
    T("team lead kita kemarin assign bug critical itu ke {title}{name}.{extra}", "after_preposition", "code_mixed_en"),
    T("tolong follow up update pull request dari {title}{name} sebelum deployment siang ini.{extra}", "after_preposition", "code_mixed_en"),
    T("we invited {title}{name} as keynote speaker for the tech symposium.{extra}", "after_verb", "code_mixed_en"),
    T("dashboard analytics ini di-maintain bareng-bareng sama {title}{name}.{extra}", "final", "code_mixed_en"),
    T("sprint planning minggu depan dipimpin bareng {title}{name}, {name2}, and {name3}.", "in_list", "code_mixed_en"),
    T("presentation deck milik {title}{name} udah di-upload ke shared repository.{extra}", "possessive", "code_mixed_en"),
    T("feedback dari {title}{name} sangat helpful buat perbaikan user experience.{extra}", "possessive", "code_mixed_en"),
    T("we already sent onboarding credentials directly to {title}{name}.{extra}", "after_preposition", "code_mixed_en"),
    T("FYI {title}{name}, the API gateway configuration is now fully verified.{extra}", "quoted_or_addressed", "code_mixed_en"),
    T("jadwal 1-on-1 meeting bareng Ibu {name} diundur jadi besok pagi.{extra}", "after_title_only", "code_mixed_en", fixed_title="Ibu"),
    T("pipeline deployment barusan di-trigger oleh {title}{name} dari branch develop.{extra}", "after_preposition", "code_mixed_en"),
]

EXTRAS_V7 = [
    " Pastikan seluruh lampiran sudah diverifikasi secara menyeluruh.",
    " Hal ini penting untuk memastikan kelancaran operasional.",
    " Semua pihak terkait telah menerima salinan resmi via email.",
    " Agenda lanjutan akan dikomunikasikan lebih lanjut.",
    " Harap konfirmasi ketersediaan waktu sebelum hari kerja berakhir.",
    " Mohon koordinasi dengan tim pendukung di lapangan.",
    "",
]

# Control pools and templates
POOLS_V7 = {
    "SYSTEMS": [
        "pusat operasi keamanan siber", "jaringan sensor cuaca otomatis",
        "gerbang pembayaran digital", "klaster komputasi ilmiah",
        "antarmuka pemrograman aplikasi", "pencadangan data berbasis cloud",
        "saluran pipa pemrosesan streaming", "repositori artefak build",
    ],
    "TIMES": [
        "pada pergantian shift malam", "sepanjang triwulan berjalan",
        "setiap siklus rilis dua mingguan", "sebelum batas audit kepatuhan",
        "pada jam sibuk transaksi", "selama masa uji penetrasi",
    ],
    "DOCUMENTS": [
        "rencana kontinuitas bisnis", "kajian risiko mitigasi",
        "topologi jaringan terperinci", "matriks kontrol keamanan",
        "laporan rekapitulasi bandwidth", "lembar kepatuhan lisensi",
        "berita acara pengujian regresi",
    ],
    "ORGS": [
        "Bank Syariah Indonesia", "Kereta Api Indonesia", "Astra International",
        "Bio Farma", "Pupuk Indonesia", "Jasa Marga",
        "Universitas Airlangga", "Institut Teknologi Sepuluh Nopember", "Otoritas Jasa Keuangan",
    ],
    "CITIES": [
        "Surakarta", "Samarinda", "Banjarmasin", "Mataram", "Kupang",
        "Ambon", "Jayapura", "Batam", "Tangerang", "Bekasi",
    ],
    "WORDS": [
        "cakrawala", "lembayung", "gemintang", "saujana", "swastamita",
        "arunika", "kelana", "renjana", "derana", "bahtera", "sauh", "niskala",
    ],
}

CONTROL_GENERIC_V7 = [
    "Bagaimana prosedur audit performa pada {sistem} {waktu}?",
    "Siapkan ringkasan evaluasi infrastruktur untuk {sistem} secara menyeluruh.",
    "Seberapa sering {dokumen} perlu diperbarui di lingkungan {sistem}?",
    "Jelaskan langkah-langkah pencadangan berkas {dokumen} {waktu}.",
    "Apa faktor penyebab fluktuasi latensi pada {sistem} {waktu}?",
    "Tuliskan panduan konfigurasi redundansi untuk komponen {sistem}.",
    "Format penyimpanan apa yang paling efisien untuk {dokumen} dalam {sistem}?",
    "Audit berkala membuktikan keandalan operasional {sistem} {waktu}.",
    "Lampirkan salinan resmi dari {dokumen} sebelum jadwal audit dimulai.",
    "Kajian teknis menunjukkan efisiensi daya pada {sistem} mengalami peningkatan.",
]

CONTROL_ENTITY_V7 = [
    "Bagaimana proses verifikasi kemitraan strategis di {org} {waktu}?",
    "Sebutkan sebaran titik kantor layanan operasional {org} di wilayah {kota}.",
    "Laporan survei kepuasan pelanggan menempatkan {org} di peringkat teratas di {kota}.",
    "Rencana ekspansi infrastruktur logistik {org} menjangkau area {kota}.",
    "Kunjungan kerja perwakilan dewan komisaris {org} dipusatkan di {kota}.",
    "Ringkasan rilis pers resmi dari {org} membahas digitalisasi layanan publik di {kota}.",
    "Adakah program pelatihan vokasi yang diselenggarakan oleh {org} di {kota}?",
    "Evaluasi kuartalan {org} menunjukkan pertumbuhan transaksi digital di {kota}.",
    "Pelaksanaan seminar teknologi ramah lingkungan didukung penuh oleh {org} di {kota}.",
    "Analisis risiko pasar menunjukkan stabilitas portofolio investasi {org} {waktu}.",
]

CONTROL_COMMON_V7 = [
    "Dalam kamus bahasa, kata {word} memiliki arti yang sangat mendalam.",
    "Apakah kata {word} tergolong kata benda konkret atau abstrak?",
    "Tuliskan dua contoh kalimat majemuk yang menggunakan kata {word}.",
    "Bandingkan nuansa makna antara kata {word} dan kata {word2}.",
    "Sebutkan imbuhan yang dapat melekat pada bentuk dasar kata {word}.",
    "Buku sastra klasik sering memuat kata {word} dalam bait puisinya.",
    "Penggunaan kata {word} memberikan penekanan estetis pada paragraf penutup.",
    "Carikan kata-kata yang berima serasi dengan kata {word}.",
    "Definisi leksikal dari kata {word} merujuk pada keindahan alam semesta.",
    "Pilihan antara kata {word} dan kata {word2} bergantung pada konteks tuturan.",
]

TITLES_FORMAL = ["Dr. ", "Prof. ", "Ir. ", "Bapak ", "Ibu ", "Drs. ", ""]
TITLES_MIXED = ["Mr. ", "Ms. ", "Dr. ", "Pak ", "Bu ", ""]


def generate_synth_test3(seed: int = SEED_SYNTH) -> list[dict]:
    rng = random.Random(seed)
    records = []
    seen_texts = set()

    def make_name(num_tokens: int) -> str:
        f = rng.choice(FRESH_FIRST_NAMES)
        l = rng.choice(FRESH_LAST_NAMES)
        if num_tokens == 1:
            return f
        elif num_tokens == 2:
            return f"{f} {l}"
        else:
            m = rng.choice(FRESH_MIDDLE_NAMES)
            return f"{f} {m} {l}"

    categories = ["formal", "colloquial", "mixed", "lowercase", "control"]

    for cat in categories:
        for i in range(100):
            while True:
                if cat == "formal":
                    tmpl = rng.choice(FORMAL_TEMPLATES_V7)
                    title = tmpl.get("fixed_title", "")
                    if title:
                        title_str = title + " "
                    else:
                        title_str = rng.choice(TITLES_FORMAL)
                    n_tokens = rng.choice([2, 2, 2, 3, 1])
                    name = make_name(n_tokens)
                    name2 = make_name(2) if tmpl["has_list"] else ""
                    name3 = make_name(2) if tmpl["has_list"] else ""
                    extra = rng.choice(EXTRAS_V7)

                    text = tmpl["text"].format(title=title_str, name=name, name2=name2, name3=name3, extra=extra)

                    # Calculate gold spans
                    gold = []
                    # find name
                    idx = text.find(name)
                    assert idx >= 0
                    gold.append({"type": "PERSON", "start": idx, "end": idx + len(name), "value": name})
                    if tmpl["has_list"]:
                        idx2 = text.find(name2, idx + len(name))
                        assert idx2 >= 0
                        gold.append({"type": "PERSON", "start": idx2, "end": idx2 + len(name2), "value": name2})
                        idx3 = text.find(name3, idx2 + len(name2))
                        assert idx3 >= 0
                        gold.append({"type": "PERSON", "start": idx3, "end": idx3 + len(name3), "value": name3})

                    gold.sort(key=lambda x: x["start"])

                elif cat == "colloquial":
                    tmpl = rng.choice(COLLOQUIAL_TEMPLATES_V7)
                    n_tokens = rng.choice([2, 2, 2, 3, 1])
                    name = make_name(n_tokens)
                    name2 = make_name(2) if tmpl["has_list"] else ""
                    name3 = make_name(2) if tmpl["has_list"] else ""
                    extra = rng.choice(EXTRAS_V7)

                    text = tmpl["text"].format(name=name, name2=name2, name3=name3, extra=extra)
                    gold = []
                    idx = text.find(name)
                    assert idx >= 0
                    gold.append({"type": "PERSON", "start": idx, "end": idx + len(name), "value": name})
                    if tmpl["has_list"]:
                        idx2 = text.find(name2, idx + len(name))
                        assert idx2 >= 0
                        gold.append({"type": "PERSON", "start": idx2, "end": idx2 + len(name2), "value": name2})
                        idx3 = text.find(name3, idx2 + len(name2))
                        assert idx3 >= 0
                        gold.append({"type": "PERSON", "start": idx3, "end": idx3 + len(name3), "value": name3})
                    gold.sort(key=lambda x: x["start"])

                elif cat == "mixed":
                    tmpl = rng.choice(MIXED_TEMPLATES_V7)
                    title = tmpl.get("fixed_title", "")
                    title_str = (title + " ") if title else rng.choice(TITLES_MIXED)
                    n_tokens = rng.choice([2, 2, 2, 3, 1])
                    name = make_name(n_tokens)
                    name2 = make_name(2) if tmpl["has_list"] else ""
                    name3 = make_name(2) if tmpl["has_list"] else ""
                    extra = rng.choice(EXTRAS_V7)

                    text = tmpl["text"].format(title=title_str, name=name, name2=name2, name3=name3, extra=extra)
                    gold = []
                    idx = text.find(name)
                    assert idx >= 0
                    gold.append({"type": "PERSON", "start": idx, "end": idx + len(name), "value": name})
                    if tmpl["has_list"]:
                        idx2 = text.find(name2, idx + len(name))
                        assert idx2 >= 0
                        gold.append({"type": "PERSON", "start": idx2, "end": idx2 + len(name2), "value": name2})
                        idx3 = text.find(name3, idx2 + len(name2))
                        assert idx3 >= 0
                        gold.append({"type": "PERSON", "start": idx3, "end": idx3 + len(name3), "value": name3})
                    gold.sort(key=lambda x: x["start"])

                elif cat == "lowercase":
                    tmpl = rng.choice(FORMAL_TEMPLATES_V7 + COLLOQUIAL_TEMPLATES_V7)
                    title = tmpl.get("fixed_title", "")
                    title_str = (title + " ") if title else (rng.choice(TITLES_FORMAL) if tmpl in FORMAL_TEMPLATES_V7 else "")
                    n_tokens = rng.choice([2, 2, 2, 3, 1])
                    name = make_name(n_tokens)
                    name2 = make_name(2) if tmpl["has_list"] else ""
                    name3 = make_name(2) if tmpl["has_list"] else ""
                    extra = rng.choice(EXTRAS_V7)

                    raw_text = tmpl["text"].format(title=title_str, name=name, name2=name2, name3=name3, extra=extra)
                    text = raw_text.lower()

                    gold = []
                    idx = text.find(name.lower())
                    assert idx >= 0
                    gold.append({"type": "PERSON", "start": idx, "end": idx + len(name), "value": name.lower()})
                    if tmpl["has_list"]:
                        idx2 = text.find(name2.lower(), idx + len(name))
                        assert idx2 >= 0
                        gold.append({"type": "PERSON", "start": idx2, "end": idx2 + len(name2), "value": name2.lower()})
                        idx3 = text.find(name3.lower(), idx2 + len(name2))
                        assert idx3 >= 0
                        gold.append({"type": "PERSON", "start": idx3, "end": idx3 + len(name3), "value": name3.lower()})
                    gold.sort(key=lambda x: x["start"])

                else:  # control
                    if i < 60:
                        subtype = "safe_generic"
                        tmpl = rng.choice(CONTROL_GENERIC_V7)
                        text = tmpl.format(
                            sistem=rng.choice(POOLS_V7["SYSTEMS"]),
                            waktu=rng.choice(POOLS_V7["TIMES"]),
                            dokumen=rng.choice(POOLS_V7["DOCUMENTS"]),
                        )
                    elif i < 80:
                        subtype = "non_person_entity"
                        tmpl = rng.choice(CONTROL_ENTITY_V7)
                        text = tmpl.format(
                            org=rng.choice(POOLS_V7["ORGS"]),
                            kota=rng.choice(POOLS_V7["CITIES"]),
                            waktu=rng.choice(POOLS_V7["TIMES"]),
                        )
                    else:
                        subtype = "common_word"
                        tmpl = rng.choice(CONTROL_COMMON_V7)
                        w1 = rng.choice(POOLS_V7["WORDS"])
                        w2 = rng.choice([w for w in POOLS_V7["WORDS"] if w != w1])
                        text = tmpl.format(word=w1, word2=w2)

                    if i % 2 == 1:
                        text = text.lower()
                    gold = []

                # Disjointness checks
                can_text = text.strip().lower()
                if can_text in all_prior_texts or can_text in seen_texts:
                    continue

                for g in gold:
                    assert text[g["start"]:g["end"]] == g["value"]
                    assert g["value"].lower() not in all_prior_names

                seen_texts.add(can_text)
                records.append({
                    "id": len(records),
                    "category": cat,
                    "text": text,
                    "gold": gold,
                    "gold_person": gold,
                    "control": (cat == "control"),
                    "control_subtype": subtype if cat == "control" else None,
                })
                break

    assert len(records) == 500
    return records


# --------------------------------------------------------------------------
# 4. LONG-TEST-2 Generator (100 prompts, 1000-3500 chars, seed 2028)
# --------------------------------------------------------------------------
LONG_FILLER_PARAGRAPHS = [
    "Sistem arsitektur komputasi awan memerlukan monitoring latensi secara berkesinambungan untuk mencegah bottleneck.",
    "Protokol otentikasi berbasis token kriptografi memastikan seluruh sesi komunikasi terenkripsi secara aman.",
    "Optimalisasi pipeline data dilakukan melalui deduplikasi aliran pesan pada message broker berkecepatan tinggi.",
    "Audit berkala terhadap izin akses basis data produksi meminimalkan risiko eksfiltrasi informasi kredensial.",
    "Infrastruktur jaringan virtual privat menghubungkan pusat data lokal dengan klaster komputasi terdistribusi.",
    "Pembaruan perangkat lunak backend dilakukan dengan pendekatan rolling update agar layanan tetap beroperasi tanpa henti.",
    "Mekanisme failover otomatis akan mengalihkan lalu lintas data ke replika sekunder jika node utama mengalami gangguan.",
    "Implementasi firewall aplikasi web memblokir paket berbahaya yang mencoba menyusup melalui celah injeksi kode.",
    "Sinkronisasi berkas konfigurasi microservices dikelola secara terpusat melalui repositori kontrol versi internal.",
    "Pengujian beban berkala menunjukkan bahwa kapasitas server mampu menangani lonjakan transaksi harian secara stabil.",
    "Kebijakan retensi log operasional mengharuskan pengarsipan data aktivitas sistem selama minimal tiga ratus enam puluh hari.",
    "Integrasi sistem pemantauan telemetri memungkinkan deteksi anomali performa sebelum berdampak pada pengguna akhir.",
]


def generate_long_test2(seed: int = SEED_LONG) -> list[dict]:
    rng = random.Random(seed)
    records = []
    seen_texts = set()

    def make_long_name() -> str:
        f = rng.choice(FRESH_FIRST_NAMES)
        l = rng.choice(FRESH_LAST_NAMES)
        return f"{f} {l}"

    name_templates = [
        "Harap hubungi {name} untuk mendapatkan informasi lebih lanjut terkait koordinasi ini.",
        "Laporan pengujian teknis telah diserahkan langsung kepada {name} kemarin sore.",
        "Pertemuan evaluasi kinerja kuartalan akan dipimpin oleh {name} pada hari kerja berikutnya.",
        "Dokumen spesifikasi arsitektur sistem disusun bersama {name} secara komprehensif.",
        "Seluruh catatan integrasi modul disetujui oleh {name} setelah melalui peninjauan mendalam.",
    ]

    for idx in range(100):
        while True:
            target_len = rng.randint(1000, 3500)
            num_names = rng.randint(1, 3)

            slots = ["start", "middle", "boundary", "end"]
            chosen_slots = sorted(rng.sample(slots, num_names), key=lambda s: ["start", "middle", "boundary", "end"].index(s))

            paragraphs = []
            gold_entities = []
            curr_pos = 0

            # Build long text segment by segment
            for slot in chosen_slots:
                # Add fillers before name
                n_fillers = rng.randint(2, 4)
                for _ in range(n_fillers):
                    p = rng.choice(LONG_FILLER_PARAGRAPHS)
                    paragraphs.append(p)

                name_val = make_long_name()
                name_sent = rng.choice(name_templates).format(name=name_val)
                paragraphs.append(name_sent)

            # Add trailing fillers
            while len(" ".join(paragraphs)) < target_len:
                paragraphs.append(rng.choice(LONG_FILLER_PARAGRAPHS))

            full_text = " ".join(paragraphs)
            if len(full_text) > target_len + 100:
                full_text = full_text[:target_len].rstrip() + "."

            # Locate all names in full_text
            gold = []
            all_found = True
            for p in paragraphs:
                for tmpl in name_templates:
                    prefix = tmpl.split("{name}")[0]
                    if prefix in p:
                        # extract name
                        m = re.search(re.escape(prefix) + r"([A-Z][a-z]+ [A-Z][a-z]+)", p)
                        if m:
                            val = m.group(1)
                            for match in re.finditer(re.escape(val), full_text):
                                s, e = match.start(), match.end()
                                if not any(g["start"] <= s and e <= g["end"] for g in gold):
                                    gold.append({"type": "PERSON", "start": s, "end": e, "value": val, "slot": "slot"})
            gold.sort(key=lambda g: g["start"])

            if not gold:
                continue

            can_text = full_text.strip().lower()
            if can_text in all_prior_texts or can_text in seen_texts:
                continue

            for g in gold:
                assert full_text[g["start"]:g["end"]] == g["value"]
                assert g["value"].lower() not in all_prior_names

            seen_texts.add(can_text)
            records.append({
                "id": idx,
                "target_len": target_len,
                "actual_len": len(full_text),
                "text": full_text,
                "gold": gold,
                "entities": gold,
                "gold_person": gold,
            })
            break

    assert len(records) == 100
    return records


def main():
    print("Generating SYNTH-TEST-3 (500 prompts, seed 2027)...")
    test3 = generate_synth_test3(SEED_SYNTH)
    out_test3 = ART / "synth_test3_500_prompts.jsonl"
    with open(out_test3, "w", encoding="utf-8") as f:
        for r in test3:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    sha_test3 = hashlib.sha256(out_test3.read_bytes()).hexdigest()
    print(f"SYNTH-TEST-3 generated: {len(test3)} prompts.")
    print(f"  Path: {out_test3}")
    print(f"  SHA-256: {sha_test3}")

    print("\nGenerating LONG-TEST-2 (100 prompts, seed 2028)...")
    long2 = generate_long_test2(SEED_LONG)
    out_long2 = ART / "long_test2_100_prompts.jsonl"
    with open(out_long2, "w", encoding="utf-8") as f:
        for r in long2:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    sha_long2 = hashlib.sha256(out_long2.read_bytes()).hexdigest()
    print(f"LONG-TEST-2 generated: {len(long2)} prompts.")
    print(f"  Path: {out_long2}")
    print(f"  SHA-256: {sha_long2}")

    # Summary of disjointness
    test3_names = {g["value"].lower() for r in test3 for g in r["gold"]}
    long2_names = {g["value"].lower() for r in long2 for g in r["gold"]}
    print(f"\nDisjointness Audit:")
    print(f"  SYNTH-TEST-3 unique names: {len(test3_names)}")
    print(f"  Overlap with prior names:  {len(test3_names & all_prior_names)}")
    print(f"  LONG-TEST-2 unique names:  {len(long2_names)}")
    print(f"  Overlap with prior names:  {len(long2_names & all_prior_names)}")
    assert len(test3_names & all_prior_names) == 0, "Test 3 name collision!"
    assert len(long2_names & all_prior_names) == 0, "Long Test 2 name collision!"


if __name__ == "__main__":
    main()
