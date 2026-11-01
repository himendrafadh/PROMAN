from __future__ import annotations

import csv
import json
import random
import re
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "eval" / "ner_diagnosis"))

from faker import Faker

from common import (
    ARTIFACTS,
    REPORTS,
    SEED,
    bootstrap_ci,
    match_entities,
    prf,
    timing_summary,
    write_json,
)
from main import (
    FALSE_POSITIVE_PERSON_WORDS,
    LANGUAGE,
    PromptRequest,
    analyzer,
    sanitize_prompt,
)
from person_postprocessing import COMMON_WORDS, ORG_TOKENS, TITLE_WORDS

THRESHOLD = 0.64
N_PER_CATEGORY = 100
CATEGORIES = ["formal", "colloquial", "mixed", "lowercase", "control"]

fake = Faker("id_ID")
Faker.seed(SEED)
rng = random.Random(SEED)

COMMON_LAST_NAMES = [
    "Putri",
    "Raja",
    "Ratu",
    "Bulan",
    "Putra",
    "Sari",
    "Dewi",
    "Budi",
    "Maya",
]
TITLES = ["Bapak ", "Ibu ", "Pak ", "Bu ", "Dr. ", "Prof. ", "Sdr. ", "H. "]
COMMON_TOKEN_SET = COMMON_WORDS | TITLE_WORDS | ORG_TOKENS
COMMON_PRED_SET = COMMON_WORDS | FALSE_POSITIVE_PERSON_WORDS

FORMAL_TEMPLATES = [
    "Mohon periksa data atas nama {title}{name} dan konfirmasikan hasilnya.{extra}",
    "Kepada Yth. {title}{name}, mohon hadir pada rapat koordinasi besok.{extra}",
    "Dengan ini kami mengundang {title}{name} untuk menghadiri acara tersebut.{extra}",
    "Data pegawai bernama {title}{name} telah diperbarui oleh bagian administrasi.{extra}",
    "Surat kuasa ini diberikan kepada {title}{name} untuk mengurus dokumen perusahaan.{extra}",
    "Mohon verifikasi identitas {title}{name} sebelum proses persetujuan dilakukan.{extra}",
    "Berkas pendaftaran milik {title}{name} sudah kami terima dengan lengkap.{extra}",
    "Atas nama {title}{name}, kami mengajukan permohonan perpanjangan kontrak.{extra}",
    "Pihak yang bertanggung jawab adalah {title}{name} dari divisi operasional.{extra}",
    "Harap hubungi {title}{name} untuk mendapatkan informasi lebih lanjut.{extra}",
]

COLLOQUIAL_TEMPLATES = [
    "gw mau tanya, si {name} udah kirim laporan belum?{extra}",
    "tolong cek dong, {name} katanya mau ganti jadwal.{extra}",
    "eh, kamu udah kontak {name} belum?{extra}",
    "aku tadi ketemu {name} di kantin, dia nitip pesan.{extra}",
    "bisa minta {name} buat balikin file itu?{extra}",
    "nanti sore kita meeting sama {name}, jangan lupa.{extra}",
    "si {name} lagi cuti, jadi hubungi yang lain aja.{extra}",
    "tolong ingetin {name} soal deadline besok ya.{extra}",
    "kayaknya {name} belum baca pesan dari kemarin.{extra}",
    "gw udah chat {name}, tapi belum dibales.{extra}",
]

MIXED_TEMPLATES = [
    "Please update the record for {title}{name} and send the confirmation email.{extra}",
    "Can you ask {title}{name} to review the document before tomorrow?{extra}",
    "The request from {title}{name} has been approved by the admin team.{extra}",
    "Tolong follow up ke {title}{name} regarding the pending task.{extra}",
    "Kindly contact {title}{name} for the next onboarding session.{extra}",
    "Data milik {title}{name} sudah di-update di sistem, please verify.{extra}",
    "We need approval from {title}{name} before proceeding with the request.{extra}",
    "Mohon cc {title}{name} saat mengirim email ke client.{extra}",
    "The meeting with {title}{name} is scheduled for next Monday.{extra}",
    "Silakan hubungi {title}{name} if you need further assistance.{extra}",
]

EXTRA_TEMPLATES = {
    "formal": " Data {name2} juga perlu diperiksa.",
    "colloquial": " Sekalian cek {name2} juga ya.",
    "mixed": " Please also check {name2}.",
}

GENERIC_CONTROL_TEMPLATES = [
    "Bagaimana cara mereset password di {sistem}?",
    "Tolong jelaskan perbedaan antara TCP dan UDP di {sistem}.",
    "Kapan jadwal perbaikan {sistem} {waktu}?",
    "Apa langkah-langkah verifikasi {dokumen}?",
    "Mohon jelaskan proses onboarding karyawan baru di {sistem}.",
    "Bagaimana cara mengirim {dokumen} ke admin?",
    "Di mana saya bisa melihat status pengajuan di {sistem}?",
    "Tolong buatkan ringkasan dari {dokumen} ini.",
    "Apa saja persyaratan untuk mengajukan cuti {waktu}?",
    "Mohon bantu cek koneksi database {sistem}.",
    "Bagaimana prosedur penggantian kata sandi di {sistem}?",
    "Tolong jelaskan alur approval {dokumen}.",
    "Kapan batch processing berikutnya dijalankan di {sistem}?",
    "Apa rekomendasi untuk optimasi query di {sistem}?",
    "Mohon info terkait maintenance {sistem} {waktu}.",
    "Bagaimana cara mengunduh file {dokumen}?",
    "Tolong cek apakah layanan {sistem} sudah aktif.",
    "Apa yang harus dilakukan jika login ke {sistem} gagal?",
    "Mohon jelaskan kebijakan retensi {dokumen}.",
    "Bagaimana cara menghubungi tim support {sistem}?",
]
SYSTEMS = [
    "portal internal",
    "aplikasi HR",
    "dashboard admin",
    "sistem tiket",
    "database produksi",
]
TIMES = ["hari ini", "besok", "minggu depan", "bulan ini", "akhir pekan"]
DOCUMENTS = [
    "laporan bulanan",
    "dokumen kontrak",
    "berkas pengajuan",
    "data pelanggan",
    "arsip rapat",
]

