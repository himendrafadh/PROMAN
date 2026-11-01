from __future__ import annotations

import ast
import difflib
import hashlib
import json
import random
import string
import sys
from collections import Counter
from contextlib import ExitStack
from importlib.metadata import version
from pathlib import Path

from faker import Faker

SEED = 20270214
N_PER_CATEGORY = 100
CATEGORIES = ("formal", "colloquial", "mixed", "lowercase", "control")
FAMILIES = ("formal", "colloquial", "mixed")
DIAG = Path(__file__).resolve().parent
ROOT = DIAG.parents[1]
ARTIFACTS = DIAG / "artifacts"
FROZEN = ARTIFACTS / "synth_test2_frozen.jsonl"
MANIFEST = ARTIFACTS / "synth_test2_manifest.json"
DEV_SOURCE = DIAG / "synthetic_person_eval.py"
DEV_PROMPTS = ARTIFACTS / "synthetic_person_prompts.jsonl"
TEST1_SOURCE = DIAG / "freeze_synth_test.py"
TEST1_FROZEN = ARTIFACTS / "synth_test_frozen.jsonl"
TEST1_MANIFEST = ARTIFACTS / "synth_test_manifest.json"
TITLE_PROBABILITIES = {"formal": 0.45, "colloquial": 0.0, "mixed": 0.25}
NAME_LENGTH_PROBABILITIES = {"2": 0.70, "1": 0.15, "3": 0.15}
COMMON_LAST_PROBABILITY = 0.30
SECOND_NAME_PROBABILITY = 0.30
MIDDLE_FIRST_NAME_PROBABILITY = 0.50
RATIO_LIMIT = 0.8
POSITIONS = (
    "initial", "after_verb", "after_preposition", "in_list",
    "after_title_only", "possessive", "quoted_or_addressed", "final",
)
REQUIRED_POSITIONS = (
    "initial", "after_verb", "after_preposition", "in_list", "possessive", "final",
)
REGISTERS = ("formal", "colloquial", "code_mixed_en")
NAME_FIELDS = ("name", "name2", "name3")


def T(text, position, register, fixed_title=""):
    return {
        "text": text, "position": position, "register": register,
        "has_list": "{name3}" in text, "fixed_title": fixed_title,
    }


