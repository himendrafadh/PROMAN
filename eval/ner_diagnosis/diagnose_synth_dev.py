"""Offline diagnosis of existing synthetic and DEV artifacts; never load a model.

Run from the repository root: .venv/Scripts/python.exe eval/ner_diagnosis/diagnose_synth_dev.py
Only the two explicitly named diagnosis outputs are written. No TEST input is opened.
"""
from __future__ import annotations

import ast
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "eval" / "ner_diagnosis" / "artifacts"
OUTPUT = ART / "synth_dev_diagnosis.json"
REPORT = ROOT / "reports" / "synthetic_person_diagnosis.md"
INPUTS = [
    ART / "synthetic_person_predictions.jsonl",
    ART / "synthetic_person_prompts.jsonl",
    ART / "synthetic_person_fn.csv",
    ART / "synthetic_person_fp.csv",
    ART / "synthetic_person_metrics.json",
    ART / "final_dev_predictions.jsonl",
    ART / "final_dev_fn.csv",
    ART / "final_dev_fp.csv",
    ROOT / "eval" / "ner_diagnosis" / "legacy_person_postprocessing.py",
    ROOT / "eval" / "ner_diagnosis" / "synthetic_person_eval.py",
    ROOT / "eval" / "ner_diagnosis" / "common.py",
]


def read_jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def constants(tree, names):
    """Accept only literal values or the existing set('literal'.split()) form."""
    result = {}
    for node in tree.body:
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        target = node.targets[0]
        if not isinstance(target, ast.Name) or target.id not in names:
            continue
        value = node.value
        if (isinstance(value, ast.Call) and isinstance(value.func, ast.Name)
                and value.func.id == "set" and len(value.args) == 1
                and not value.keywords):
            split = value.args[0]
            if not (isinstance(split, ast.Call) and isinstance(split.func, ast.Attribute)
                    and split.func.attr == "split" and isinstance(split.func.value, ast.Constant)
                    and isinstance(split.func.value.value, str) and not split.args and not split.keywords):
                raise ValueError("Unsupported constant expression")
            result[target.id] = set(split.func.value.value.split())
        else:
            result[target.id] = ast.literal_eval(value)
    if set(result) != set(names):
        raise ValueError(f"Missing constants: {set(names) - set(result)}")
    return result


def load_rules():
    path = INPUTS[8]
    tree = ast.parse(path.read_text(encoding="utf-8"))
    words = constants(tree, {"COMMON_WORDS", "ORG_TOKENS", "TITLE_WORDS"})
    selected = [node for node in tree.body if isinstance(node, ast.FunctionDef)
                and node.name in {"_clean_token", "_trim_result"}]
    if len(selected) != 2:
        raise ValueError("Expected two pure trimming functions")
    # Execute only the two reviewed pure functions, not any module-level imports.
    module = ast.Module(body=[ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0), *selected], type_ignores=[])
    namespace = {**words, "RecognizerResult": SimpleNamespace}
    exec(compile(ast.fix_missing_locations(module), str(path), "exec"), namespace)
    return words, namespace["_trim_result"]


def intersects(a, b):
    return min(a["end"], b["end"]) > max(a["start"], b["start"])


def key(span):
    return span["start"], span["end"]


def clean(value):
    return value.strip(".,;:!?()[]{}\"'").lower()