ENTITY_CONTROL_TEMPLATES = [
    "Apakah {org} mendukung region {kota}?",
    "Bagaimana cara deploy aplikasi ke server {kota}?",
    "Apa keuntungan menggunakan {org}?",
    "Apakah {org} menyediakan API pembayaran?",
    "Di mana kantor {org} di {kota}?",
    "Apakah layanan {org} tersedia di {kota}?",
    "Bagaimana cara menghubungi support {org}?",
    "Apa status maintenance {org} {waktu}?",
    "Apakah {org} memiliki dokumentasi untuk developer?",
    "Bagaimana integrasi {org} dengan sistem internal?",
]
ORGS = [
    "Google Cloud",
    "Microsoft Azure",
    "Bank Mandiri",
    "Universitas Indonesia",
    "Tokopedia",
    "Gojek",
    "Pertamina",
    "Telkom Indonesia",
]
CITIES = ["Jakarta", "Bandung", "Surabaya", "Yogyakarta", "Medan", "Bali"]

COMMON_CONTROL_TEMPLATES = [
    "Apa arti kata {word} dalam KBBI?",
    "Bagaimana cara membuat {word}?",
    "Jelaskan makna {word} dalam konteks sehari-hari.",
    "Apa perbedaan {word} dan {word2}?",
    "Di mana saya bisa menemukan {word}?",
    "Apakah {word} termasuk kata baku?",
    "Tolong buatkan contoh kalimat dengan kata {word}.",
    "Mengapa {word} penting dalam bahasa Indonesia?",
    "Apa sinonim dari kata {word}?",
    "Bagaimana penggunaan {word} yang benar?",
]
COMMON_WORDS_CONTROL = [
    "budi",
    "sari",
    "dewi",
    "putri",
    "raja",
    "ratu",
    "bulan",
    "maya",
    "indah",
    "jaya",
    "ratna",
    "wulan",
    "ayu",
    "bayu",
    "fajar",
    "galih",
    "rizki",
    "dian",
    "eka",
    "nur",
]


def make_name(use_common: bool) -> str:
    first = fake.first_name()
    last = rng.choice(COMMON_LAST_NAMES) if use_common else fake.last_name()
    return f"{first} {last}"


def choose_title(probability: float) -> str:
    if rng.random() >= probability:
        return ""
    return rng.choice(TITLES)


def find_span(text: str, value: str, start: int = 0) -> re.Match[str] | None:
    pattern = re.compile(r"(?<!\w)" + re.escape(value) + r"(?!\w)")
    match = pattern.search(text, start)
    if match is None:
        match = pattern.search(text)
    return match


def attach_gold(text: str, names: list[str]) -> list[dict[str, Any]]:
    spans = []
    cursor = 0
    for name in names:
        match = find_span(text, name, cursor)
        if match is None:
            raise ValueError(f"Gold name not found: {name!r} in {text!r}")
        start, end = match.start(), match.end()
        spans.append(
            {
                "entity_type": "PERSON",
                "start": start,
                "end": end,
                "value": text[start:end],
            }
        )
        cursor = end
    return spans


def make_non_control(category: str, index: int) -> dict[str, Any]:
    template_type = category
    if category == "lowercase":
        template_type = ["formal", "colloquial", "mixed"][index % 3]

    if template_type == "formal":
        templates = FORMAL_TEMPLATES
        title_probability = 0.45
    elif template_type == "colloquial":
        templates = COLLOQUIAL_TEMPLATES
        title_probability = 0.0
    else:
        templates = MIXED_TEMPLATES
        title_probability = 0.25
    extra_template = EXTRA_TEMPLATES[template_type]

    names = [make_name(use_common=rng.random() < 0.30)]
    if rng.random() < 0.30:
        second = make_name(use_common=rng.random() < 0.30)
        while second == names[0]:
            second = make_name(use_common=rng.random() < 0.30)
        names.append(second)

    title = choose_title(title_probability)
    extra = extra_template.format(name2=names[1]) if len(names) == 2 else ""
    template = templates[index % len(templates)]
    text = template.format(title=title, name=names[0], extra=extra)

    if category == "lowercase":
        text = text.lower()
        names = [name.lower() for name in names]

    gold = attach_gold(text, names)
    return {
        "category": category,
        "template_type": template_type,
        "case": "lower" if category == "lowercase" else "normal",
        "text": text,
        "gold_person": gold,
        "control": False,
        "title": title.strip(),
        "title_supported": bool(title.strip()) and title.strip().lower() in TITLE_WORDS,
        "name_common_token": any(
            token.strip(".,").lower() in COMMON_TOKEN_SET
            for span in gold
            for token in span["value"].split()
        ),
    }


def make_control(index: int) -> dict[str, Any]:
    lower = index >= 50
    local = index % 50
    if local < 30:
        subtype = "safe_generic"
        template = GENERIC_CONTROL_TEMPLATES[local % len(GENERIC_CONTROL_TEMPLATES)]
        text = template.format(
            sistem=rng.choice(SYSTEMS),
            waktu=rng.choice(TIMES),
            dokumen=rng.choice(DOCUMENTS),
        )
    elif local < 40:
        subtype = "non_person_entity"
        template = ENTITY_CONTROL_TEMPLATES[local % len(ENTITY_CONTROL_TEMPLATES)]
        text = template.format(
            org=rng.choice(ORGS),
            kota=rng.choice(CITIES),
            waktu=rng.choice(TIMES),
        )
    else:
        subtype = "common_word"
        template = COMMON_CONTROL_TEMPLATES[local % len(COMMON_CONTROL_TEMPLATES)]
        word = rng.choice(COMMON_WORDS_CONTROL)
        word2 = rng.choice([w for w in COMMON_WORDS_CONTROL if w != word])
        text = template.format(word=word, word2=word2)

    if lower:
        text = text.lower()

    return {
        "category": "control",
        "template_type": "control",
        "case": "lower" if lower else "normal",
        "text": text,
        "gold_person": [],
        "control": True,
        "control_subtype": subtype,
        "title": "",
        "title_supported": False,
        "name_common_token": False,
    }