# Every tag below is written by hand; none is derived from model output.
FORMAL_TEMPLATES = [
    T("{title}{name} diminta menyiapkan bahan paparan untuk lokakarya triwulan.{extra}",
      "initial", "formal"),
    T("{title}{name} telah menyelesaikan seluruh tahapan seleksi administrasi.{extra}",
      "initial", "formal"),
    T("Direksi telah mengangkat {title}{name} sebagai ketua tim penilai independen.{extra}",
      "after_verb", "formal"),
    T("Komite etik memanggil {title}{name} untuk dimintai klarifikasi tertulis.{extra}",
      "after_verb", "formal"),
    T("Laporan pertanggungjawaban disusun berdasarkan keterangan dari {title}{name} selaku saksi.{extra}",
      "after_preposition", "formal"),
    T("Kunjungan lapangan dilaksanakan bersama {title}{name} pada pekan kedua.{extra}",
      "after_preposition", "formal"),
    T("Anggota panel yang hadir meliputi {title}{name}, {name2}, dan {name3}.",
      "in_list", "formal"),
    T("Kendaraan dinas {title}{name} terparkir di area basemen gedung utama.{extra}",
      "possessive", "formal"),
    T("Rekomendasi {title}{name} menjadi bahan pertimbangan utama dewan pengarah.{extra}",
      "possessive", "formal"),
    T("Naskah akademik tersebut ditandatangani oleh {title}{name}.{extra}",
      "final", "formal"),
    T("Sambutan pembuka akan disampaikan oleh Bapak {name} mewakili pimpinan.{extra}",
      "after_title_only", "formal", fixed_title="Bapak"),
    T("Dengan hormat, {title}{name}, kami sampaikan bahwa pengajuan Anda telah diterima.{extra}",
      "quoted_or_addressed", "formal"),
]
COLLOQUIAL_TEMPLATES = [
    T("{name} lagi nungguin kabar dari panitia soal jadwal gladi bersih.{extra}",
      "initial", "colloquial"),
    T("{name} bilang motornya mogok di depan minimarket, jadi telat dikit.{extra}",
      "initial", "colloquial"),
    T("kemarin aku nganterin {name} ke stasiun pagi-pagi banget.{extra}",
      "after_verb", "colloquial"),
    T("coba tanyain {name} deh, siapa tau dia masih nyimpen fotonya.{extra}",
      "after_verb", "colloquial"),
    T("buku catatannya ketinggalan di rumah sama {name} kayaknya.{extra}",
      "after_preposition", "colloquial"),
    T("barusan telponan bareng {name} bahas rencana liburan.{extra}",
      "after_preposition", "colloquial"),
    T("yang ikut nonton nanti {name}, {name2}, sama {name3} ya.",
      "in_list", "colloquial"),
    T("motor {name} dipinjem dulu sama anak kos sebelah.{extra}",
      "possessive", "colloquial"),
    T("laptop {name} masih di tempat servis, makanya belum balik.{extra}",
      "possessive", "colloquial"),
    T("yang jago banget main gitar di acara semalem itu ya {name}.{extra}",
      "final", "colloquial"),
    T("tolong sampein salam ke kak {name} ya, makasih banyak.{extra}",
      "after_title_only", "colloquial", fixed_title="kak"),
    T("eh {name}, kamu dicariin satpam tuh dari tadi.{extra}",
      "quoted_or_addressed", "colloquial"),
]
MIXED_TEMPLATES = [
    T("{title}{name} will share the slide deck setelah sesi tanya jawab.{extra}",
      "initial", "code_mixed_en"),
    T("{title}{name} sudah confirm kehadiran untuk dinner gathering besok malam.{extra}",
      "initial", "code_mixed_en"),
    T("Please invite {title}{name} ke kickoff meeting hari Kamis.{extra}",
      "after_verb", "code_mixed_en"),
    T("Tolong forward draft proposal ini ke tim legal, lalu ping {title}{name} untuk feedback.{extra}",
      "after_verb", "code_mixed_en"),
    T("Thanks to {title}{name}, bug di modul login akhirnya ketemu.{extra}",
      "after_preposition", "code_mixed_en"),
    T("Sesi mentoring dijadwalkan together with {title}{name} setiap Jumat sore.{extra}",
      "after_preposition", "code_mixed_en"),
    T("Tim reviewer terdiri dari {title}{name}, {name2}, and {name3}.",
      "in_list", "code_mixed_en"),
    T("Please check {title}{name}'s calendar sebelum membuat booking baru.{extra}",
      "possessive", "code_mixed_en"),
    T("Feedback {title}{name} on the draft sangat membantu tim product.{extra}",
      "possessive", "code_mixed_en"),
    T("Pemenang hackathon tahun ini adalah team yang dipimpin oleh {title}{name}.{extra}",
      "final", "code_mixed_en"),
    T("Mohon share link zoom ke Mr. {name} sebelum standup dimulai.{extra}",
      "after_title_only", "code_mixed_en", fixed_title="Mr."),
    T("Hi {title}{name}, your reimbursement sudah kami proses hari ini.{extra}",
      "quoted_or_addressed", "code_mixed_en"),
]
EXTRA_TEMPLATES = {
    "formal": T(" Catatan serupa turut dikirimkan ke {name2}.", "after_preposition", "formal"),
    "colloquial": T(" Btw, {name2} juga lagi nyariin kamu.", "initial", "colloquial"),
    "mixed": T(" Please loop in {name2} as well.", "after_verb", "code_mixed_en"),
}
GENERIC_CONTROL_TEMPLATES = [
    "Jabarkan langkah audit akses pengguna pada {sistem} {waktu}.",
    "Seberapa sering {dokumen} perlu diarsipkan di {sistem}?",
    "Rumuskan standar penamaan berkas untuk {dokumen} di {sistem}.",
    "Apa dampak pembaruan perangkat lunak terhadap {sistem} {waktu}?",
    "Siapkan daftar tugas pemeliharaan rutin bagi {sistem}.",
    "Jelaskan cara memindai {dokumen} agar ukuran berkasnya tetap kecil.",
    "Buatkan bagan alur persetujuan {dokumen} sebelum masuk ke {sistem}.",
    "Mengapa {sistem} sering melambat {waktu}?",
    "Berikan contoh kebijakan retensi untuk {dokumen} di {sistem}.",
    "Apa saja hak akses minimum yang dibutuhkan untuk membuka {dokumen}?",
    "Tuliskan panduan singkat memulihkan {sistem} setelah gangguan {waktu}.",
    "Bandingkan format PDF dan DOCX untuk menyimpan {dokumen} dalam {sistem}.",
]
ENTITY_CONTROL_TEMPLATES = [
    "Berapa lama proses verifikasi akun korporat di {org} {waktu}?",
    "Sebutkan keunggulan jaringan kantor cabang {org} di {kota}.",
    "Bagaimana reputasi layanan pelanggan {org} menurut ulasan di {kota}?",
    "Rencanakan perjalanan dinas ke {kota} dengan memanfaatkan promo {org}.",
    "Adakah gerai atau titik layanan {org} di sekitar {kota}?",
    "Jelaskan sejarah singkat {org} dan perkembangannya di {kota}.",
    "Buat tabel perbandingan tarif {org} untuk pengiriman ke {kota}.",
    "Apa saja syarat pengajuan kerja sama dengan {org} {waktu}?",
    "Tolong terjemahkan siaran pers {org} tentang ekspansi ke {kota}.",
    "Seperti apa kebijakan pengembalian dana yang diterapkan {org}?",
    "Cari jam operasional kantor {org} di {kota} {waktu}.",
    "Ringkaslah laporan tahunan {org} untuk wilayah {kota}.",
]
COMMON_CONTROL_TEMPLATES = [
    "Pisahkan kata {word} menjadi suku kata dan tandai tekanannya.",
    "Apakah kata {word} termasuk kelas nomina atau adjektiva?",
    "Buatlah teka-teki silang yang jawabannya adalah kata {word}.",
    "Ubah kata {word} menjadi bentuk jamak dengan pengulangan.",
    "Bandingkan panjang kata {word} dengan kata {word2} dalam huruf.",
    "Sebutkan padanan kata {word} dalam bahasa Inggris.",
    "Tulis dua kalimat tanya yang memuat kata {word}.",
    "Susun akrostik sederhana dari huruf awal kata {word}.",
    "Bagaimana lafal kata {word} menurut PUEBI?",
    "Carikan kata turunan dari {word}.",
    "Pilih kata mana yang lebih sering dipakai: {word} atau {word2}?",
    "Hitung jumlah huruf vokal pada rangkaian {word} dan {word2}.",
]

