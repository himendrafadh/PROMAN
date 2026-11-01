from __future__ import annotations

import ast
import hashlib
import json
import random
import string
from collections import Counter
from contextlib import ExitStack
from importlib.metadata import version
from pathlib import Path

from faker import Faker

SEED = 20261101
N_PER_CATEGORY = 100
CATEGORIES = ("formal", "colloquial", "mixed", "lowercase", "control")
DIAG = Path(__file__).resolve().parent
ROOT = DIAG.parents[1]
ARTIFACTS = DIAG / "artifacts"
FROZEN = ARTIFACTS / "synth_test_frozen.jsonl"
MANIFEST = ARTIFACTS / "synth_test_manifest.json"
OLD_SOURCE = DIAG / "synthetic_person_eval.py"
TITLE_PROBABILITIES = {"formal": 0.45, "colloquial": 0.0, "mixed": 0.25}

FORMAL_TEMPLATES = [
    "Notulen sidang mencatat {title}{name} sebagai penyampai usulan pertama.{extra}",
    "Penyerahan sertifikat kepada {title}{name} akan dilaksanakan setelah sesi penutupan.{extra}",
    "Panitia menetapkan {title}{name} sebagai narahubung kegiatan pelatihan.{extra}",
    "Dalam daftar kehadiran, {title}{name} tercatat mengikuti seluruh sesi.{extra}",
    "Permintaan akses laboratorium untuk {title}{name} menunggu pengesahan sekretariat.{extra}",
    "Salinan keputusan bagi {title}{name} tersedia di loket pelayanan.{extra}",
    "Pada agenda berikutnya, {title}{name} dijadwalkan memaparkan hasil kunjungan.{extra}",
    "Tanda terima perlengkapan telah diserahkan langsung kepada {title}{name}.{extra}",
    "Sekretariat menyediakan ruang konsultasi bagi {title}{name} pada sesi kedua.{extra}",
    "Pelaksanaan serah terima inventaris akan disaksikan oleh {title}{name}.{extra}",
]
COLLOQUIAL_TEMPLATES = [
    "barusan {name} ngajak patungan buat beli kado, kamu ikut nggak?{extra}",
    "titip bilang ke {name}, kuncinya ada di laci sebelah kiri ya.{extra}",
    "wah, {name} ternyata udah nyiapin camilan buat perjalanan kita.{extra}",
    "besok jemput {name} di halte depan kampus aja, jangan di gerbang.{extra}",
    "aku pinjem payung punya {name} dulu soalnya hujannya deres banget.{extra}",
    "kalau {name} nanyain kabel charger, bilang ada di tasku ya.{extra}",
    "yuk bantuin {name} beresin meja abis acara nanti.{extra}",
    "tadi {name} cerita kalau sepedanya baru selesai diservis.{extra}",
    "jangan lupa sisain kursi buat {name}, dia masih di jalan.{extra}",
    "boleh titip bekal ke {name} nggak, kulkasku lagi penuh nih.{extra}",
]
MIXED_TEMPLATES = [
    "For the workshop recap, {title}{name} akan membagikan catatan diskusinya.{extra}",
    "Tambahkan {title}{name} ke waiting list untuk sesi hands-on berikutnya.{extra}",
    "The equipment handover untuk {title}{name} berlangsung setelah lunch break.{extra}",
    "Di halaman acknowledgments, mention kontribusi {title}{name} pada pilot project.{extra}",
    "Reserve a visitor badge buat {title}{name} di reception desk lantai dasar.{extra}",
    "Untuk sesi lightning talk, {title}{name} mendapat slot sebelum coffee break.{extra}",
    "Assign {title}{name} sebagai moderator di breakout room nomor dua.{extra}",
    "The travel itinerary milik {title}{name} mencakup transit selama dua jam.{extra}",
    "Masukkan {title}{name} dalam speaker lineup setelah opening remarks.{extra}",
    "Before the rehearsal starts, antarkan {title}{name} ke backstage area.{extra}",
]
EXTRA_TEMPLATES = {
    "formal": " Tembusan agenda yang sama ditujukan kepada {name2}.",
    "colloquial": " Oh iya, {name2} juga pengen ikutan ngobrol.",
    "mixed": " Add {name2} juga ke participant roster.",
}
GENERIC_CONTROL_TEMPLATES = [
    "Susun panduan pencadangan otomatis untuk {sistem} {waktu}.",
    "Berapa kapasitas penyimpanan yang diperlukan {sistem} untuk {dokumen}?",
    "Uraikan risiko membuka {dokumen} dari {sistem} melalui jaringan publik.",
    "Tuliskan urutan pemulihan {sistem} setelah listrik padam {waktu}.",
    "Adakah batas ukuran unggahan {dokumen} pada {sistem}?",
    "Buat daftar pemeriksaan enkripsi {dokumen} sebelum diunggah ke {sistem}.",
    "Sebutkan indikator kesehatan {sistem} yang perlu dipantau {waktu}.",
    "Bandingkan penyimpanan lokal dan cloud untuk {dokumen} pada {sistem}.",
    "Rancang penamaan folder agar {dokumen} pada {sistem} mudah ditelusuri.",
    "Terangkan dampak zona waktu pada pencatatan log {sistem} {waktu}.",
]
ENTITY_CONTROL_TEMPLATES = [
    "Bandingkan opsi konektivitas {org} untuk cabang di {kota}.",
    "Tampilkan daftar kanal resmi {org} yang melayani wilayah {kota}.",
    "Uraikan persyaratan migrasi arsip ke layanan {org} {waktu}.",
    "Carikan informasi akses transportasi menuju fasilitas {org} di {kota}.",
    "Ringkas pengumuman kebijakan privasi terbaru dari {org}.",
    "Susun pertanyaan tentang ketersediaan jaringan {org} di {kota}.",
    "Bandingkan cakupan layanan {org} di {kota} dengan wilayah lain.",
    "Terangkan prosedur pendaftaran akun institusi melalui {org}.",
    "Rangkum pilihan koneksi cadangan untuk layanan {org} {waktu}.",
    "Cari ketentuan aksesibilitas fasilitas {org} di {kota}.",
]
COMMON_CONTROL_TEMPLATES = [
    "Kelompokkan kata {word} berdasarkan jumlah suku katanya.",
    "Tuliskan kata {word} dengan pemisahan huruf memakai tanda hubung.",
    "Bandingkan jumlah huruf pada kata {word} dan {word2}.",
    "Tentukan vokal yang muncul dalam kata {word}.",
    "Susun latihan ejaan yang memakai kosakata {word}.",
    "Cari rima untuk kata {word} dalam latihan puisi.",
    "Urutkan kata {word} dan {word2} menurut abjad.",
    "Jelaskan perubahan makna kata {word} jika diberi imbuhan.",
    "Beri penjelasan tentang kelas kata untuk kosakata {word}.",
    "Hitung kemunculan konsonan pada kata {word} dan {word2}.",
]