def generate_prompts() -> list[dict[str, Any]]:
    prompts: list[dict[str, Any]] = []
    seen: set[str] = set()
    for category in ["formal", "colloquial", "mixed", "lowercase"]:
        made = 0
        attempts = 0
        while made < N_PER_CATEGORY:
            attempts += 1
            if attempts > 5000:
                raise RuntimeError(f"Could not generate enough unique prompts for {category}")
            item = make_non_control(category, made)
            if item["text"] in seen:
                continue
            seen.add(item["text"])
            item["id"] = len(prompts)
            prompts.append(item)
            made += 1

    made = 0
    attempts = 0
    while made < N_PER_CATEGORY:
        attempts += 1
        if attempts > 5000:
            raise RuntimeError("Could not generate enough unique control prompts")
        item = make_control(made)
        if item["text"] in seen:
            continue
        seen.add(item["text"])
        item["id"] = len(prompts)
        prompts.append(item)
        made += 1

    return prompts


def overlap(a_start: int, a_end: int, b_start: int, b_end: int) -> int:
    return max(0, min(a_end, b_end) - max(a_start, b_start))


def best_overlap(span: dict[str, Any], spans: list[dict[str, Any]]) -> dict[str, Any] | None:
    candidates = [
        item
        for item in spans
        if overlap(span["start"], span["end"], item["start"], item["end"]) > 0
    ]
    if not candidates:
        return None
    return max(
        candidates,
        key=lambda item: (
            overlap(span["start"], span["end"], item["start"], item["end"]),
            -abs((span["end"] - span["start"]) - (item["end"] - item["start"])),
            item.get("score", 0.0),
        ),
    )


def is_common_pred(value: str) -> bool:
    token = value.strip().strip(".,;:!?()[]{}\"'").lower()
    return token in COMMON_PRED_SET


def _removed_boundary_tokens(
    text: str,
    outer: dict[str, Any],
    inner: dict[str, Any],
) -> tuple[list[str], list[str]]:
    left = text[outer["start"] : inner["start"]]
    right = text[inner["end"] : outer["end"]]
    left_tokens = [token.strip(".,").lower() for token in left.split() if token.strip(".,")]
    right_tokens = [token.strip(".,").lower() for token in right.split() if token.strip(".,")]
    return left_tokens, right_tokens


def categorize_fp(
    record: dict[str, Any],
    pred: dict[str, Any],
) -> str:
    gold = record["gold_person"]
    overlap_gold = best_overlap(pred, gold)
    if overlap_gold is None:
        if record["control"]:
            return "common_word_control" if is_common_pred(pred["value"]) else "control_false_positive"
        return "common_word" if is_common_pred(pred["value"]) else "no_gold_entity"

    text = record["text"]
    if pred["start"] <= overlap_gold["start"] and pred["end"] >= overlap_gold["end"]:
        extra_left = text[pred["start"] : overlap_gold["start"]].strip()
        extra_right = text[overlap_gold["end"] : pred["end"]].strip()
        if extra_left and extra_left.split()[0].strip(".,").lower() in TITLE_WORDS:
            return "title_not_stripped"
        if extra_right and extra_right.split()[-1].strip(".,").lower() in COMMON_WORDS:
            return "trailing_common_word"
        if extra_right and extra_right.split()[-1].strip(".,").lower() in ORG_TOKENS:
            return "trailing_org_word"
        return "boundary_too_long"
    if overlap_gold["start"] <= pred["start"] and overlap_gold["end"] >= pred["end"]:
        _, right_tokens = _removed_boundary_tokens(text, overlap_gold, pred)
        if any(token in COMMON_WORDS for token in right_tokens):
            return "trailing_common_strip"
        if any(token in ORG_TOKENS for token in right_tokens):
            return "trailing_org_strip"
        return "model_split_name"
    return "boundary_shift"


def categorize_fn(
    record: dict[str, Any],
    gold: dict[str, Any],
) -> str:
    pred_person = record["pred_person"]
    overlap_pred = best_overlap(gold, pred_person)
    if overlap_pred is not None:
        if overlap_pred["start"] <= gold["start"] and overlap_pred["end"] >= gold["end"]:
            return "boundary_too_long"
        if gold["start"] <= overlap_pred["start"] and gold["end"] >= overlap_pred["end"]:
            _, right_tokens = _removed_boundary_tokens(record["text"], gold, overlap_pred)
            if any(token in COMMON_WORDS for token in right_tokens):
                return "trailing_common_strip"
            if any(token in ORG_TOKENS for token in right_tokens):
                return "trailing_org_strip"
            return "model_split_name"
        return "boundary_shift"

    raw_person = [
        item
        for item in record["raw_all"]
        if item["entity_type"] == "PERSON"
        and overlap(gold["start"], gold["end"], item["start"], item["end"]) > 0
    ]
    if raw_person:
        best = max(raw_person, key=lambda item: item["score"])
        return "below_threshold" if best["score"] < THRESHOLD else "filtered_by_postprocess"

    raw_other = [
        item
        for item in record["raw_all"]
        if item["entity_type"] != "PERSON"
        and overlap(gold["start"], gold["end"], item["start"], item["end"]) > 0
    ]
    if raw_other:
        return "detected_other_type"
    return "not_detected"