# New sampling pools; the checks below prove they are disjoint from DEV and TEST-1.
NEW_POOLS = {
    "SYSTEMS": [
        "layanan surel kampus", "gudang data analitik", "platform e-learning",
        "server arsip", "aplikasi absensi", "konsol pemantauan",
        "portal pengadaan", "sistem inventaris",
    ],
    "TIMES": [
        "pada hari Senin pagi", "selama pekan ujian", "setiap awal bulan",
        "menjelang akhir kuartal", "mulai pekan depan", "sepanjang libur panjang",
    ],
    "DOCUMENTS": [
        "notulen rapat", "faktur pembelian", "surat tugas", "laporan audit",
        "formulir klaim", "kontrak vendor", "rekap presensi",
    ],
    "ORGS": [
        "Bank Negara Indonesia", "Traveloka", "Bukalapak", "Shopee Indonesia",
        "Garuda Indonesia", "Kementerian Kesehatan", "Institut Teknologi Bandung",
        "Universitas Gadjah Mada", "Indosat Ooredoo", "Telkomsel", "Pelindo",
        "PLN Nusantara", "Blibli",
    ],
    "CITIES": [
        "Semarang", "Makassar", "Palembang", "Denpasar", "Balikpapan",
        "Malang", "Pontianak", "Manado", "Padang", "Pekanbaru",
    ],
    "COMMON_WORDS_CONTROL": [
        "melati", "pelangi", "mutiara", "bintang", "surya", "senja", "embun",
        "lintang", "cahaya", "samudra", "karang", "bukit", "damai", "rimba",
        "kencana", "permata", "intan", "kenanga", "mawar", "cempaka",
        "anggrek", "merdeka",
    ],
}


def canonical(text: str) -> str:
    return " ".join(text.casefold().split())


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dev_literals() -> dict:
    # Parse literal assignments only; never import or execute the DEV evaluator.
    tree = ast.parse(DEV_SOURCE.read_text(encoding="utf-8"))
    wanted = {
        "COMMON_LAST_NAMES", "TITLES", "SYSTEMS", "TIMES", "DOCUMENTS",
        "ORGS", "CITIES", "COMMON_WORDS_CONTROL",
    }
    values = {}
    templates = []
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        for target in node.targets:
            if not isinstance(target, ast.Name):
                continue
            name = target.id
            if name in wanted or name.endswith("_TEMPLATES"):
                value = ast.literal_eval(node.value)
                if name in wanted:
                    values[name] = value
                else:
                    templates.extend(value.values() if isinstance(value, dict) else value)
    assert set(values) == wanted, "Missing DEV sampling definitions"
    assert len(templates) == 73, "Unexpected DEV template definitions"
    values["dev_templates"] = templates
    return values


def load_test1() -> tuple[dict, dict]:
    manifest = json.loads(TEST1_MANIFEST.read_text(encoding="utf-8"))
    definitions = manifest["template_definitions"]
    assert len(definitions) == 63, "Unexpected TEST-1 template definitions"
    return manifest, definitions