def canonical(text: str) -> str:
    return " ".join(text.casefold().split())


def old_literals() -> dict:
    # Parse literal assignments only; never execute the evaluator or its imports.
    tree = ast.parse(OLD_SOURCE.read_text(encoding="utf-8"))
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
    values["old_templates"] = templates
    return values


def template_definitions() -> dict[str, str]:
    groups = {
        "formal": FORMAL_TEMPLATES,
        "colloquial": COLLOQUIAL_TEMPLATES,
        "mixed": MIXED_TEMPLATES,
        "control_safe_generic": GENERIC_CONTROL_TEMPLATES,
        "control_non_person_entity": ENTITY_CONTROL_TEMPLATES,
        "control_common_word": COMMON_CONTROL_TEMPLATES,
    }
    result = {
        f"synth_test_{group}_{index:02d}": template
        for group, templates in groups.items()
        for index, template in enumerate(templates, 1)
    }
    result.update({
        f"synth_test_extra_{group}": template
        for group, template in EXTRA_TEMPLATES.items()
    })
    return result


def load_dev_texts() -> tuple[set[str], list[dict]]:
    # SYNTH-DEV prompts are the frozen output of the old synthetic generator.
    # Prediction artifacts contain entity results, not source prompt text.
    paths = [ARTIFACTS / "synthetic_person_prompts.jsonl"]
    texts = set()
    sources = []
    for path in paths:
        assert path.is_file(), "Required DEV source is missing"
        digest = hashlib.sha256()
        count = 0
        with path.open("rb") as handle:
            for line in handle:
                digest.update(line)
                if not line.strip():
                    continue
                item = json.loads(line)
                assert isinstance(item.get("text"), str), "DEV text schema mismatch"
                texts.add(canonical(item["text"]))
                count += 1
        assert count > 0, "Empty DEV source"
        sources.append({
            "path": path.relative_to(ROOT).as_posix(),
            "rows": count,
            "sha256": digest.hexdigest(),
        })
    return texts, sources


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
        if field in {"name", "name2"}:
            gold.append({
                "entity_type": "PERSON", "start": start,
                "end": len(text), "value": value,
            })
    return text, gold