def evaluate_prompts(prompts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    sanitize_prompt(
        PromptRequest(text="joko widodo bertemu sri mulyani di jakarta .")
    )
    records: list[dict[str, Any]] = []
    for prompt in prompts:
        text = prompt["text"]
        started = time.perf_counter()
        response = sanitize_prompt(PromptRequest(text=text))
        latency_ms = (time.perf_counter() - started) * 1000.0

        pred_all = [
            {
                "entity_type": entity.entity_type,
                "start": entity.start,
                "end": entity.end,
                "score": float(entity.score),
                "value": text[entity.start : entity.end],
            }
            for entity in response.extracted_entities
        ]
        pred_person = [item for item in pred_all if item["entity_type"] == "PERSON"]

        raw = analyzer.analyze(
            text=text,
            entities=None,
            language=LANGUAGE,
            score_threshold=0.0,
        )
        raw_all = [
            {
                "entity_type": item.entity_type,
                "start": item.start,
                "end": item.end,
                "score": float(item.score),
                "value": text[item.start : item.end],
            }
            for item in raw
        ]

        gold = prompt["gold_person"]
        strict_matched, strict_fn, strict_fp = match_entities(gold, pred_person, "strict")
        partial_matched, partial_fn, partial_fp = match_entities(gold, pred_person, "partial")

        record = {
            **prompt,
            "masked_text": response.masked_text,
            "pred_all": pred_all,
            "pred_person": pred_person,
            "raw_all": raw_all,
            "latency_ms": latency_ms,
            "strict_tp": len(strict_matched),
            "strict_fp": len(strict_fp),
            "strict_fn": len(strict_fn),
            "partial_tp": len(partial_matched),
            "partial_fp": len(partial_fp),
            "partial_fn": len(partial_fn),
            "strict_fp_items": strict_fp,
            "strict_fn_items": strict_fn,
            "partial_fp_items": partial_fp,
            "partial_fn_items": partial_fn,
        }
        records.append(record)
    return records


def summarize(records: list[dict[str, Any]]) -> dict[str, Any]:
    strict_stats = [
        {"tp": item["strict_tp"], "fp": item["strict_fp"], "fn": item["strict_fn"]}
        for item in records
    ]
    partial_stats = [
        {"tp": item["partial_tp"], "fp": item["partial_fp"], "fn": item["partial_fn"]}
        for item in records
    ]
    strict_totals = {key: sum(item[key] for item in strict_stats) for key in ["tp", "fp", "fn"]}
    partial_totals = {
        key: sum(item[key] for item in partial_stats) for key in ["tp", "fp", "fn"]
    }
    strict = prf(**strict_totals)
    strict["bootstrap_95"] = bootstrap_ci(strict_stats, n_boot=1000, seed=SEED)
    partial = prf(**partial_totals)
    partial["bootstrap_95"] = bootstrap_ci(partial_stats, n_boot=1000, seed=SEED)
    return {
        "prompts": len(records),
        "gold_person": sum(len(item["gold_person"]) for item in records),
        "pred_person": sum(len(item["pred_person"]) for item in records),
        "strict": strict,
        "partial": partial,
        "timing": timing_summary([item["latency_ms"] / 1000.0 for item in records]),
    }


def pct(value: float) -> str:
    return f"{value * 100:.2f}%"


def metric_table_row(name: str, result: dict[str, Any], scheme: str) -> str:
    metrics = result[scheme]
    ci = metrics["bootstrap_95"]
    return (
        f"| {name} | {scheme} | {metrics['tp']} | {metrics['fp']} | {metrics['fn']} | "
        f"{pct(metrics['precision'])} | {pct(metrics['recall'])} | {pct(metrics['f1'])} | "
        f"{pct(ci['precision']['low'])}-{pct(ci['precision']['high'])} | "
        f"{pct(ci['recall']['low'])}-{pct(ci['recall']['high'])} | "
        f"{pct(ci['f1']['low'])}-{pct(ci['f1']['high'])} |"
    )


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    REPORTS.mkdir(parents=True, exist_ok=True)

    prompts = generate_prompts()
    with (ARTIFACTS / "synthetic_person_prompts.jsonl").open("w", encoding="utf-8") as handle:
        for prompt in prompts:
            handle.write(json.dumps(prompt, ensure_ascii=False) + "\n")

    print(f"generated {len(prompts)} prompts", flush=True)
    records = evaluate_prompts(prompts)
    with (ARTIFACTS / "synthetic_person_predictions.jsonl").open(
        "w", encoding="utf-8"
    ) as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    all_summary = summarize(records)
    non_control = [item for item in records if not item["control"]]
    control = [item for item in records if item["control"]]
    non_control_summary = summarize(non_control)
    control_summary = summarize(control)

    by_category = {
        category: summarize([item for item in records if item["category"] == category])
        for category in CATEGORIES
    }
    normal = [item for item in records if item["case"] == "normal" and not item["control"]]
    lower = [item for item in records if item["case"] == "lower" and not item["control"]]
    normal_summary = summarize(normal)
    lower_summary = summarize(lower)
    lower_by_template = {
        template: summarize(
            [
                item
                for item in records
                if item["category"] == "lowercase" and item["template_type"] == template
            ]
        )
        for template in ["formal", "colloquial", "mixed"]
    }

    fp_items = []
    fn_items = []
    for record in records:
        for pred in record["strict_fp_items"]:
            fp_items.append(
                {
                    "id": record["id"],
                    "category": record["category"],
                    "template_type": record["template_type"],
                    "case": record["case"],
                    "control": record["control"],
                    "text": record["text"],
                    "pred": pred,
                    "gold": record["gold_person"],
                    "error_category": categorize_fp(record, pred),
                }
            )
        for gold in record["strict_fn_items"]:
            fn_items.append(
                {
                    "id": record["id"],
                    "category": record["category"],
                    "template_type": record["template_type"],
                    "case": record["case"],
                    "control": record["control"],
                    "text": record["text"],
                    "gold": gold,
                    "pred_person": record["pred_person"],
                    "raw_all": record["raw_all"],
                    "error_category": categorize_fn(record, gold),
                }
            )

    fp_counts = Counter(item["error_category"] for item in fp_items)
    fn_counts = Counter(item["error_category"] for item in fn_items)
    fp_sorted = sorted(
        fp_items,
        key=lambda item: (
            -fp_counts[item["error_category"]],
            item["id"],
            item["pred"]["start"],
        ),
    )
    fn_sorted = sorted(
        fn_items,
        key=lambda item: (
            -fn_counts[item["error_category"]],
            item["id"],
            item["gold"]["start"],
        ),
    )

    control_person = [item for item in control if item["pred_person"]]
    control_changed = [
        item for item in control_person if item["masked_text"] != item["text"]
    ]
    k4 = len(control_changed) / len(control) if control else 0.0

    matched_gold_keys = set()
    for record in records:
        strict_matched, _, _ = match_entities(
            record["gold_person"], record["pred_person"], "strict"
        )
        for gold, _ in strict_matched:
            matched_gold_keys.add((record["id"], gold["start"], gold["end"]))

    common_name_stats = {"common": {"matched": 0, "total": 0}, "other": {"matched": 0, "total": 0}}
    name_ending_stats = {
        key: {"matched": 0, "total": 0}
        for key in ["common", "org", "title", "other"]
    }
    for record in records:
        for gold in record["gold_person"]:
            tokens = [token.strip(".,").lower() for token in gold["value"].split()]
            is_common = any(token in COMMON_TOKEN_SET for token in tokens)
            key = "common" if is_common else "other"
            common_name_stats[key]["total"] += 1
            if (record["id"], gold["start"], gold["end"]) in matched_gold_keys:
                common_name_stats[key]["matched"] += 1

            last = tokens[-1] if tokens else ""
            if last in COMMON_WORDS:
                ending_key = "common"
            elif last in ORG_TOKENS:
                ending_key = "org"
            elif last in TITLE_WORDS:
                ending_key = "title"
            else:
                ending_key = "other"
            name_ending_stats[ending_key]["total"] += 1
            if (record["id"], gold["start"], gold["end"]) in matched_gold_keys:
                name_ending_stats[ending_key]["matched"] += 1

    stripped_name_examples = []
    for item in fn_sorted:
        if item["error_category"] not in {"trailing_common_strip", "trailing_org_strip"}:
            continue
        pred = best_overlap(item["gold"], item["pred_person"])
        if pred is None:
            continue
        removed = item["text"][item["gold"]["start"] : pred["start"]] + item["text"][pred["end"] : item["gold"]["end"]]
        stripped_name_examples.append({**item, "removed": removed.strip(), "pred": pred})

    model_split_examples = [
        item for item in fn_sorted if item["error_category"] == "model_split_name"
    ]
    title_fp_examples = [
        item for item in fp_sorted if item["error_category"] == "title_not_stripped"
    ]
    control_subtype_counts = Counter(
        item.get("control_subtype", "") for item in control_changed
    )

    metrics_payload = {
        "dataset": "synthetic_person_faker_id_ID",
        "seed": SEED,
        "threshold": THRESHOLD,
        "engine": "cahya/bert-base-indonesian-NER via Presidio backend",
        "counts": {
            "total": len(records),
            "non_control": len(non_control),
            "control": len(control),
            "gold_person": all_summary["gold_person"],
        },
        "overall": all_summary,
        "non_control": non_control_summary,
        "control": control_summary,
        "by_category": by_category,
        "by_case": {"normal": normal_summary, "lowercase": lower_summary},
        "lowercase_by_template": lower_by_template,
        "fp_categories": dict(fp_counts),
        "fn_categories": dict(fn_counts),
        "k4": {
            "control_total": len(control),
            "control_with_person": len(control_person),
            "control_changed_due_to_person": len(control_changed),
            "k4_rate": k4,
            "by_subtype": dict(control_subtype_counts),
        },
        "common_name_recall": common_name_stats,
        "name_ending_recall": name_ending_stats,
        "model_split_name_count": len(model_split_examples),
        "postprocess_strip_count": len(stripped_name_examples),
    }
    write_json(ARTIFACTS / "synthetic_person_metrics.json", metrics_payload)

    write_csv(
        ARTIFACTS / "synthetic_person_fp.csv",
        [
            {
                "id": item["id"],
                "category": item["category"],
                "template_type": item["template_type"],
                "case": item["case"],
                "control": item["control"],
                "text": item["text"],
                "pred_value": item["pred"]["value"],
                "pred_start": item["pred"]["start"],
                "pred_end": item["pred"]["end"],
                "pred_score": item["pred"]["score"],
                "gold_values": " | ".join(gold["value"] for gold in item["gold"]),
                "error_category": item["error_category"],
            }
            for item in fp_sorted
        ],
        [
            "id",
            "category",
            "template_type",
            "case",
            "control",
            "text",
            "pred_value",
            "pred_start",
            "pred_end",
            "pred_score",
            "gold_values",
            "error_category",
        ],
    )
    write_csv(
        ARTIFACTS / "synthetic_person_fn.csv",
        [
            {
                "id": item["id"],
                "category": item["category"],
                "template_type": item["template_type"],
                "case": item["case"],
                "control": item["control"],
                "text": item["text"],
                "gold_value": item["gold"]["value"],
                "gold_start": item["gold"]["start"],
                "gold_end": item["gold"]["end"],
                "error_category": item["error_category"],
            }
            for item in fn_sorted
        ],
        [
            "id",
            "category",
            "template_type",
            "case",
            "control",
            "text",
            "gold_value",
            "gold_start",
            "gold_end",
            "error_category",
        ],
    )

    lines = [
        "# Laporan Evaluasi PERSON pada Dataset Prompt Sintetis",
        "",
        "## Ringkasan",
        "",
        "Dataset 500 prompt dibuat ulang secara deterministik dengan Faker `id_ID` karena tidak ada dataset sintetis 500 prompt berlabel `PERSON` di repo. Evaluasi memakai konfigurasi backend final apa adanya: `cahya/bert-base-indonesian-NER`, threshold `0.64`, dan `postprocess_person_results` yang sekarang. Tidak ada tuning pada data sintetis ini.",
        "",
        f"- Total prompt: **{len(records)}** (400 prompt berisi nama + 100 kontrol).",
        f"- Total gold `PERSON`: **{all_summary['gold_person']}**.",
        f"- Latensi backend: median **{all_summary['timing']['median_ms']:.2f} ms**, p95 **{all_summary['timing']['p95_ms']:.2f} ms** per prompt.",
        f"- K4: **{len(control_changed)}/100** prompt kontrol berubah karena `PERSON` salah terdeteksi (**{k4*100:.2f}%**).",
        "",
        "| Cakupan | Skema | TP | FP | FN | Precision | Recall | F1 | 95% CI P | 95% CI R | 95% CI F1 |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- | --- |",
        metric_table_row("Semua 500 prompt", all_summary, "strict"),
        metric_table_row("Semua 500 prompt", all_summary, "partial"),
        metric_table_row("400 prompt non-kontrol", non_control_summary, "strict"),
        metric_table_row("400 prompt non-kontrol", non_control_summary, "partial"),
        "",
        "Catatan: prompt kontrol tidak punya gold `PERSON`, sehingga P/R/F1 kontrol tidak bermakna; kontrol dilaporkan lewat FP dan K4.",
        "",
        "## Penyebab Utama",
        "",
        "- Jarak strict vs partial besar: deteksi `PERSON` sering ada, tetapi batas span tidak sama persis dengan gold.",
        "- Model sering memecah nama dua token menjadi satu token atau dua span terpisah; postprocessing final tidak menggabungkan span `PERSON` yang bersebelahan.",
        "- Aturan trailing `COMMON_WORDS`/`ORG_TOKENS` memotong nama sah yang token terakhirnya kebetulan kata umum, misalnya `Ivan Raja -> Ivan`.",
        "- Prompt kontrol dengan kata umum (`budi`, `sari`, `dewi`, dan sejenisnya) memicu false positive `PERSON`; ini terlihat pada K4.",
        "- Lowercase bukan penyebab utama; penurunan terbesar tetap berasal dari batas span dan aturan trailing.",
        "",
        "## Konfigurasi Evaluasi",
        "",
        "- Engine: `cahya/bert-base-indonesian-NER` via `TransformersNlpEngine` Presidio.",
        "- Threshold: `0.64`.",
        "- Postprocessing: aturan final `person_postprocessing.py` (gelar, trailing org/common, split `A - B`).",
        "- Backend: `sanitize_prompt` dari `main.py`, termasuk `_clean_analysis_results` dan anonymizer.",
        "- Seed dataset: `42`; Faker `id_ID`.",
        "- Definisi strict: span dan tipe `PERSON` harus sama persis.",
        "- Definisi partial: overlap span atau substring nilai setelah normalisasi.",
        "- Bootstrap 95% CI: 1000 resample atas prompt.",
        "",
        "## Komposisi Dataset",
        "",
        "| Kategori | Jumlah | Gold PERSON | Kasus | Isi |",
        "| --- | ---: | ---: | --- | --- |",
    ]
    category_descriptions = {
        "formal": "Templat formal, nama berhuruf kapital normal.",
        "colloquial": "Templat kolokial, nama berhuruf kapital normal.",
        "mixed": "Templat campur Indonesia-Inggris, nama berhuruf kapital normal.",
        "lowercase": "Templat formal/kolokial/mixed yang seluruh teksnya di-lowercase.",
        "control": "Prompt aman tanpa gold PERSON (generic, organisasi/lokasi, kata umum).",
    }
    for category in CATEGORIES:
        subset = [item for item in records if item["category"] == category]
        lines.append(
            f"| {category} | {len(subset)} | {sum(len(item['gold_person']) for item in subset)} | "
            f"{', '.join(sorted({item['case'] for item in subset}))} | {category_descriptions[category]} |"
        )

    lines += [
        "",
        "## Hasil per Kategori",
        "",
        "| Kategori | Skema | TP | FP | FN | Precision | Recall | F1 | 95% CI P |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for category in ["formal", "colloquial", "mixed", "lowercase"]:
        result = by_category[category]
        for scheme in ["strict", "partial"]:
            metrics = result[scheme]
            ci = metrics["bootstrap_95"]["precision"]
            lines.append(
                f"| {category} | {scheme} | {metrics['tp']} | {metrics['fp']} | {metrics['fn']} | "
                f"{pct(metrics['precision'])} | {pct(metrics['recall'])} | {pct(metrics['f1'])} | "
                f"{pct(ci['low'])}-{pct(ci['high'])} |"
            )
    lines += [
        "",
        "Kontrol: 100 prompt, gold `PERSON` = 0, "
        f"FP = {control_summary['strict']['fp']}, K4 = {len(control_changed)}/100 ({k4*100:.2f}%).",
        "",
        "## Hasil per Kapitalisasi",
        "",
        "| Kasus | Prompt | Skema | TP | FP | FN | Precision | Recall | F1 | 95% CI P |",
        "| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for name, result in [("normal", normal_summary), ("lowercase", lower_summary)]:
        for scheme in ["strict", "partial"]:
            metrics = result[scheme]
            ci = metrics["bootstrap_95"]["precision"]
            lines.append(
                f"| {name} | {result['prompts']} | {scheme} | {metrics['tp']} | {metrics['fp']} | {metrics['fn']} | "
                f"{pct(metrics['precision'])} | {pct(metrics['recall'])} | {pct(metrics['f1'])} | "
                f"{pct(ci['low'])}-{pct(ci['high'])} |"
            )

    lines += [
        "",
        "## Lowercase per Templat",
        "",
        "| Templat | Prompt | Skema | TP | FP | FN | Precision | Recall | F1 |",
        "| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for template in ["formal", "colloquial", "mixed"]:
        result = lower_by_template[template]
        for scheme in ["strict", "partial"]:
            metrics = result[scheme]
            lines.append(
                f"| {template} | {result['prompts']} | {scheme} | {metrics['tp']} | {metrics['fp']} | {metrics['fn']} | "
                f"{pct(metrics['precision'])} | {pct(metrics['recall'])} | {pct(metrics['f1'])} |"
            )

    lines += [
        "",
        "## K4: Prompt Kontrol yang Berubah karena PERSON",
        "",
        f"- Prompt kontrol: **{len(control)}**.",
        f"- Kontrol dengan prediksi `PERSON`: **{len(control_person)}**.",
        f"- Kontrol yang teksnya berubah karena `PERSON`: **{len(control_changed)}**.",
        f"- K4: **{k4*100:.2f}%**.",
        "",
        "| Subtipe kontrol | Jumlah berubah |",
        "| --- | ---: |",
    ]
    for key, value in control_subtype_counts.most_common():
        lines.append(f"| {key} | {value} |")
    lines += [
        "",
        "| ID | Subtipe | Teks | Prediksi PERSON | Skor |",
        "| ---: | --- | --- | --- | ---: |",
    ]
    for item in control_changed[:10]:
        preds = ", ".join(f"`{pred['value']}`" for pred in item["pred_person"])
        scores = ", ".join(f"{pred['score']:.4f}" for pred in item["pred_person"])
        lines.append(
            f"| {item['id']} | {item.get('control_subtype', '')} | `{item['text']}` | {preds} | {scores} |"
        )

    lines += [
        "",
        "## Analisis Kata Umum dan Kapitalisasi",
        "",
        "| Kelompok gold | Total | Cocok strict | Recall strict |",
        "| --- | ---: | ---: | ---: |",
    ]
    for key, label in [("common", "Nama mengandung token umum/gelar/org"), ("other", "Nama lain")]:
        stats = common_name_stats[key]
        recall = stats["matched"] / stats["total"] if stats["total"] else 0.0
        lines.append(f"| {label} | {stats['total']} | {stats['matched']} | {pct(recall)} |")

    lines += [
        "",
        "| Token terakhir gold | Total | Cocok strict | Recall strict |",
        "| --- | ---: | ---: | ---: |",
    ]
    for key, label in [
        ("common", "Kata umum (`COMMON_WORDS`)"),
        ("org", "Token organisasi (`ORG_TOKENS`)"),
        ("title", "Gelar (`TITLE_WORDS`)"),
        ("other", "Token lain"),
    ]:
        stats = name_ending_stats[key]
        recall = stats["matched"] / stats["total"] if stats["total"] else 0.0
        lines.append(f"| {label} | {stats['total']} | {stats['matched']} | {pct(recall)} |")

    lines += [
        "",
        "Temuan khusus:",
        "",
        f"- Nama sah yang dipotong oleh aturan trailing common/org: **{len(stripped_name_examples)}** kasus.",
        f"- FN/FP karena model hanya mengambil sebagian nama (`model_split_name`): FN **{len(model_split_examples)}**; lihat tabel kategori.",
        f"- FP karena gelar tidak ter-strip (`title_not_stripped`): **{len(title_fp_examples)}** kasus.",
        f"- Perbandingan normal vs lowercase: strict recall normal **{pct(normal_summary['strict']['recall'])}**, lowercase **{pct(lower_summary['strict']['recall'])}**.",
        f"- Perbandingan normal vs lowercase: strict precision normal **{pct(normal_summary['strict']['precision'])}**, lowercase **{pct(lower_summary['strict']['precision'])}**.",
        "- Perbedaan normal vs lowercase tidak murni efek kapitalisasi karena komposisi templat dan nama pada subset lowercase berbeda; lihat tabel lowercase per templat.",
        "",
        "Contoh nama sah yang terpotong:",
        "",
    ]
    if stripped_name_examples:
        for item in stripped_name_examples[:10]:
            lines.append(
                f"- id {item['id']} ({item['category']}): gold `{item['gold']['value']}`, pred `{item['pred']['value']}`, terhapus `{item['removed']}`."
            )
    else:
        lines.append("- Tidak ada kasus yang terdeteksi.")
    lines += ["", "Contoh model hanya mengambil sebagian nama:", ""]
    if model_split_examples:
        for item in model_split_examples[:10]:
            pred = best_overlap(item["gold"], item["pred_person"])
            pred_text = pred["value"] if pred else "(tidak ada)"
            lines.append(
                f"- id {item['id']} ({item['category']}): gold `{item['gold']['value']}`, pred `{pred_text}`."
            )
    else:
        lines.append("- Tidak ada kasus yang terdeteksi.")
    if title_fp_examples:
        lines += ["", "Contoh gelar tidak ter-strip:", ""]
        for item in title_fp_examples[:10]:
            lines.append(
                f"- id {item['id']} ({item['category']}): pred `{item['pred']['value']}` score {item['pred']['score']:.4f}, gold `{', '.join(g['value'] for g in item['gold'])}`."
            )

    lines += [
        "",
        "## Kategori Error",
        "",
        "### False Positive",
        "",
        "| Kategori | Jumlah |",
        "| --- | ---: |",
    ]
    for key, value in fp_counts.most_common():
        lines.append(f"| {key} | {value} |")
    lines += ["", "### False Negative", "", "| Kategori | Jumlah |", "| --- | ---: |"]
    for key, value in fn_counts.most_common():
        lines.append(f"| {key} | {value} |")

    lines += [
        "",
        f"## 30 False Positive (dari {len(fp_sorted)} total)",
        "",
    ]
    for item in fp_sorted[:30]:
        pred = item["pred"]
        gold_text = ", ".join(
            f"`{gold['value']}` [{gold['start']}:{gold['end']}]" for gold in item["gold"]
        ) or "(tidak ada gold PERSON)"
        lines += [
            f"### FP id {item['id']} - {item['error_category']}",
            "",
            f"Kategori: `{item['category']}` / `{item['template_type']}` / `{item['case']}`",
            "",
            f"Teks: `{item['text']}`",
            "",
            f"Pred: `{pred['value']}` [{pred['start']}:{pred['end']}] score={pred['score']:.4f}",
            "",
            f"Gold: {gold_text}",
            "",
        ]

    lines += [
        f"## 30 False Negative (dari {len(fn_sorted)} total)",
        "",
    ]
    for item in fn_sorted[:30]:
        gold = item["gold"]
        best = best_overlap(gold, item["pred_person"])
        best_text = (
            f"`{best['value']}` [{best['start']}:{best['end']}] score={best['score']:.4f}"
            if best
            else "(tidak ada pred PERSON final)"
        )
        raw_best = best_overlap(gold, item["raw_all"])
        raw_text = (
            f"`{raw_best['value']}` type={raw_best['entity_type']} score={raw_best['score']:.4f}"
            if raw_best
            else "(tidak ada raw overlap)"
        )
        lines += [
            f"### FN id {item['id']} - {item['error_category']}",
            "",
            f"Kategori: `{item['category']}` / `{item['template_type']}` / `{item['case']}`",
            "",
            f"Teks: `{item['text']}`",
            "",
            f"Gold: `{gold['value']}` [{gold['start']}:{gold['end']}]",
            "",
            f"Pred PERSON final: {best_text}",
            "",
            f"Raw overlap: {raw_text}",
            "",
        ]

    indonlu_path = ARTIFACTS / "final_test_metrics.json"
    if indonlu_path.exists():
        indonlu = json.loads(indonlu_path.read_text(encoding="utf-8"))["final"]
        lines += [
            "## Perbandingan dengan IndoNLU",
            "",
            "| Dataset | Prompt | Gold PERSON | Skema | Precision | Recall | F1 |",
            "| --- | ---: | ---: | --- | ---: | ---: | ---: |",
        ]
        for name, result in [
            ("Sintetis 500 (termasuk kontrol)", all_summary),
            ("Sintetis 400 non-kontrol", non_control_summary),
        ]:
            for scheme in ["strict", "partial"]:
                metrics = result[scheme]
                lines.append(
                    f"| {name} | {result['prompts']} | {result['gold_person']} | {scheme} | "
                    f"{pct(metrics['precision'])} | {pct(metrics['recall'])} | {pct(metrics['f1'])} |"
                )
        for scheme in ["strict", "partial"]:
            metrics = indonlu[scheme]
            lines.append(
                f"| IndoNLU test | 418 | 299 | {scheme} | "
                f"{pct(metrics['precision'])} | {pct(metrics['recall'])} | {pct(metrics['f1'])} |"
            )
        strict_delta_p = (all_summary["strict"]["precision"] - indonlu["strict"]["precision"]) * 100
        strict_delta_r = (all_summary["strict"]["recall"] - indonlu["strict"]["recall"]) * 100
        partial_delta_p = (all_summary["partial"]["precision"] - indonlu["partial"]["precision"]) * 100
        partial_delta_r = (all_summary["partial"]["recall"] - indonlu["partial"]["recall"]) * 100
        lines += [
            "",
            f"- Delta strict precision sintetis vs IndoNLU: **{strict_delta_p:+.2f} pp**.",
            f"- Delta strict recall sintetis vs IndoNLU: **{strict_delta_r:+.2f} pp**.",
            f"- Delta partial precision sintetis vs IndoNLU: **{partial_delta_p:+.2f} pp**.",
            f"- Delta partial recall sintetis vs IndoNLU: **{partial_delta_r:+.2f} pp**.",
            "",
            "Perbedaan utama: prompt sintetis memakai nama Faker, sapaan/gelar, campuran Indonesia-Inggris, variasi lowercase, dan 100 prompt kontrol; IndoNLU berupa berita, seluruhnya lowercase, tanpa kontrol, dan gold-nya mengandung noise. Karena itu angka tidak sepenuhnya apple-to-apple.",
        ]
    else:
        lines += [
            "## Perbandingan dengan IndoNLU",
            "",
            "`final_test_metrics.json` tidak ditemukan; perbandingan dilewati.",
        ]

    lines += [
        "",
        "## Kesimpulan",
        "",
        f"- Pada dataset sintetis ini, strict precision **{pct(all_summary['strict']['precision'])}**, strict recall **{pct(all_summary['strict']['recall'])}**, strict F1 **{pct(all_summary['strict']['f1'])}**.",
        f"- Partial precision **{pct(all_summary['partial']['precision'])}**, partial recall **{pct(all_summary['partial']['recall'])}**, partial F1 **{pct(all_summary['partial']['f1'])}**.",
        f"- K4 = **{k4*100:.2f}%** dari prompt kontrol berubah karena `PERSON` salah terdeteksi.",
        f"- Penyebab dominan strict rendah: model memecah nama atau hanya mengambil sebagian nama, ditambah aturan trailing common/org memotong nama sah (**{len(stripped_name_examples)}** kasus terpotong).",
        "- Lowercase vs normal case dibandingkan, tetapi subsetnya tidak berpasangan; penurunan utama bukan dari kapitalisasi.",
        "- Tidak ada tuning pada data sintetis ini. Backend tidak diubah.",
        "",
        "## Batasan",
        "",
        "- Dataset sintetis dibuat sendiri karena dataset 500 prompt berlabel `PERSON` tidak tersedia di repo.",
        "- Nama Faker dan templat tidak mewakili seluruh distribusi prompt pengguna.",
        "- Gold `PERSON` hanya mencakup nama; entitas lain tidak dievaluasi.",
        "- Sebagian prompt kontrol sengaja memuat kata yang juga nama (mis. `budi`, `sari`, `dewi`) untuk menguji false positive.",
        "- Angka sintetis dan IndoNLU tidak sepenuhnya sebanding karena domain, kasus, dan komposisi gold berbeda.",
        "",
        "## Reproduksi",
        "",
        "```powershell",
        ".venv\\Scripts\\python.exe eval\\ner_diagnosis\\synthetic_person_eval.py",
        "```",
        "",
        "Artefak: `synthetic_person_prompts.jsonl`, `synthetic_person_predictions.jsonl`, `synthetic_person_metrics.json`, `synthetic_person_fp.csv`, `synthetic_person_fn.csv`.",
    ]

    (REPORTS / "synthetic_person_report.md").write_text("\n".join(lines), encoding="utf-8")
    print(
        json.dumps(
            {
                "overall_strict": all_summary["strict"],
                "overall_partial": all_summary["partial"],
                "non_control_strict": non_control_summary["strict"],
                "non_control_partial": non_control_summary["partial"],
                "k4": metrics_payload["k4"],
                "timing": all_summary["timing"],
                "fp_categories": dict(fp_counts),
                "fn_categories": dict(fn_counts),
            },
            indent=2,
        )
    )
    print(f"wrote {ARTIFACTS / 'synthetic_person_metrics.json'}")
    print(f"wrote {REPORTS / 'synthetic_person_report.md'}")


if __name__ == "__main__":
    main()