def load_prompt_texts(path: Path) -> tuple[set[str], dict]:
    assert path.is_file(), "Required prompt source is missing"
    digest = hashlib.sha256()
    texts = set()
    count = 0
    with path.open("rb") as handle:
        for line in handle:
            digest.update(line)
            if not line.strip():
                continue
            item = json.loads(line)
            assert isinstance(item.get("text"), str), "Prompt text schema mismatch"
            texts.add(canonical(item["text"]))
            count += 1
    assert count > 0, "Empty prompt source"
    return texts, {
        "path": path.relative_to(ROOT).as_posix(), "rows": count,
        "sha256": digest.hexdigest(),
    }


def families_map() -> dict[str, list[dict]]:
    return {
        "formal": FORMAL_TEMPLATES,
        "colloquial": COLLOQUIAL_TEMPLATES,
        "mixed": MIXED_TEMPLATES,
    }


def template_definitions() -> dict[str, str]:
    result = {}
    for group, templates in families_map().items():
        for index, template in enumerate(templates, 1):
            result[f"synth_test2_{group}_{index:02d}"] = template["text"]
    controls = {
        "control_safe_generic": GENERIC_CONTROL_TEMPLATES,
        "control_non_person_entity": ENTITY_CONTROL_TEMPLATES,
        "control_common_word": COMMON_CONTROL_TEMPLATES,
    }
    for group, templates in controls.items():
        for index, template in enumerate(templates, 1):
            result[f"synth_test2_{group}_{index:02d}"] = template
    for group, template in EXTRA_TEMPLATES.items():
        result[f"synth_test2_extra_{group}"] = template["text"]
    return result


def template_tags() -> dict[str, dict]:
    tags = {}
    for group, templates in families_map().items():
        for index, template in enumerate(templates, 1):
            tags[f"synth_test2_{group}_{index:02d}"] = {
                "name_position": template["position"],
                "register": template["register"],
                "has_list": template["has_list"],
            }
    for group, template in EXTRA_TEMPLATES.items():
        tags[f"synth_test2_extra_{group}"] = {
            "name_position": template["position"],
            "register": template["register"],
            "has_list": template["has_list"],
        }
    return tags


def fixed_titles() -> dict[str, str]:
    result = {}
    for group, templates in families_map().items():
        for index, template in enumerate(templates, 1):
            if template["fixed_title"]:
                result[f"synth_test2_{group}_{index:02d}"] = template["fixed_title"]
    return result


def skeleton(template: str) -> str:
    # Replace every placeholder with one fixed token; drop the optional extra slot.
    out = ""
    for literal, field, _spec, _conv in string.Formatter().parse(template):
        out += literal
        if field is not None and field != "extra":
            out += "\u00a7"
    return canonical(out)


def check_templates(definitions: dict, dev_templates: list, test1_defs: dict) -> dict:
    """Return violations (by new template id only) and aggregate statistics."""
    violations = []
    dev_canon = {canonical(t) for t in dev_templates}
    test1_canon = {canonical(t) for t in test1_defs.values()}
    dev_skel = {skeleton(t) for t in dev_templates}
    test1_skel = {skeleton(t) for t in test1_defs.values()}
    old_skeletons = sorted(dev_skel | test1_skel)
    max_ratio = 0.0
    worst_id = None
    for template_id, template in definitions.items():
        if canonical(template) in dev_canon | test1_canon:
            violations.append((template_id, "canonical_overlap"))
        mine = skeleton(template)
        if mine in dev_skel | test1_skel:
            violations.append((template_id, "placeholder_identical"))
        for other in old_skeletons:
            ratio = difflib.SequenceMatcher(None, mine, other, autojunk=False).ratio()
            if ratio > max_ratio:
                max_ratio, worst_id = ratio, template_id
            if ratio >= RATIO_LIMIT:
                violations.append((template_id, f"ratio_{ratio:.3f}"))
    return {
        "violations": violations, "max_ratio": max_ratio, "max_ratio_template": worst_id,
        "dev_templates": len(dev_canon), "test1_templates": len(test1_canon),
    }


def check_tags(tags: dict) -> dict:
    for template_id, tag in tags.items():
        assert set(tag) == {"name_position", "register", "has_list"}, "Bad tag keys"
        assert tag["name_position"] in POSITIONS, "Unknown name_position"
        assert tag["register"] in REGISTERS, "Unknown register"
        assert isinstance(tag["has_list"], bool), "has_list must be bool"
        assert (tag["name_position"] == "in_list") == tag["has_list"], "List tag mismatch"
    non_extra = {k: v for k, v in tags.items() if "_extra_" not in k}
    per_position = Counter(v["name_position"] for v in non_extra.values())
    for position in REQUIRED_POSITIONS:
        assert per_position[position] >= 2, "Too few templates for a required position"
    for family in FAMILIES:
        assert sum(1 for k in non_extra if k.startswith(f"synth_test2_{family}_")) >= 12
    return {
        "name_position_counts": dict(per_position),
        "register_counts": dict(Counter(v["register"] for v in non_extra.values())),
        "list_templates": sum(v["has_list"] for v in non_extra.values()),
    }