def generate(pools: dict, dev_texts: set[str]) -> tuple[list[dict], dict]:
    rng = random.Random(SEED)
    fake = Faker("id_ID")
    fake.seed_instance(SEED)
    records = []
    seen = set()
    stats = Counter()
    families = {
        "formal": FORMAL_TEMPLATES,
        "colloquial": COLLOQUIAL_TEMPLATES,
        "mixed": MIXED_TEMPLATES,
    }

    def make_name() -> tuple[str, bool]:
        common = rng.random() < 0.30
        first = fake.first_name()
        last = rng.choice(pools["COMMON_LAST_NAMES"]) if common else fake.last_name()
        return f"{first} {last}", common

    for category in CATEGORIES:
        for index in range(N_PER_CATEGORY):
            accepted = False
            for _attempt in range(5000):
                lower = category == "lowercase" or (category == "control" and index >= 50)
                local_stats = Counter()
                if category != "control":
                    family = tuple(families)[index % 3] if category == "lowercase" else category
                    templates = families[family]
                    template_index = index % len(templates)
                    template_id = f"synth_test_{family}_{template_index + 1:02d}"
                    template = templates[template_index]
                    name, common = make_name()
                    names = [name]
                    local_stats["sampled_common_last_names"] += int(common)
                    if rng.random() < 0.30:
                        for _ in range(5000):
                            name2, common2 = make_name()
                            if name2.casefold() != name.casefold():
                                break
                        else:
                            raise RuntimeError("Unique second name unavailable")
                        names.append(name2)
                        local_stats["sampled_common_last_names"] += int(common2)
                    title = (
                        "" if rng.random() >= TITLE_PROBABILITIES[family]
                        else rng.choice(pools["TITLES"])
                    )
                    extra_id = f"synth_test_extra_{family}" if len(names) == 2 else None
                    full_template = template.replace(
                        "{extra}", EXTRA_TEMPLATES[family] if extra_id else ""
                    )
                    values = {
                        "title": title, "name": names[0],
                        "name2": names[1] if extra_id else "",
                    }
                    if lower:
                        full_template = full_template.lower()
                        values = {key: value.lower() for key, value in values.items()}
                    text, gold = render(full_template, values)
                    assert len(gold) == len(names), "Unexpected span count"
                    assert all(
                        text[s["start"]:s["end"]] == s["value"] for s in gold
                    ), "Invalid gold offsets"
                    local_stats["names"] = len(names)
                    local_stats["second_name_prompts"] = int(len(names) == 2)
                    local_stats[f"titles_{family}"] = int(bool(title))
                    local_stats[f"prompts_{family}"] = 1
                    item = {
                        "template_type": family, "title": title.strip(),
                        "template_id": template_id, "extra_template_id": extra_id,
                    }
                else:
                    local = index % 50
                    if local < 30:
                        subtype, templates = "safe_generic", GENERIC_CONTROL_TEMPLATES
                    elif local < 40:
                        subtype, templates = "non_person_entity", ENTITY_CONTROL_TEMPLATES
                    else:
                        subtype, templates = "common_word", COMMON_CONTROL_TEMPLATES
                    template_index = local % len(templates)
                    template_id = f"synth_test_control_{subtype}_{template_index + 1:02d}"
                    if subtype == "safe_generic":
                        values = {
                            "sistem": rng.choice(pools["SYSTEMS"]),
                            "waktu": rng.choice(pools["TIMES"]),
                            "dokumen": rng.choice(pools["DOCUMENTS"]),
                        }
                    elif subtype == "non_person_entity":
                        values = {
                            "org": rng.choice(pools["ORGS"]),
                            "kota": rng.choice(pools["CITIES"]),
                            "waktu": rng.choice(pools["TIMES"]),
                        }
                    else:
                        word = rng.choice(pools["COMMON_WORDS_CONTROL"])
                        values = {
                            "word": word,
                            "word2": rng.choice([
                                w for w in pools["COMMON_WORDS_CONTROL"] if w != word
                            ]),
                        }
                    text = templates[template_index].format(**values)
                    if lower:
                        text = text.lower()
                    gold = []
                    item = {
                        "template_type": "control", "template_id": template_id,
                        "extra_template_id": None, "control_subtype": subtype, "title": "",
                    }
                # DEV collisions fail instead of being hidden by resampling.
                key = canonical(text)
                assert key not in dev_texts, "SYNTH-TEST collides with DEV"
                if key in seen:
                    continue
                seen.add(key)
                item.update({
                    "id": f"synth_test_{len(records):04d}", "category": category,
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
    assert not (seen & dev_texts), "DEV text overlap"
    controls = [r for r in records if r["control"]]
    assert Counter(r["control_subtype"] for r in controls) == Counter({
        "safe_generic": 60, "non_person_entity": 20, "common_word": 20
    }), "Control mix mismatch"
    assert sum(r["case"] == "lower" for r in controls) == 50, "Control casing mismatch"
    for subtype, total in (("safe_generic", 60), ("non_person_entity", 20), ("common_word", 20)):
        assert sum(
            r["case"] == "lower" for r in controls if r["control_subtype"] == subtype
        ) == total // 2, "Control subtype casing mismatch"
    return records, dict(stats)


def main() -> None:
    if not __debug__:
        raise RuntimeError("Assertions must be enabled")
    if FROZEN.exists() or MANIFEST.exists():
        raise FileExistsError("Refusing to overwrite frozen artifacts")
    pools = old_literals()
    definitions = template_definitions()
    new_templates = {canonical(t) for t in definitions.values()}
    old_templates = {canonical(t) for t in pools["old_templates"]}
    assert len(definitions) == len(new_templates) == 63, "Duplicate new template definitions"
    assert new_templates.isdisjoint(old_templates), "Template overlap with DEV"
    dev_texts, dev_sources = load_dev_texts()
    records, realized = generate(pools, dev_texts)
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
    manifest = {
        "dataset": "SYNTH-TEST", "seed": SEED, "rows": len(records),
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
            "name": "Faker id_ID first_name plus one last component; no fabricated suffixes",
            "common_last_probability_per_name": 0.30,
            "common_last_sampling": "Uniform choice from DEV COMMON_LAST_NAMES, otherwise Faker last_name",
            "second_name_probability": 0.30,
            "title_probabilities": TITLE_PROBABILITIES,
            "lowercase_template_cycle": ["formal", "colloquial", "mixed"],
            "control_mix_per_50": {
                "safe_generic": 30, "non_person_entity": 10, "common_word": 10,
            },
            "control_lowercase": "Last 50 rows, with equal casing split within every subtype",
            "randomness": "random.Random(seed) and isolated Faker.seed_instance(seed); retry internal duplicate text only",
        },
        "sampling_pools": {
            key: value for key, value in pools.items() if key != "old_templates"
        },
        "realized_sampling_counts": realized,
        "ids": [r["id"] for r in records],
        "template_ids": list(definitions),
        "template_definitions": definitions,
        "record_templates": [{
            "id": r["id"], "template_id": r["template_id"],
            "extra_template_id": r["extra_template_id"],
        } for r in records],
        "gold_policy": (
            "PERSON spans cover exactly each inserted generated first_name + space + last component. "
            "Added titles and surrounding punctuation are excluded. Offsets are Python Unicode "
            "character indices, start inclusive and end exclusive, in the final cased text. "
            "Lowercase rows have lowercase span values. Controls have no PERSON spans; "
            "organizations, locations, and metalinguistic common words are not PERSON."
        ),
        "checks": {
            "templates_disjoint_from_dev_ast": True,
            "old_template_count": len(old_templates), "new_template_count": len(definitions),
            "unique_texts": len(records), "dev_text_collisions": 0,
            "comparison": "Unicode casefold and whitespace normalization",
            "dev_unique_texts_checked": len(dev_texts), "dev_sources": dev_sources,
            "evaluation_run": False, "frozen_outputs_read_back": False,
        },
        "generator_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "old_generator_sha256": hashlib.sha256(OLD_SOURCE.read_bytes()).hexdigest(),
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
            written = frozen_handle.write(payload)
            if written != len(payload):
                raise OSError("Incomplete frozen write")
            written = manifest_handle.write(manifest_bytes)
            if written != len(manifest_bytes):
                raise OSError("Incomplete manifest write")
    except BaseException:
        for path in created:
            path.unlink(missing_ok=True)
        raise
    print(json.dumps({
        "counts": {
            "total": len(records), **counts,
            "control_generic": 60, "control_nonperson": 20, "control_common": 20,
            "control_lowercase": 50, "new_templates": len(definitions),
            "template_collisions": 0, "dev_text_collisions": 0,
        },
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