def main():
    hashes = {str(p.relative_to(ROOT)).replace("\\", "/"): hashlib.sha256(p.read_bytes()).hexdigest() for p in INPUTS}
    records = read_jsonl(INPUTS[0])
    prompts = read_jsonl(INPUTS[1])
    fn, fp = read_csv(INPUTS[2]), read_csv(INPUTS[3])
    metrics = json.loads(INPUTS[4].read_text(encoding="utf-8"))
    dev = read_jsonl(INPUTS[5])
    dev_fn, dev_fp = read_csv(INPUTS[6]), read_csv(INPUTS[7])
    words, trim = load_rules()
    generator_tree = ast.parse(INPUTS[9].read_text(encoding="utf-8"))
    generator = constants(generator_tree, {"TITLES", "COMMON_LAST_NAMES", "THRESHOLD"})
    threshold = metrics["threshold"]
    discrepancies = []
    checks = []

    def check(name, observed, expected):
        item = {"check": name, "observed": observed, "expected": expected, "ok": observed == expected}
        checks.append(item)
        if not item["ok"]:
            discrepancies.append(item)

    by_id = {r["id"]: r for r in records}
    check("unique prediction IDs", len(by_id), len(records))
    check("prompt/prediction base records", [{k: r.get(k) for k in p} for p, r in zip(prompts, records)], prompts)
    # Do not embed the entire prompt list in the audit summary.
    checks[-1] = {"check": checks[-1]["check"], "ok": checks[-1]["ok"]}
    check("prompt count", len(prompts), len(records))
    invalid = []
    for r in records:
        for field in ("gold_person", "raw_all", "pred_all", "pred_person", "strict_fn_items", "strict_fp_items"):
            for s in r[field]:
                if not (0 <= s["start"] < s["end"] <= len(r["text"]) and r["text"][s["start"]:s["end"]] == s["value"]):
                    invalid.append([r["id"], field, s])
        check_person = [s for s in r["pred_all"] if s["entity_type"] == "PERSON"]
        if check_person != r["pred_person"]:
            invalid.append([r["id"], "pred_person differs from pred_all"])
    check("invalid synthetic spans / PERSON list", invalid, [])
    counts = {"total": len(records), "non_control": sum(not r["control"] for r in records),
              "control": sum(r["control"] for r in records),
              "gold_person": sum(len(r["gold_person"]) for r in records)}
    check("metrics counts", counts, metrics["counts"])
    strict = Counter()
    for r in records:
        gold_keys, pred_keys = Counter(map(key, r["gold_person"])), Counter(map(key, r["pred_person"]))
        tp = sum((gold_keys & pred_keys).values())
        strict.update(tp=tp, fp=len(r["pred_person"]) - tp, fn=len(r["gold_person"]) - tp)
    check("strict totals", dict(strict), {k: metrics["overall"]["strict"][k] for k in ("tp", "fp", "fn")})
    for label, rows in (("fn", fn), ("fp", fp)):
        check(f"{label} CSV category counts", dict(Counter(x["error_category"] for x in rows)), metrics[f"{label}_categories"])
        csv_keys = Counter((int(x["id"]), int(x[f"{'gold' if label == 'fn' else 'pred'}_start"]), int(x[f"{'gold' if label == 'fn' else 'pred'}_end"])) for x in rows)
        artifact_keys = Counter((r["id"], s["start"], s["end"]) for r in records for s in r[f"strict_{label}_items"])
        check(f"{label} CSV span identities", csv_keys == artifact_keys, True)
        check(f"{label} CSV total", len(rows), strict[label])
    check("source threshold", generator["THRESHOLD"], threshold)

    trailing, split = [], []
    split_by_label = Counter()
    trailing_labeled = {(int(x["id"]), int(x["gold_start"]), int(x["gold_end"])) for x in fn if x["error_category"] == "trailing_common_strip"}
    labels = {(int(x["id"]), int(x["gold_start"]), int(x["gold_end"])): x["error_category"] for x in fn}
    verified_trailing_keys = set()
    for r in sorted(records, key=lambda x: x["id"]):
        raw_person = [s for s in r["raw_all"] if s["entity_type"] == "PERSON"]
        for g in sorted(r["gold_person"], key=key):
            identity = (r["id"], *key(g))
            base = {"id": r["id"], "category": r["category"], "text": r["text"], "gold": g,
                    "post_pred_person": r["pred_person"], "legacy_fn_category": labels.get(identity)}
            evidence = []
            for raw in raw_person:
                if raw["score"] < threshold or not (raw["start"] <= g["start"] and raw["end"] >= g["end"]):
                    continue
                for out in trim(r["text"], SimpleNamespace(**raw)):
                    post = next((p for p in r["pred_person"] if key(p) == (out.start, out.end)), None)
                    if post is None or not (g["start"] <= post["start"] < post["end"] < g["end"] <= raw["end"]):
                        continue
                    removed = r["text"][post["end"]:g["end"]]
                    tokens = [clean(t) for t in removed.split()]
                    if tokens and all(t in words["COMMON_WORDS"] for t in tokens):
                        evidence.append({"raw_person": raw, "post_pred": post,
                                         "removed_gold_suffix": {"start": post["end"], "end": g["end"], "value": removed},
                                         "score_delta_raw_post": post["score"] - raw["score"]})
            if evidence:
                trailing.append({**base, "evidence": evidence})
                verified_trailing_keys.add(identity)
            hits = sorted([s for s in raw_person if intersects(s, g)], key=key)
            # Two distinct, non-overlapping raw PERSON pieces; no full-name raw PERSON.
            pairs = [[a, b] for i, a in enumerate(hits) for b in hits[i + 1:]
                     if a["end"] <= b["start"] and key(a) != key(b)]
            full_raw = any(s["start"] <= g["start"] and s["end"] >= g["end"] for s in hits)
            if pairs and not full_raw:
                split.append({**base, "raw_person_intersections": hits, "raw_pairs": pairs,
                              "all_raw_scores_at_threshold": all(s["score"] >= threshold for s in hits),
                              "gaps": [r["text"][a["end"]:b["start"]] for a, b in pairs]})
                split_by_label[labels.get(identity, "not_strict_fn")] += 1

    unverified_trailing = []
    for identity in sorted(trailing_labeled - verified_trailing_keys):
        rid, start, end = identity
        r = by_id[rid]
        gold = next(g for g in r["gold_person"] if key(g) == (start, end))
        raw_hits = [s for s in r["raw_all"] if s["entity_type"] == "PERSON" and intersects(s, gold)]
        full_raw = [s for s in raw_hits if s["start"] <= start and s["end"] >= end]
        reason = ("no_raw_PERSON_covering_full_gold" if not full_raw else
                  "full_raw_below_threshold" if all(s["score"] < threshold for s in full_raw) else
                  "replay_does_not_prove_common_gold_suffix_removal")
        unverified_trailing.append({"id": rid, "text": r["text"], "gold": gold,
                                    "raw_person_intersections": raw_hits,
                                    "post_pred_person": r["pred_person"], "reason": reason})
    verified_split_keys = {(x["id"], *key(x["gold"])) for x in split}
    unverified_legacy_split = [list(identity) for identity, label in sorted(labels.items())
                               if label == "model_split_name" and identity not in verified_split_keys]

    controls = [r for r in records if r["control"]]
    changed = []
    for r in controls:
        if r["masked_text"] == r["text"]:
            continue
        types = {s["entity_type"] for s in r["pred_all"]}
        category = "both" if "PERSON" in types and types - {"PERSON"} else "PERSON only" if "PERSON" in types else "other only" if types else "unattributed"
        changed.append({"id": r["id"], "text": r["text"], "masked_text": r["masked_text"],
                        "pred_all": r["pred_all"], "category": category, "control_subtype": r["control_subtype"]})
    changed_categories = {k: sum(x["category"] == k for x in changed) for k in ("PERSON only", "other only", "both", "unattributed")}
    person_changed = sum(x["category"] in {"PERSON only", "both"} for x in changed)
    check("changed controls with PERSON vs K4", person_changed, metrics["k4"]["control_changed_due_to_person"])
    check("requested 11 changed controls (all types)", len(changed), 11)
    check("legacy model_split_name FN count", sum(x["error_category"] == "model_split_name" for x in fn), metrics["model_split_name_count"])
    check("legacy postprocess_strip_count is label count, not causal proof", len(trailing_labeled), metrics["postprocess_strip_count"])

    # DEV-only gold artifact: never read the combined corpus or a split containing TEST.
    dev_context = {}
    for row in dev_fn + dev_fp:
        dev_context[int(row["id"])] = row["text"]
    title_examples, suffix_examples, outside_titles = [], [], []
    title_words = words["TITLE_WORDS"] | {"h", "hj", "haji", "hajjah"}
    # Academic/generational suffix probes are observations, not an invented annotation rule.
    suffix_probes = {"sh", "skom", "ssi", "spd", "se", "st", "msi", "mm", "mkom", "msc", "phd", "jr", "sr"}
    dev_values = []
    for r in dev:
        text = dev_context.get(r["id"])
        for g in r["gold_person"]:
            dev_values.append(g["value"])
            item = {"id": r["id"], "gold": g}
            if text is not None:
                item["text"] = text
                item["context_offsets_verified"] = text[g["start"]:g["end"]] == g["value"]
            tokens = g["value"].split()
            if clean(tokens[0]) in title_words:
                title_examples.append(item)
            if tokens[-1].lower().strip(",;:").replace(".", "") in suffix_probes:
                suffix_examples.append(item)
            if text is not None and text[g["start"]:g["end"]] == g["value"]:
                before = text[:g["start"]].split()
                if before and clean(before[-1]) in title_words:
                    outside_titles.append({**item, "preceding_title_outside_gold": before[-1]})
    synthetic_titles = [r for r in records if not r["control"] and r["title"]]
    title_flag_mismatches = [r["id"] for r in synthetic_titles
                            if r["title_supported"] != (clean(r["title"]) in words["TITLE_WORDS"])]
    policy = {"synthetic_title_counts": dict(Counter(r["title"] for r in synthetic_titles)),
              "synthetic_title_prompts": len(synthetic_titles),
              "synthetic_title_supported_punctuation_mismatch_ids": title_flag_mismatches,
              "synthetic_common_endings": dict(Counter(g["value"].split()[-1].lower() for r in records for g in r["gold_person"] if clean(g["value"].split()[-1]) in words["COMMON_WORDS"])),
              "dev_records": len(dev), "dev_gold_count": len(dev_values),
              "dev_title_in_gold": title_examples, "dev_title_outside_gold_available_context": outside_titles,
              "dev_suffix_probe_matches": suffix_examples, "dev_context_records_available": len(dev_context),
              "dev_all_gold_values": dev_values,
              "source_locations": {"generator": "synthetic_person_eval.py:204-241,244-290", "bio_gold": "common.py:98-143", "trimming": "legacy_person_postprocessing.py:77-84"}}
    summary = {"counts": counts, "strict": dict(strict), "legacy_fn_categories": metrics["fn_categories"],
               "legacy_fp_categories": metrics["fp_categories"],
               "verified_trailing_gold_cases": len(trailing), "legacy_trailing_not_verified": sorted(trailing_labeled - verified_trailing_keys),
               "verified_trailing_not_legacy_labeled": sorted(verified_trailing_keys - trailing_labeled),
               "verified_split_gold_cases": len(split), "verified_split_by_legacy_fn_category": dict(split_by_label),
               "changed_controls": len(changed), "changed_control_categories": changed_categories,
               "control_person_spans": sum(len(r["pred_person"]) for r in controls),
               "example_limit": 25, "trailing_examples_exported": min(25, len(trailing)), "split_examples_exported": min(25, len(split))}
    payload = {"scope": "existing synthetic artifacts and DEV only; no backend/model imports, no TEST access",
               "input_sha256": hashes, "summary": summary, "audit_checks": checks, "artifact_discrepancies": discrepancies,
               "gold_policy_evidence": policy, "trailing_common_examples": trailing[:25], "model_split_examples": split[:25],
               "all_changed_controls": changed,
               "legacy_trailing_without_causal_proof": unverified_trailing,
               "legacy_model_split_without_two_raw_spans": unverified_legacy_split,
               "all_verified_trailing_keys": [[x["id"], *key(x["gold"])] for x in trailing],
               "all_verified_split_keys": [[x["id"], *key(x["gold"])] for x in split]}

    def span(s):
        score = f"; score={s['score']!r}" if "score" in s else ""
        return f"{s.get('entity_type', 'PERSON')} [{s['start']},{s['end']}) {json.dumps(s['value'], ensure_ascii=False)}{score}"

    lines = ["# Diagnosis PERSON sintetis dan kebijakan gold DEV", "",
             "## Ruang lingkup dan reproduksi", "",
             "Diagnosis offline dari artefak yang sudah ada. Tidak menjalankan generator, model, backend, evaluasi baru, atau mengakses SYNTH-TEST/IndoNLU TEST. Korpus gabungan dan artefak TEST tidak dibuka. Tidak ada perubahan backend atau artefak masukan.", "",
             "Jalankan dari root proyek pada Windows:", "", "```text",
             ".venv/Scripts/python.exe eval/ner_diagnosis/diagnose_synth_dev.py", "```", "",
             "Skrip hanya menggunakan pustaka standar. Konstanta dan dua fungsi trimming murni diambil melalui AST; `synthetic_person_eval`, `main`, dan `person_postprocessing` tidak diimpor. Replay trimming menguji mekanisme pada raw tersimpan, bukan rerun inference. Hash SHA-256 seluruh input tersimpan di JSON dan diperiksa lagi sebelum penulisan.", "",
             "Baseline menggunakan snapshot arsip `eval/ner_diagnosis/legacy_person_postprocessing.py`, bukan backend aktif `person_postprocessing.py`. Snapshot pra-perubahan ini mereproduksi diagnosis sebelumnya setelah backend berubah, menggunakan cache sintetis dan DEV asli yang sama; backend final tetap dibekukan dan tidak dimuat atau diubah.", "",
             "Offset adalah indeks karakter Python pada teks asli, berbasis nol dengan batas akhir eksklusif `[start,end)`. Skor raw tidak dibulatkan; skor post adalah nilai yang disimpan artefak (umumnya empat desimal).", "",
             "## Hitungan dan audit", "",
             f"- Prompt: {counts['total']}; nonkontrol: {counts['non_control']}; kontrol: {counts['control']}; gold PERSON: {counts['gold_person']}.",
             f"- Strict dihitung ulang: TP {strict['tp']}, FP {strict['fp']}, FN {strict['fn']}.",
             f"- CSV FN: {len(fn)}; CSV FP: {len(fp)}. Ketidaksesuaian audit artefak: {len(discrepancies)}.",
             f"- Label lama FN: `{json.dumps(metrics['fn_categories'], ensure_ascii=False)}`.",
             f"- Label lama FP: `{json.dumps(metrics['fp_categories'], ensure_ascii=False)}`.", "",
             "### Perbedaan label heuristik vs bukti raw", "",
             f"- `postprocess_strip_count={metrics['postprocess_strip_count']}` adalah jumlah label FN trailing; terbukti replay raw-ke-post memotong suffix gold COMMON_WORDS: **{len(trailing)} gold**. Label trailing tanpa bukti tersebut: {len(trailing_labeled - verified_trailing_keys)}; bukti di luar label trailing: {len(verified_trailing_keys - trailing_labeled)}.",
             f"- `model_split_name_count={metrics['model_split_name_count']}` adalah jumlah label FN subset-span, bukan jumlah nama dengan dua span raw. Dua span PERSON raw berbeda dan tidak overlap yang sama-sama mengiris satu gold, tanpa raw PERSON penuh: **{len(split)} gold**. Distribusi label lama: `{dict(split_by_label)}`.",
             f"- Dari {metrics['model_split_name_count']} FN berlabel model_split_name, {split_by_label['model_split_name']} memenuhi bukti dua span raw dan {len(unverified_legacy_split)} tidak. Daftar ID/offset yang tidak terverifikasi tersedia di JSON.",
             "- Label `model_split_name` lama juga dapat berarti hanya satu bagian nama terdeteksi; skor di bawah threshold dan trimming dapat membuat distribusi raw berbeda dari post. Split yang terbukti tetap tidak otomatis berarti kedua bagian lolos threshold.",
             "- Satu gold adalah satu kasus; nama berbeda dalam prompt yang sama dihitung terpisah. Contoh dipilih deterministik menurut ID dan offset, bukan menurut skor atau keberhasilan.", "",
             "## Kebijakan gold: gelar dan suffix", "",
             "### Sintetis: aturan generator yang eksplisit", "",
             "`make_name` menyusun tepat `fake.first_name() + ' ' + (COMMON_LAST_NAMES atau fake.last_name())`; bukan `fake.name()`. Gelar terpisah dipilih dari " + repr(generator["TITLES"]) + ". `attach_gold(text, names)` mencari nama lengkap saja dengan batas kata dan memasukkan seluruh karakter nama, tidak memasukkan `{title}` di depannya. Lowercase mengubah teks dan nama sebelum gold dibentuk.", "",
             "Tidak ada generator suffix akademik atau aturan membuang suffix gelar dari nama. Token akhir nama yang kebetulan kata umum tetap bagian gold, bukan suffix yang boleh dihapus. Daftar common last names eksplisit: " + repr(generator["COMMON_LAST_NAMES"]) + ". Dengan demikian Putri/Putra/Raja/Ratu/Bulan yang dihasilkan sebagai nama belakang harus dipertahankan; Sari/Dewi/Budi/Maya tidak otomatis termasuk COMMON_WORDS hanya karena berada di daftar generator.", "",
             f"- Prompt bergelar: {len(synthetic_titles)}; distribusi: `{policy['synthetic_title_counts']}`.",
             f"- Akhiran gold yang benar-benar masuk COMMON_WORDS: `{policy['synthetic_common_endings']}`.",
             f"- Metadata `title_supported` membandingkan `title.strip().lower()` tanpa menghapus titik, sedangkan trimmer menghapus tanda baca. Ada **{len(title_flag_mismatches)}** flag berbeda dari dukungan trimmer yang dinormalisasi; ID lengkap di JSON. Ini ketidakkonsistenan metadata, bukan perubahan gold. `H.` sendiri tidak ada dalam TITLE_WORDS pada snapshot baseline.", "",
             "Trimmer menghapus TITLE_WORDS di kiri, lalu ORG_TOKENS dan COMMON_WORDS di kanan selama tersisa lebih dari satu token. Tidak memeriksa apakah kata terakhir merupakan komponen nama yang sah. Bukti trailing di bawah mensyaratkan raw meliputi gold, skor raw >= threshold, replay menghasilkan offset post yang ada di artefak, dan suffix gold yang hilang seluruhnya COMMON_WORDS. Selisih kecil skor raw/post dapat berasal dari pembulatan; bukan alasan mengubah threshold.", "",
             "### DEV: kebijakan BIO, bukan asumsi normalisasi gelar", "",
             f"Artefak `final_dev_predictions.jsonl` berisi {len(dev)} kalimat DEV dengan {len(dev_values)} gold PERSON. `common.extract_spans` mengikuti B-PPL/I-PPL (termasuk orphan I) dan batas token; tidak menerapkan penghapusan gelar atau suffix. Gold persis mengikuti anotasi BIO, sehingga kebijakan sintetis 'gelar selalu di luar gold' tidak boleh digeneralisasi ke DEV.", "",
             f"Pencarian token awal gelar (TITLE_WORDS ditambah h/hj/haji/hajjah) menemukan {len(title_examples)} gold yang mengandung gelar awal. Konteks teks hanya tersedia dari CSV kesalahan DEV ({len(dev_context)} ID), bukan seluruh DEV. Contoh di luar gold berikut terbatas pada konteks itu, dan hanya diterima bila offset cocok.", ""]
    lines += ["### Rincian label trailing yang tidak terbukti", ""]
    for item in unverified_trailing:
        lines.append(f"- Label trailing belum terbukti sebagai trimming: ID {item['id']}, gold {span(item['gold'])}; alasan `{item['reason']}`; raw PERSON yang beririsan: {'; '.join(span(s) for s in item['raw_person_intersections']) or '(kosong)'}. Bukti lengkap ada di JSON.")
    lines += ["", "### Bukti gelar dan suffix DEV", ""]
    for item in title_examples:
        lines.append(f"- Gelar di dalam gold: ID {item['id']}, {span(item['gold'])}.")
    for item in outside_titles:
        lines.append(f"- Gelar di luar gold: ID {item['id']}, sebelum gold `{item['preceding_title_outside_gold']}`, {span(item['gold'])}; teks: {json.dumps(item['text'], ensure_ascii=False)}.")
    lines += ["", f"Probe suffix akademik/generasional eksplisit {sorted(suffix_probes)} menemukan {len(suffix_examples)} gold dengan token akhir tersebut. Ini bukan bukti suffix selalu dikeluarkan: generator sintetis tidak menyediakannya dan cakupan DEV terbatas. Tidak ada dasar untuk mengarang kebijakan global 'hapus semua gelar/suffix'; aturan yang dapat dipastikan adalah span BIO apa adanya. Seluruh nilai gold DEV dan hasil probe tersedia di JSON.", "",
              "## Contoh trailing-common trimming terverifikasi", "",
              f"Diminta 25; tersedia {len(trailing)} kasus yang memenuhi bukti; ditampilkan {min(25, len(trailing))}. Jika kurang dari 25, tidak ditambah contoh dari label heuristik saja.", ""]
    for i, item in enumerate(trailing[:25], 1):
        lines += [f"### T{i:02d} — ID {item['id']} ({item['category']})", "", f"- Teks asli: {json.dumps(item['text'], ensure_ascii=False)}", f"- Gold: {span(item['gold'])}"]
        for ev in item["evidence"]:
            lines += [f"- Raw PERSON: {span(ev['raw_person'])}", f"- Post pred hasil replay dan artefak: {span(ev['post_pred'])}", f"- Suffix gold terhapus: {span(ev['removed_gold_suffix'])}"]
        lines.append("")
    lines += ["## Contoh nama terpecah menjadi dua span raw PERSON", "",
              f"Diminta 25; tersedia {len(split)} gold yang memenuhi kriteria raw; ditampilkan {min(25, len(split))}. Bila kurang, tidak menganggap satu span parsial sebagai dua span.", ""]
    for i, item in enumerate(split[:25], 1):
        lines += [f"### S{i:02d} — ID {item['id']} ({item['category']})", "", f"- Teks asli: {json.dumps(item['text'], ensure_ascii=False)}", f"- Gold: {span(item['gold'])}"]
        lines += [f"- Raw: {span(s)}; lolos threshold {threshold}: {s['score'] >= threshold}" for s in item["raw_person_intersections"]]
        lines += [f"- Post PERSON: {'; '.join(span(s) for s in item['post_pred_person']) or '(kosong)'}", f"- Label FN lama: `{item['legacy_fn_category']}`; gap raw: `{item['gaps']}`.", ""]
    lines += ["## Seluruh kontrol yang berubah", "",
              f"Dari {len(controls)} kontrol, {len(changed)} berubah ({len(changed) / len(controls):.1%}). Kategori berdasarkan tipe pada `pred_all`: **PERSON only={changed_categories['PERSON only']}; other only={changed_categories['other only']}; both={changed_categories['both']}**. Span PERSON pada kontrol: {summary['control_person_spans']}. K4 artefak menghitung kontrol dengan PERSON dan teks berubah, bukan semua tipe; pada data ini hitungannya dibandingkan langsung di audit. Kategori menunjukkan asosiasi dengan entitas tersimpan, bukan eksperimen kausal penghilangan tiap entitas.", ""]
    for item in changed:
        lines += [f"### Kontrol ID {item['id']} — {item['category']}", "", f"- Teks: {json.dumps(item['text'], ensure_ascii=False)}", f"- Masked: {json.dumps(item['masked_text'], ensure_ascii=False)}", f"- Subtipe: `{item['control_subtype']}`; gold PERSON kosong."]
        lines += [f"- pred_all: {span(s)}" for s in item["pred_all"]]
        lines.append("")
    lines += ["## Kesimpulan dan keterbatasan", "",
              "Pemotongan common-ending dan fragmentasi model harus dipisahkan berdasarkan raw, bukan nama kategori lama saja. Kontrol kata umum menguji makna leksikal, bukan nama orang; PERSON di kontrol itu adalah FP walau skornya tinggi. Kebijakan gold sintetis mengecualikan title template namun mempertahankan seluruh nama; DEV tidak menormalisasi title/suffix di luar anotasi BIO. Diagnosis ini tidak mengubah aturan, threshold, backend, atau artefak evaluasi.", "",
              "Raw dan post berasal dari dua pemanggilan berbeda pada evaluasi lama. Replay fungsi trimming membuktikan mekanisme yang konsisten dengan artefak tersimpan, bukan tracing internal pemanggilan backend saat itu. Pemeriksaan hash membuktikan input tidak berubah selama diagnosis. Artefak TEST dan korpus gabungan tidak diperlukan atau dibuka.", "",
              "### Ketidaksesuaian audit", "", json.dumps(discrepancies, ensure_ascii=False, indent=2) if discrepancies else "Tidak ditemukan ketidaksesuaian hitungan/identitas span pada audit yang dijalankan. Perbedaan definisi label, metadata gelar, dan keterbatasan bukti telah dijelaskan di atas.", ""]
    for p in INPUTS:
        if hashlib.sha256(p.read_bytes()).hexdigest() != hashes[str(p.relative_to(ROOT)).replace("\\", "/")]:
            raise RuntimeError(f"Input changed during diagnosis: {p}")
    if not REPORT.parent.is_dir():
        raise RuntimeError("Expected verified reports directory")
    OUTPUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    REPORT.write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({"summary": summary, "artifact_discrepancies": discrepancies,
                      "dev_title_in_gold": title_examples, "dev_suffix_probe_matches": suffix_examples,
                      "outputs": [str(OUTPUT.relative_to(ROOT)), str(REPORT.relative_to(ROOT))]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