def render(template: str, values: dict[str, str]) -> tuple[str, list[dict]]:
    text = ""
    gold = []
    for literal, field, spec, conversion in string.Formatter().parse(template):
        text += literal
        if field is None:
            continue
        assert not spec and conversion is None, "Unsupported template formatting"
        value = values[field]
        start = len(text)
        text += value
        if field in NAME_FIELDS:
            gold.append({
                "entity_type": "PERSON", "start": start,
                "end": len(text), "value": value,
            })
    return text, gold


def generate(pools: dict, new_pools: dict, blocked: dict[str, set[str]]) -> tuple[list[dict], dict]:
    rng = random.Random(SEED)
    fake = Faker("id_ID")
    fake.seed_instance(SEED)
    records = []
    seen = set()
    stats = Counter()
    families = families_map()
    control_counter = Counter()

    def part(factory) -> str:
        while True:
            value = factory()
            if value and not any(ch.isspace() for ch in value):
                return value

    def make_name(local: Counter) -> tuple[str, int]:
        draw = rng.random()
        if draw < NAME_LENGTH_PROBABILITIES["2"]:
            length = 2
        elif draw < NAME_LENGTH_PROBABILITIES["2"] + NAME_LENGTH_PROBABILITIES["1"]:
            length = 1
        else:
            length = 3
        first = part(fake.first_name)
        if length == 1:
            return first, 1
        common = rng.random() < COMMON_LAST_PROBABILITY
        last = rng.choice(pools["COMMON_LAST_NAMES"]) if common else part(fake.last_name)
        local["sampled_common_last_names"] += int(common)
        if length == 2:
            return f"{first} {last}", 2
        if rng.random() < MIDDLE_FIRST_NAME_PROBABILITY:
            middle = part(fake.first_name)
            local["middle_from_first_name"] += 1
        else:
            middle = part(fake.last_name)
            local["middle_from_last_name"] += 1
        return f"{first} {middle} {last}", 3

    for category in CATEGORIES:
        for index in range(N_PER_CATEGORY):
            accepted = False
            for _attempt in range(5000):
                lower = category == "lowercase" or (category == "control" and index >= 50)
                local_stats = Counter()
                if category != "control":
                    if category == "lowercase":
                        family = FAMILIES[index % 3]
                        template_index = (index // 3) % len(families[family])
                    else:
                        family = category
                        template_index = index % len(families[family])
                    template = families[family][template_index]
                    template_id = f"synth_test2_{family}_{template_index + 1:02d}"
                    is_list = template["has_list"]
                    names, lengths = [], []

                    def add_name() -> None:
                        for _ in range(5000):
                            name, length = make_name(local_stats)
                            if name.casefold() not in {n.casefold() for n in names}:
                                names.append(name)
                                lengths.append(length)
                                return
                        raise RuntimeError("Unique name unavailable")

                    add_name()
                    if is_list:
                        add_name()
                        add_name()
                        extra_id = None
                    else:
                        if rng.random() < SECOND_NAME_PROBABILITY:
                            add_name()
                            extra_id = f"synth_test2_extra_{family}"
                        else:
                            extra_id = None
                    if "{title}" in template["text"]:
                        title = (
                            "" if rng.random() >= TITLE_PROBABILITIES[family]
                            else rng.choice(pools["TITLES"])
                        )
                    else:
                        title = ""
                    full_template = template["text"].replace(
                        "{extra}", EXTRA_TEMPLATES[family]["text"] if extra_id else ""
                    )
                    values = {
                        "title": title, "name": names[0],
                        "name2": names[1] if len(names) > 1 else "",
                        "name3": names[2] if len(names) > 2 else "",
                    }
                    if lower:
                        full_template = full_template.lower()
                        values = {key: value.lower() for key, value in values.items()}
                    text, gold = render(full_template, values)
                    expected = [n.lower() if lower else n for n in names]
                    assert len(gold) == len(names) == len(lengths), "Unexpected span count"
                    assert [g["value"] for g in gold] == expected, "Gold value mismatch"
                    for span, length in zip(gold, lengths):
                        value = span["value"]
                        assert text[span["start"]:span["end"]] == value, "Invalid gold offsets"
                        assert span["end"] - span["start"] == len(value), "Gold length mismatch"
                        assert len(value.split()) == length, "Gold token length mismatch"

                        if lower:
                            assert value == value.lower(), "Gold casing mismatch"
                    local_stats["names"] = len(names)
                    local_stats[f"prompts_{family}"] = 1
                    item = {
                        "template_type": family,
                        "title": (title or template["fixed_title"]).strip(),
                        "template_id": template_id, "extra_template_id": extra_id,
                        "name_token_lengths": list(lengths),
                    }
                else:
                    local = index % 50
                    if local < 30:
                        subtype, templates = "safe_generic", GENERIC_CONTROL_TEMPLATES
                    elif local < 40:
                        subtype, templates = "non_person_entity", ENTITY_CONTROL_TEMPLATES
                    else:
                        subtype, templates = "common_word", COMMON_CONTROL_TEMPLATES
                    template_index = control_counter[subtype] % len(templates)
                    template_id = f"synth_test2_control_{subtype}_{template_index + 1:02d}"
                    if subtype == "safe_generic":
                        values = {
                            "sistem": rng.choice(new_pools["SYSTEMS"]),
                            "waktu": rng.choice(new_pools["TIMES"]),
                            "dokumen": rng.choice(new_pools["DOCUMENTS"]),
                        }
                    elif subtype == "non_person_entity":
                        values = {
                            "org": rng.choice(new_pools["ORGS"]),
                            "kota": rng.choice(new_pools["CITIES"]),
                            "waktu": rng.choice(new_pools["TIMES"]),
                        }
                    else:
                        word = rng.choice(new_pools["COMMON_WORDS_CONTROL"])
                        values = {
                            "word": word,
                            "word2": rng.choice([
                                w for w in new_pools["COMMON_WORDS_CONTROL"] if w != word
                            ]),
                        }
                    text, gold = render(templates[template_index], values)
                    if lower:
                        text = text.lower()
                    assert gold == [], "Control must not contain PERSON spans"
                    item = {
                        "template_type": "control", "template_id": template_id,
                        "extra_template_id": None, "control_subtype": subtype,
                        "title": "", "name_token_lengths": [],
                    }
                key = canonical(text)
                for label, texts in blocked.items():
                    assert key not in texts, f"SYNTH-TEST-2 collides with {label}"
                if key in seen:
                    continue
                seen.add(key)
                if category == "control":
                    control_counter[subtype] += 1
                item.update({
                    "id": f"synth_test2_{len(records):04d}", "category": category,
                    "case": "lower" if lower else "normal", "text": text,
                    "gold_person": gold, "control": category == "control",
                })
                records.append(item)
                stats.update(local_stats)
                accepted = True
                break
            assert accepted, "Unique prompt generation exhausted"
    assert len(records) == len(seen) == 500, "Incorrect unique row count"
    assert Counter(r["category"] for r in records) == Counter({
        c: 100 for c in CATEGORIES
    }), "Category mismatch"
    for label, texts in blocked.items():
        assert not (seen & texts), f"{label} text overlap"
    controls = [r for r in records if r["control"]]
    assert Counter(r["control_subtype"] for r in controls) == Counter({
        "safe_generic": 60, "non_person_entity": 20, "common_word": 20
    }), "Control mix mismatch"
    assert sum(r["case"] == "lower" for r in controls) == 50, "Control casing mismatch"
    for subtype, total in (("safe_generic", 60), ("non_person_entity", 20), ("common_word", 20)):
        assert sum(
            r["case"] == "lower" for r in controls if r["control_subtype"] == subtype
        ) == total // 2, "Control subtype casing mismatch"
    assert all(not r["gold_person"] for r in controls), "Control gold must be empty"
    assert all(
        r["name_token_lengths"] == [len(g["value"].split()) for g in r["gold_person"]]
        for r in records
    ), "Token length record mismatch"
    return records, dict(stats)


def main() -> None:
    if not __debug__:
        raise RuntimeError("Assertions must be enabled")
    check_only = "--check-templates" in sys.argv
    if not check_only and (FROZEN.exists() or MANIFEST.exists()):
        raise FileExistsError("Refusing to overwrite frozen artifacts")

    dev = dev_literals()
    test1_manifest, test1_defs = load_test1()
    definitions = template_definitions()
    tags = template_tags()
    assert set(tags) == {k for k in definitions if "_control_" not in k}, "Tag/template mismatch"
    tag_summary = check_tags(tags)
    new_canon = {canonical(t) for t in definitions.values()}
    assert len(definitions) == len(new_canon), "Duplicate new template definitions"
    assert len(definitions) == 36 + 36 + 3, "Unexpected new template count"
    template_check = check_templates(definitions, dev["dev_templates"], test1_defs)
    if check_only:
        print(json.dumps({
            "templates": len(definitions),
            "violations": template_check["violations"],
            "max_ratio": round(template_check["max_ratio"], 4),
            "max_ratio_template": template_check["max_ratio_template"],
            "tags": tag_summary,
        }, indent=2))
        return
    assert not template_check["violations"], "Template overlap with DEV/TEST-1"

    # New sampling pools must be disjoint from DEV and TEST-1 pools.
    test1_pools = test1_manifest["sampling_pools"]
    pool_checks = {}
    for name, values in NEW_POOLS.items():
        assert len(values) == len(set(values)), "Duplicate pool entry"
        old = {canonical(v) for v in dev[name]} | {canonical(v) for v in test1_pools[name]}
        assert not ({canonical(v) for v in values} & old), "Pool overlap with DEV/TEST-1"
        pool_checks[name] = {"new": len(values), "overlap_with_dev_or_test1": 0}

    dev_texts, dev_prompt_source = load_prompt_texts(DEV_PROMPTS)
    test1_texts, test1_prompt_source = load_prompt_texts(TEST1_FROZEN)
    assert test1_prompt_source["sha256"] == test1_manifest["sha256"], "TEST-1 frozen hash mismatch"
    blocked = {"DEV": dev_texts, "TEST-1": test1_texts}
    records, realized = generate(dev, NEW_POOLS, blocked)

    used_ids = {r["template_id"] for r in records} | {
        r["extra_template_id"] for r in records if r["extra_template_id"]
    }
    assert used_ids == set(definitions), "Unused or unknown template IDs"
    payload = b"".join(
        (json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
        for r in records
    )
    digest = hashlib.sha256(payload).hexdigest()
    counts = dict(Counter(r["category"] for r in records))
    noncontrol = [r for r in records if not r["control"]]
    length_counts = Counter(n for r in noncontrol for n in r["name_token_lengths"])
    length_counts_by_category = {
        c: dict(sorted(Counter(
            n for r in noncontrol if r["category"] == c for n in r["name_token_lengths"]
        ).items()))
        for c in CATEGORIES if c != "control"
    }
    realized_counts = dict(realized)
    realized_counts.update({
        "name_token_length_counts": {str(k): length_counts[k] for k in (1, 2, 3)},
        "name_token_length_counts_by_category": length_counts_by_category,
        "title_counts_by_template_type": {
            fam: sum(1 for r in noncontrol if r["template_type"] == fam
                     and r["title"] and r["template_id"] not in fixed_titles())
            for fam in FAMILIES
        },
        "fixed_title_prompts": sum(r["template_id"] in fixed_titles() for r in noncontrol),
        "second_name_prompts": sum(bool(r["extra_template_id"]) for r in noncontrol),
        "list_prompts": sum(len(r["name_token_lengths"]) == 3 for r in noncontrol),
        "template_use_counts": dict(Counter(r["template_id"] for r in records)),
    })
    manifest = {
        "dataset": "SYNTH-TEST-2", "seed": SEED, "rows": len(records),
        "file": FROZEN.relative_to(ROOT).as_posix(), "sha256": digest,
        "encoding": "UTF-8", "newline": "LF",
        "faker_version": version("Faker"), "faker_locale": "id_ID",
        "category_counts": counts,
        "control_counts": dict(Counter(
            r["control_subtype"] for r in records if r["control"]
        )),
        "control_case_counts": dict(Counter(
            r["case"] for r in records if r["control"]
        )),
        "sampling_policy": {
            "name": "Faker id_ID names of 1, 2 or 3 tokens; no fabricated suffixes",
            "name_token_length_probabilities": NAME_LENGTH_PROBABILITIES,
            "name_token_length_shapes": {
                "1": "first_name",
                "2": "first_name + last component",
                "3": "first_name + middle (first_name or last component) + last component",
            },
            "middle_first_name_probability": MIDDLE_FIRST_NAME_PROBABILITY,
            "common_last_probability_per_name": COMMON_LAST_PROBABILITY,
            "common_last_sampling": "Uniform choice from DEV COMMON_LAST_NAMES, otherwise Faker last_name; not applied to 1-token names",
            "second_name_probability": SECOND_NAME_PROBABILITY,
            "second_name_scope": "Non-list templates only; list templates always contain three names and no extra",
            "title_probabilities": TITLE_PROBABILITIES,
            "title_sampling": "Applied only to templates with a {title} slot; fixed-title templates carry their literal title",
            "lowercase_template_cycle": list(FAMILIES),
            "lowercase_template_index": "family = index % 3; template = (index // 3) % len(family templates)",
            "control_mix_per_50": {
                "safe_generic": 30, "non_person_entity": 10, "common_word": 10,
            },
            "control_template_index": "Running per-subtype counter modulo the subtype template count",
            "control_lowercase": "Last 50 rows, with equal casing split within every subtype",
            "randomness": "random.Random(seed) and isolated Faker.seed_instance(seed); retry internal duplicate text only",
        },
        "sampling_pools": {
            "COMMON_LAST_NAMES": dev["COMMON_LAST_NAMES"],
            "TITLES": dev["TITLES"],
            **NEW_POOLS,
        },
        "realized_sampling_counts": realized_counts,
        "ids": [r["id"] for r in records],
        "template_ids": list(definitions),
        "template_definitions": definitions,
        "template_tags": tags,
        "template_fixed_titles": fixed_titles(),
        "record_templates": [{
            "id": r["id"], "template_id": r["template_id"],
            "extra_template_id": r["extra_template_id"],
        } for r in records],
        "gold_policy": (
            "PERSON spans cover exactly each inserted generated first_name + space + last component. "
            "Added titles and surrounding punctuation are excluded. Offsets are Python Unicode "
            "character indices, start inclusive and end exclusive, in the final cased text. "
            "Lowercase rows have lowercase span values. Controls have no PERSON spans; "
            "organizations, locations, and metalinguistic common words are not PERSON. "
            "TEST-2 extension: a span covers exactly the generated name, which has 1 token "
            "(first_name only), 2 tokens (first_name + last component) or 3 tokens "
            "(first_name + middle first_name or last component + last component); "
            "tokens are never split across spans and 'name_token_lengths' records the "
            "token count of every span in order. Literal titles or address terms inside a "
            "template (for example Bapak, kak, Mr.), possessive suffixes such as 's, "
            "list separators and conjunctions are outside the span; in a list "
            "'A, B, dan C' each name is its own span."
        ),
        "checks": {
            "templates_disjoint_from_dev_ast": True,
            "templates_disjoint_from_test1_manifest": True,
            "placeholder_normalized_templates_disjoint": True,
            "skeleton_ratio_limit": RATIO_LIMIT,
            "skeleton_max_ratio": round(template_check["max_ratio"], 4),
            "skeleton_ratio_violations": 0,
            "dev_template_count": template_check["dev_templates"],
            "test1_template_count": template_check["test1_templates"],
            "new_template_count": len(definitions),
            "unique_texts": len(records),
            "dev_text_collisions": 0, "test1_text_collisions": 0,
            "comparison": "Unicode casefold and whitespace normalization",
            "dev_prompt_source": dev_prompt_source,
            "test1_prompt_source": test1_prompt_source,
            "dev_unique_texts_checked": len(dev_texts),
            "test1_unique_texts_checked": len(test1_texts),
            "pool_checks": pool_checks,
            "tag_summary": tag_summary,
            "gold_offsets_verified": True,
            "evaluation_run": False, "model_loaded": False,
            "person_revision_artifacts_read": False,
            "frozen_outputs_read_back": False,
        },
        "generator_sha256": sha256_file(Path(__file__)),
        "dev_source_sha256": sha256_file(DEV_SOURCE),
        "test1_source_sha256": sha256_file(TEST1_SOURCE),
        "test1_manifest_sha256": sha256_file(TEST1_MANIFEST),
    }
    manifest_bytes = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    # Reserve both exclusively before writing; remove only this run's files on failure.
    created = []
    try:
        with ExitStack() as stack:
            frozen_handle = stack.enter_context(FROZEN.open("xb"))
            created.append(FROZEN)
            manifest_handle = stack.enter_context(MANIFEST.open("xb"))
            created.append(MANIFEST)
            if frozen_handle.write(payload) != len(payload):
                raise OSError("Incomplete frozen write")
            if manifest_handle.write(manifest_bytes) != len(manifest_bytes):
                raise OSError("Incomplete manifest write")
    except BaseException:
        for path in created:
            path.unlink(missing_ok=True)
        raise
    print(json.dumps({
        "counts": {
            "total": len(records), **counts,
            "control_generic": manifest["control_counts"]["safe_generic"],
            "control_nonperson": manifest["control_counts"]["non_person_entity"],
            "control_common": manifest["control_counts"]["common_word"],
            "control_lowercase": manifest["control_case_counts"]["lower"],
            "new_templates": len(definitions),
            "template_collisions": 0,
            "dev_text_collisions": 0, "test1_text_collisions": 0,
        },
        "name_token_length_counts": realized_counts["name_token_length_counts"],
        "skeleton_max_ratio": round(template_check["max_ratio"], 4),
        "sha256": digest,
        "paths": [
            Path(__file__).relative_to(ROOT).as_posix(), manifest["file"],
            MANIFEST.relative_to(ROOT).as_posix(),
        ],
    }, indent=2))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # Do not expose generated text or labels through exception messages.
        raise SystemExit(
            "Freeze failed (" + type(exc).__name__ + "); no generated data displayed."
        ) from None
