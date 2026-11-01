"""Render saved PERSON results only; never infer, tune, or rerun evaluate().

Run from the project root:
    .venv/Scripts/python.exe eval/ner_diagnosis/write_person_revision_report.py

No held-out source is ever opened. Even saved TEST predictions are inaccessible
until the completion marker exists and its hashes have been verified. All inputs
are validated before writing the report and the four explicitly allowed CSVs.
Only the Python standard library is used; backend/model modules are not imported.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict, deque
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "eval/ner_diagnosis/artifacts"
OUT = ART / "person_revision"
REPORT = ROOT / "reports/synthetic_person_report.md"
DIAGNOSIS = ROOT / "reports/synthetic_person_diagnosis.md"
MODES = ("strict", "partial", "token_entity", "token")
INPUT_HASHES: dict[Path, str] = {}


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_bytes(path: Path) -> bytes:
    data = path.read_bytes()
    value = digest(data)
    previous = INPUT_HASHES.setdefault(path, value)
    if previous != value:
        raise ValueError(f"Input changed during report generation: {path.name}")
    return data


def load(path: Path):
    return json.loads(read_bytes(path).decode("utf-8"))


def jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in read_bytes(path).decode("utf-8").splitlines() if line.strip()]


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def check_hash(path: Path, expected: str) -> None:
    require(digest(read_bytes(path)) == expected, f"SHA-256 mismatch: {path.name}")


def cell(value) -> str:
    return str(value).replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def table(headers, rows) -> str:
    return "\n".join([
        "| " + " | ".join(map(cell, headers)) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
        *("| " + " | ".join(map(cell, row)) + " |" for row in rows),
    ])


def pct(value) -> str:
    return f"{100 * value:.2f}%"


def delta(value, reference) -> str:
    return f"{100 * (value - reference):+.2f}"


def yes(value) -> str:
    return "YA" if value else "TIDAK"


def prf(metric) -> str:
    return " / ".join(pct(metric[key]) for key in ("precision", "recall", "f1"))


def guard(candidate, reference) -> bool:
    return (candidate["strict"]["f1"] >= reference["strict"]["f1"] - .0100000001
            and candidate["partial"]["f1"] >= reference["partial"]["f1"] - .0050000001)


def targets(metrics) -> str:
    return f"R≥85: {yes(metrics['partial']['recall'] >= .85)}; K4≤5: {yes(metrics['k4']['total_rate'] <= .05)}"


def validate_metrics(metrics: dict) -> None:
    for mode in MODES:
        row = metrics[mode]
        for key in ("tp", "fp", "fn"):
            require(isinstance(row[key], int) and row[key] >= 0, f"Invalid count: {mode}/{key}")
        for key in ("precision", "recall", "f1"):
            ci = row["bootstrap_95"][key]
            require(0 <= row[key] <= 1 and 0 <= ci["low"] <= ci["high"] <= 1,
                    f"Invalid score/CI: {mode}/{key}")
    k = metrics["k4"]
    require(k["person"] + k["other_only"] == k["total"], "K4 total mismatch")
    require(0 <= k["both"] <= k["person"] <= k["total"] <= k["control_total"], "Invalid K4 counts")
    for name in ("fragment_leakage", "fragment_leakage_person_only"):
        row = metrics[name]
        require(0 <= row["leaked"] <= row["total"], "Invalid leakage count")
        require(row["total"] == metrics["strict"]["tp"] + metrics["strict"]["fn"],
                "Leakage denominator must include all gold PERSON")


def person(spans) -> list[dict]:
    return [s for s in spans if s.get("entity_type", "PERSON") == "PERSON"]


def overlap(a, b) -> bool:
    return max(a["start"], b["start"]) < min(a["end"], b["end"])


def split_gold(gold, predictions) -> bool:
    parts = [p for p in predictions if overlap(gold, p)]
    if any(p["start"] <= gold["start"] and p["end"] >= gold["end"] for p in parts):
        return False
    return any(a["end"] <= b["start"] for a in parts for b in parts if a is not b)


def id_key(value):
    return (0, value) if isinstance(value, int) else (1, str(value))


def errors(records: list[dict], metrics: dict) -> dict[str, list[dict]]:
    """Exact equivalence-class matching; duplicates consume separate partners.

    This is the maximum-cardinality strict match, not greedy partial matching.
    Labels below are retrospective descriptions only, never rule inputs.
    """
    result: dict[str, list[dict]] = {"fp": [], "fn": []}
    for record in records:
        text = record["text"]
        gold, pred = person(record["gold_person"]), person(record["pred_all"])
        bins = defaultdict(deque)
        for i, p in enumerate(pred):
            bins[p["start"], p["end"]].append(i)
        used, missed = set(), []
        for g in gold:
            queue = bins[g["start"], g["end"]]
            if queue:
                used.add(queue.popleft())
            else:
                missed.append(g)
        for kind, spans, counterparts in (("fn", missed, pred),
                                           ("fp", [p for i, p in enumerate(pred) if i not in used], gold)):
            for span in spans:
                intersect = [s for s in counterparts if overlap(span, s)]
                if kind == "fp" and record.get("control", False):
                    category = "spurious_control"
                elif kind == "fn" and split_gold(span, pred):
                    category = "split"
                elif kind == "fp" and any(split_gold(g, pred) for g in intersect):
                    category = "split"
                elif intersect:
                    category = "overlap_boundary"
                else:
                    category = "unmatched" if kind == "fn" else "spurious_noncontrol"
                result[kind].append(dict(
                    id=record["id"], start=span["start"], end=span["end"],
                    value=text[span["start"]:span["end"]], error_category=category,
                    score=span.get("score", ""), control=record.get("control", False),
                    prompt_category=record.get("category", ""),
                    template_id=record.get("template_id", ""), text=text,
                    overlapping_counterparts=json.dumps([
                        dict(start=s["start"], end=s["end"], value=text[s["start"]:s["end"]])
                        for s in intersect], ensure_ascii=False),
                ))
    for kind, items in result.items():
        require(len(items) == metrics["strict"][kind], f"Strict {kind} audit differs from saved metrics")
        counts = Counter(r["error_category"] for r in items)
        items.sort(key=lambda r: (-counts[r["error_category"]], r["error_category"],
                                 id_key(r["id"]), r["start"], r["end"]))
    return result


def csv_text(rows: list[dict]) -> str:
    fields = ("id", "start", "end", "value", "error_category", "score", "control",
              "prompt_category", "template_id", "text", "overlapping_counterparts")
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue()


def validate_records(records, metrics, manifest=None) -> None:
    require(len(records) == 500, "Expected 500 final prompts")
    ids = [r["id"] for r in records]
    require(len(set(ids)) == len(ids), "Duplicate prompt IDs")
    if manifest is not None:
        require(set(ids) == set(manifest["ids"]), "TEST IDs differ from manifest")
        require(Counter(r["category"] for r in records) == manifest["category_counts"],
                "TEST category counts differ from manifest")
    for r in records:
        for s in r["gold_person"] + r["pred_all"]:
            require(isinstance(s["start"], int) and isinstance(s["end"], int)
                    and 0 <= s["start"] < s["end"] <= len(r["text"]), "Invalid final offsets")
            if "value" in s:
                require(s["value"] == r["text"][s["start"]:s["end"]], "Span value/offset mismatch")
    require(sum(len(person(r["gold_person"])) for r in records)
            == metrics["strict"]["tp"] + metrics["strict"]["fn"], "Final gold count mismatch")
    controls = [r for r in records if r.get("control", False)]
    k = metrics["k4"]
    require(len(controls) == k["control_total"], "Final control count mismatch")
    observed = Counter()
    for r in controls:
        p = bool(person(r["pred_all"]))
        other = any(s.get("entity_type", "PERSON") != "PERSON" for s in r["pred_all"])
        observed.update(person=int(p), total=int(bool(r["pred_all"])),
                        other_only=int(other and not p), both=int(p and other))
    require(all(observed[key] == k[key] for key in observed), "Final K4 audit mismatch")


def tokenizer_evidence(explicit: Path | None) -> str:
    """Read cached configuration JSON only, never load/download a tokenizer."""
    paths = []
    if explicit is not None:
        paths.append(explicit)
    else:
        roots = [Path.home() / ".cache/huggingface/hub"]
        for name in ("HF_HUB_CACHE", "HUGGINGFACE_HUB_CACHE"):
            if os.environ.get(name):
                roots.append(Path(os.environ[name]))
        for name in ("HF_HOME", "XDG_CACHE_HOME"):
            if os.environ.get(name):
                base = Path(os.environ[name])
                roots.append(base / ("hub" if name == "HF_HOME" else "huggingface/hub"))
        for root in roots:
            paths.extend(sorted(root.glob(
                "models--cahya--bert-base-indonesian-NER/snapshots/*/tokenizer_config.json")))
    evidence = []
    for path in dict.fromkeys(paths):
        config = load(path)
        if "do_lower_case" in config:
            evidence.append((path, config["do_lower_case"], digest(read_bytes(path))))
    if evidence:
        flags = {flag for _, flag, _ in evidence}
        return "\n".join([
            "Konfigurasi tokenizer cache diperiksa tanpa memuat model:",
            table(["Konfigurasi", "do_lower_case", "SHA-256"],
                  [(p.as_posix(), str(flag).lower(), sha) for p, flag, sha in evidence]),
            ("`do_lower_case=true`: tokenizer BERT menormalisasi huruf menjadi lowercase. "
             "Ini memverifikasi perilaku tokenizer, bukan sekadar menyimpulkan dari nama model."
             if flags == {True} else
             "Konfigurasi cache tidak seragam/menyatakan lowercase nonaktif; jangan mengasumsikan model uncased. "
             "Cache saja tidak membuktikan snapshot mana yang dipakai jika audit run tidak merekam revisinya."),
            "Snapshot cache belum tentu snapshot run apabila revisi model tidak dicatat dalam audit; "
            "hasil identik tetap merupakan observasi berpasangan, bukan bukti kausal independen.",
        ])
    return ("Konfigurasi tokenizer tidak tersedia pada cache yang ditemukan. Perilaku uncased "
            "hanya merupakan inferensi yang konsisten dengan hasil berpasangan identik, bukan verifikasi "
            "`do_lower_case`. Artefak environment saja tidak cukup menetapkan atribut tokenizer.")


def metric_table(named_metrics) -> str:
    rows = []
    for name, metrics in named_metrics:
        for mode in MODES:
            m = metrics[mode]
            cells = []
            for key in ("precision", "recall", "f1"):
                ci = m["bootstrap_95"][key]
                cells.append(f"{pct(m[key])} [{pct(ci['low'])}, {pct(ci['high'])}]")
            rows.append([name, mode, m["tp"], m["fp"], m["fn"], *cells])
    return table(["Set", "Metrik", "TP", "FP", "FN", "P [CI95]", "R [CI95]", "F1 [CI95]"], rows)


def ablation_table(data) -> str:
    baseline = data["steps"][0]
    previous_s, previous_i = baseline["synthetic"], data["baseline_indonlu"]
    rows = []
    for row in data["steps"]:
        s, i = row["synthetic"], row["indonlu"]
        accepted = guard(i, data["baseline_indonlu"]) and guard(i, previous_i)
        require(accepted == row["accepted"], "Saved DEV acceptance inconsistent with guard")
        for name, value, initial, previous in (
                ("SYNTH-DEV", s, baseline["synthetic"], previous_s),
                ("IndoNLU DEV", i, data["baseline_indonlu"], previous_i)):
            rows.append([row["step"], name, pct(value["strict"]["f1"]),
                         delta(value["strict"]["f1"], previous["strict"]["f1"]),
                         delta(value["strict"]["f1"], initial["strict"]["f1"]),
                         pct(value["partial"]["f1"]),
                         delta(value["partial"]["f1"], previous["partial"]["f1"]),
                         delta(value["partial"]["f1"], initial["partial"]["f1"]), yes(accepted)])
        if accepted:
            previous_s, previous_i = s, i
    return table(["Langkah", "Set", "Strict F1", "Δ ink. pp", "Δ kum. pp",
                  "Partial F1", "Δ ink. pp", "Δ kum. pp", "Lolos guard Indo"], rows)


def maximum_overlap_count(gold, predictions) -> int:
    """Posthoc subgroup tally only: augmenting paths, not greedy overlaps."""
    owners = {}

    def augment(index, seen):
        for j, prediction in enumerate(predictions):
            if j in seen or not overlap(gold[index], prediction):
                continue
            seen.add(j)
            if j not in owners or augment(owners[j], seen):
                owners[j] = index
                return True
        return False

    return sum(augment(i, set()) for i in range(len(gold)))


def count_scores(tp, fp, fn) -> dict:
    return dict(precision=tp / (tp + fp) if tp + fp else 0.0,
                recall=tp / (tp + fn) if tp + fn else 0.0,
                f1=2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else 0.0)


def test_posthoc(records, metrics, manifest) -> str:
    """Describe fixed saved TEST outputs; no evaluate(), bootstrap, or tuning."""
    groups = defaultdict(list)
    for record in records:
        groups[record["category"]].append(record)
    rows, totals = [], Counter()
    for category in manifest["category_counts"]:
        group = groups[category]
        gold_count = pred_count = exact = partial = 0
        for record in group:
            gold, pred = person(record["gold_person"]), person(record["pred_all"])
            gold_count += len(gold)
            pred_count += len(pred)
            g = Counter((s["start"], s["end"]) for s in gold)
            p = Counter((s["start"], s["end"]) for s in pred)
            exact += sum((g & p).values())
            partial += maximum_overlap_count(gold, pred)
        values = {}
        for mode, tp in (("strict", exact), ("partial", partial)):
            fp, fn = pred_count - tp, gold_count - tp
            values[mode] = (f"{tp}/{fp}/{fn}", prf(count_scores(tp, fp, fn)))
            for key, value in (("tp", tp), ("fp", fp), ("fn", fn)):
                totals[mode, key] += value
        rows.append([category, len(group), gold_count, pred_count,
                     *values["strict"], *values["partial"]])
    for (mode, key), value in totals.items():
        require(value == metrics[mode][key], f"TEST category {mode}/{key} does not reconcile")
    sections = [
        "### TEST per kategori — agregasi posthoc prediksi final\n",
        "Tabel ini hanya mengelompokkan output final yang sudah dibekukan; tidak ada inference, "
        "pemanggilan ulang evaluator final, bootstrap baru, pemilihan konfigurasi, atau tuning TEST. "
        "Strict memakai exact offsets; partial memakai augmenting paths untuk maximum-cardinality "
        "overlap satu-ke-satu. Jumlah TP/FP/FN antar kategori diverifikasi sama dengan metrik "
        "agregat tersimpan. CI95 hanya tersedia pada tabel agregat di atas, bukan diestimasi ulang "
        "untuk subkelompok ini. `control` tidak memiliki gold; R/F1 nol mengikuti konvensi penyebut "
        "nol, bukan bukti recall pada tugas PERSON.\n",
        table(["Kategori TEST", "Prompt", "Gold", "Pred PERSON", "Strict TP/FP/FN",
               "Strict P/R/F1", "Partial TP/FP/FN", "Partial P/R/F1"], rows),
        "### K4 TEST: kategori penyebab teramati (posthoc, bukan aturan)\n",
        "Penyebab di sini adalah **asosiasi deskriptif** subtipe/template dan tipe span yang "
        "tersimpan, bukan pembuktian kausal dengan ablation baru. False positive pada konteks "
        "metalinguistik menunjukkan penggunaan kata umum yang dilabeli PERSON; konteks tersebut "
        "tidak otomatis tercakup oleh pola governed lexical final yang sempit. Tidak memakai nama "
        "kontrol sebagai blacklist dan **tidak memperluas aturan setelah melihat TEST**.\n",
    ]
    controls = [r for r in records if r.get("control", False)]
    affected = [r for r in controls if r["pred_all"]]
    require(len(affected) == metrics["k4"]["total"], "Posthoc K4 total mismatch")
    subtype_rows = []
    for subtype in manifest["control_counts"]:
        group = [r for r in controls if r["control_subtype"] == subtype]
        require(len(group) == manifest["control_counts"][subtype], "Control subtype denominator mismatch")
        affected_group = [r for r in group if r["pred_all"]]
        p = sum(bool(person(r["pred_all"])) for r in group)
        both = sum(bool(person(r["pred_all"])) and any(
            s.get("entity_type", "PERSON") != "PERSON" for s in r["pred_all"]) for r in group)
        other = len(affected_group) - p
        cause = {"common_word": "Kata umum dalam konteks metalinguistik dilabeli PERSON",
                 "non_person_entity": "Kontrol entitas non-PERSON",
                 "safe_generic": "Kontrol generik aman"}.get(subtype, subtype)
        subtype_rows.append([subtype, cause, len(group), p, len(affected_group), other, both,
                             sum(len(person(r["pred_all"])) for r in group),
                             pct(len(affected_group) / len(group)) if group else "0.00%"])
    sections.append(table(["Subtipe", "Kategori deskriptif", "Kontrol", "PERSON", "Total",
                           "Other-only", "Both", "Span PERSON", "Total rate dalam subtipe"], subtype_rows))
    sections.append(table(["Casing kontrol TEST", "Kontrol", "Terkena K4", "Rate"], [
        [case, len(group), sum(bool(r["pred_all"]) for r in group),
         pct(sum(bool(r["pred_all"]) for r in group) / len(group)) if group else "0.00%"]
        for case in sorted({r["case"] for r in controls})
        for group in [[r for r in controls if r["case"] == case]]]))
    sections.append(f"K4 total: **{len(affected)}/{len(controls)} prompt**, dengan "
                    f"**{sum(len(person(r['pred_all'])) for r in affected)} span PERSON**. "
                    "Satu prompt dengan dua span tetap satu kasus K4. Perbedaan casing di sini "
                    "bukan intervensi paired: isi/nama sampel berbeda. Seluruh kasus K4 final berikut "
                    "ditampilkan agar penyebab deskriptif dapat diaudit tanpa merancang aturan baru.\n")
    sections.append(table(["ID", "Subtipe", "Template", "Teks", "Prediksi final"], [
        [r["id"], r["control_subtype"], r["template_id"], r["text"],
         json.dumps(r["pred_all"], ensure_ascii=False)]
        for r in sorted(affected, key=lambda r: id_key(r["id"]))]))
    return "\n\n".join(sections)


def render(data, rejected, frozen, manifest, marker, dev, test,
           error_sets, tokenizer, diagnosis, posthoc) -> str:
    sections = ["# Laporan revisi deteksi PERSON sintetis\n",
        "## Ringkasan dan batas eksperimen\n",
        "Laporan ini dirender dari metrik/prediksi tersimpan, tanpa inference, tuning, perubahan backend, "
        "atau pemanggilan ulang evaluator final. Pemilihan konfigurasi hanya memakai DEV. "
        "SYNTH-TEST adalah held-out sintetis; **bukan IndoNLU TEST**. Kategori kesalahan dan nama "
        "di tabel hanya digunakan untuk diagnosis retrospektif, bukan sebagai input aturan.\n",
        f"Konfigurasi final: `{json.dumps(frozen['config'], sort_keys=True)}`. "
        f"Kriteria pemilihan tersimpan: {frozen['selection']}.\n",
        table(["Set final live", "Strict F1", "Partial recall", "Partial F1", "K4 total", "Target"],
              [(name, pct(m["strict"]["f1"]), pct(m["partial"]["recall"]),
                pct(m["partial"]["f1"]), pct(m["k4"]["total_rate"]), targets(m))
               for name, m in (("SYNTH-DEV", dev), ("SYNTH-TEST", test))]),
        "Target proyek adalah partial recall ≥85% **dan** K4 total ≤5%. Status di atas "
        "dilaporkan apa adanya: perbaikan F1 tidak boleh dianggap mencapai target yang masih gagal.\n",
        "## Definisi metrik dan ketidakpastian\n",
        "- Offset adalah indeks karakter Unicode Python `[start,end)`, bukan byte/subword. "
        "Detection metrics hanya untuk PERSON. P=TP/(TP+FP), R=TP/(TP+FN), F1=2TP/(2TP+FP+FN); "
        "penyebut nol menghasilkan nol.\n"
        "- **Strict**: one-to-one exact character offsets, maximum cardinality; duplikat tetap entitas terpisah.\n"
        "- **Partial**: maximum-cardinality bipartite matching one-to-one dengan overlap offset positif. "
        "Bukan greedy matching, bukan kecocokan string di lokasi lain, dan **bukan fallback substring "
        "`common.py` lama**. Skor lama yang dihitung dengan definisi berbeda tidak dipertukarkan.\n"
        "- **token_entity**: pencocokan entitas one-to-one jika himpunan indeks token yang diiris "
        "masing-masing span sama persis dan tidak kosong. Ini bukan sekadar berbagi satu token.\n"
        "- **token**: micro token membership, union indeks token PERSON gold vs prediksi; "
        "irisan=TP, pred−gold=FP, gold−pred=FN. Bukan metrik entitas. Offset token tersimpan dipakai "
        "bila tersedia; jika tidak, tokenisasi regex Unicode `\\w+|[^\\w\\s]`, tanpa token whitespace.\n"
        "- **Bootstrap CI95**: 1000 resampling prompt utuh dengan replacement, seed 42, "
        "percentile 2.5/97.5 (interpolasi linear). TP/FP/FN micro dihitung ulang per replika, "
        "bukan sampling entitas/token. Semua P/R/F1 strict, partial, token_entity, token serta leakage "
        "memakai CI tersimpan dari `person_metrics.evaluate`; writer tidak menghitung ulang evaluator. "
        "CI marginal bukan uji signifikansi berpasangan atas selisih konfigurasi.\n"
        "- **Fragment leakage**: suatu gold bocor bila setidaknya satu token leksikal gold berisi "
        "≥3 huruf Unicode dan ada karakter token itu tidak tertutup **union pred_all**. Token tertutup "
        "sebagian tetap bocor. Penyebut **seluruh gold PERSON**, termasuk gold tanpa token eligible "
        "(yang tidak bisa bocor). `person_only` memakai union PERSON saja dan dilaporkan terpisah.\n"
        "- **K4** per prompt kontrol: person mencakup PERSON-only dan both; total mencakup "
        "semua pred_all; other_only tanpa PERSON; both memuat PERSON dan tipe lain. "
        "`person − both + other_only + both = total`; bukan jumlah span atau tebakan dari masked_text.\n",
        "## DEV: ablation incremental dan cumulative\n",
        "Semua Δ dalam percentage points (pp). Δ incremental dibanding konfigurasi **terakhir diterima**, "
        "Δ cumulative terhadap baseline replay pada tabel, bukan baseline API historis yang membulatkan skor. "
        "Guard berlaku pada IndoNLU DEV: penurunan strict F1 ≤1 pp dan partial F1 ≤0.5 pp, "
        "baik terhadap baseline **maupun** langkah terakhir diterima. Tidak ada batas guard "
        "Indo yang diam-diam diterapkan sebagai jaminan pada SYNTH.\n",
        ablation_table(data),
        "### Baseline historis vs baseline replay\n",
        metric_table([("SYNTH historis (skor tersimpan)", data["baseline_historical"]),
                      ("SYNTH replay baseline", data["steps"][0]["synthetic"]),
                      ("IndoNLU DEV baseline", data["baseline_indonlu"])]),
        "Replay memakai raw tanpa pembulatan sedangkan prediksi historis menyimpan skor post yang "
        "dibulatkan. Jangan menyebut kedua baseline identik tanpa memeriksa angkanya.\n",
        "### Eksperimen broad lexical yang ditolak\n",
        "Aturan broad yang mengenali `kata NAME` tanpa governing metalinguistic context ditolak: "
        "frasa jurnalistik seperti **`kata NAME`** berarti atribusi ujaran orang, bukan pembahasan kata. "
        "Menyaringnya menghilangkan PERSON sah dan melanggar guard IndoNLU DEV. "
        "Eksperimen tersimpan di [rejected_broad_lexical_experiment.json]"
        "(../eval/ner_diagnosis/artifacts/person_revision/rejected_broad_lexical_experiment.json).\n",
        ablation_table(rejected),
        "Aturan lexical final hanya mengecualikan span term yang **secara gramatikal governed**: "
        "`arti/makna/sinonim/antonim/definisi/ejaan [dari] [kata] TERM`, `dengan kata TERM`, "
        "`termasuk kata baku`, `TERM termasuk kata baku`, atau `TERM penting/digunakan dalam bahasa`. "
        "Pengecualian hanya di dalam captured term, bukan seluruh kalimat. Tidak ada daftar nama kontrol "
        "atau whitelist nama orang/perusahaan. Nama lain di kalimat tetap dilindungi. "
        "Revisi lain menghapus trimming trailing COMMON_WORDS, membatasi marker organisasi "
        "ke `pt/cv/tbk/inc`, dan menggabungkan PERSON yang dipisahkan tepat satu spasi dengan "
        "batas tanda baca/konjungsi; kedua span harus lolos threshold sendiri-sendiri.\n",
        "## Aggregation dan alignment\n",
    ]
    agg_rows = []
    for row in data["aggregation"]:
        for name, key in (("SYNTH-DEV", "synthetic"), ("IndoNLU DEV", "indonlu")):
            agg_rows.append([row["strategy"], name, prf(row[key]["strict"]),
                             prf(row[key]["partial"]),
                             row["raw_split_names"] if key == "synthetic" else "—",
                             row["post_split_names"] if key == "synthetic" else "—", yes(row["eligible"])])
    sections.extend([
        table(["Strategi", "Set", "Strict P/R/F1", "Partial P/R/F1", "raw_split", "post_split",
               "Eligible Indo"], agg_rows),
        "`raw_split`/`post_split` menghitung gold yang diiris ≥2 span PERSON terpisah tanpa "
        "span yang meliputi gold penuh; bukan jumlah semua subword tokenizer. "
        "Pada artefak DEV, **max: 4 vs simple: 30 raw split**: konsisten dengan lebih sedikit "
        "fragmentasi akibat agregasi subword, bukan bukti bahwa seluruh error batas selesai. "
        "Split post bisa nol karena merge sementara nama masih terlewat atau batasnya salah. "
        "Warning strict alignment dari pipeline perlu dibaca sebagai peringatan pemetaan token/karakter: "
        "skor strict sensitif terhadap offset gelar, tanda baca, dan BIO. Writer tidak menjalankan pipeline "
        "dan tidak menghitung/mengarang jumlah warning. Partial dan token metrics tidak menggantikan "
        "kebutuhan strict alignment yang benar.\n",
        "## Kurva threshold DEV (0.40–0.85, langkah 0.05)\n",
    ])
    require([r["threshold"] for r in data["sweep"]] == [k / 100 for k in range(40, 86, 5)],
            "Threshold sweep incomplete")
    rows = []
    for row in data["sweep"]:
        s, i = row["synthetic"], row["indonlu"]
        rows.append([f"{row['threshold']:.2f}", prf(s["strict"]), prf(s["partial"]),
                     f"{s['k4']['person']}/{s['k4']['control_total']}", pct(s["k4"]["total_rate"]),
                     prf(i["strict"]), prf(i["partial"]), yes(row["eligible"]), targets(s)])
    sections.extend([
        table(["Threshold", "SYNTH strict P/R/F1", "SYNTH partial P/R/F1", "K4 person", "K4 total",
               "Indo strict P/R/F1", "Indo partial P/R/F1", "Eligible Indo", "Target SYNTH"], rows),
        "Kurva ini hanya DEV, bukan TEST. Eligibility bukan berarti memenuhi kedua target. "
        "Seleksi mendahulukan kandidat eligible yang mencapai kedua target; bila tidak ada, "
        "maksimalkan partial F1 lalu strict F1 sesuai kriteria tersimpan, tanpa memoles kegagalan.\n",
        "## Casing: perbandingan paired dan observasional\n",
        tokenizer,
    ])
    paired = data.get("paired_case")
    if paired:
        sections.append(metric_table([(f"Paired DEV {name}", m) for name, m in paired.items()]))
        identical = all(paired["normal"][mode][key] == paired["lowercase"][mode][key]
                        for mode in MODES for key in ("tp", "fp", "fn", "precision", "recall", "f1"))
        sections.append(f"Skor/count keempat metrik paired identik: **{yes(identical)}**. "
                        "Paired mengubah casing saja pada prompt normal nonkontrol yang sama; "
                        "offset tetap karena panjang teks dipastikan sama. Identik pada metrik agregat "
                        "tidak otomatis membuktikan setiap prediksi individual identik.\n")
    else:
        sections.append("Artefak paired tidak tersedia; tidak mengarang hasil paired.\n")
    sections.extend([
        table(["Casing DEV asli (bukan paired)", "Strict P/R/F1", "Partial P/R/F1"],
              [(name, prf(m["strict"]), prf(m["partial"])) for name, m in data["by_case"].items()]),
        "Kelompok casing asli berisi prompt/nama berbeda, sehingga selisih antarkelompok "
        "tidak boleh diatribusikan hanya ke kapitalisasi.\n",
        "## Metrik final dan CI95\n",
        metric_table([("SYNTH-DEV live API", dev), ("SYNTH-TEST live API", test),
                      ("SYNTH-DEV final replay (bukan live timing)", data["final_synthetic"]),
                      ("IndoNLU DEV final replay", data["final_indonlu"])]),
        posthoc,
        "### Leakage dan K4 final\n",
    ])
    rows = []
    for name, m in (("SYNTH-DEV", dev), ("SYNTH-TEST", test), ("IndoNLU DEV", data["final_indonlu"])):
        for key in ("fragment_leakage", "fragment_leakage_person_only"):
            r = m[key]
            rows.append([name, key, f"{r['leaked']}/{r['total']}", pct(r["rate"]),
                         f"[{pct(r['bootstrap_95']['low'])}, {pct(r['bootstrap_95']['high'])}]"])
    sections.append(table(["Set", "Coverage", "Bocor/semua gold", "Rate", "CI95"], rows))
    sections.append(table(["Set", "Kontrol", "PERSON (incl both)", "Total", "Other-only", "Both",
                           "PERSON rate", "Total rate"],
                          [(name, m["k4"]["control_total"], m["k4"]["person"], m["k4"]["total"],
                            m["k4"]["other_only"], m["k4"]["both"], pct(m["k4"]["person_rate"]),
                            pct(m["k4"]["total_rate"])) for name, m in (("DEV", dev), ("TEST", test))]))
    sections.extend([
        "### Latensi API live, warmup dikecualikan\n",
        table(["Sumber", "Median ms", "p95 ms", "Environment/audit"],
              [(name, f"{m['timing']['median_ms']:.3f}", f"{m['timing']['p95_ms']:.3f}",
                json.dumps(m["audit"], ensure_ascii=False, sort_keys=True))
               for name, m in (("DEV live", dev), ("TEST live", test))]),
        f"Latensi historis cache: median {data['baseline_historical']['timing']['median_ms']:.3f} ms, "
        f"p95 {data['baseline_historical']['timing']['p95_ms']:.3f} ms. "
        "Angka historis **bukan controlled speed comparison** terhadap live: jumlah thread "
        "dan kondisi runtime berbeda/tidak direkam seragam. Tidak menghitung klaim speedup. "
        "`postprocess_ms` replay dan timing analyzer-only tidak disamakan dengan end-to-end. "
        "Live mengukur pemanggilan fungsi API `sanitize_prompt` (model, semua recognizer, "
        "postprocess, anonymizer, response), **bukan HTTP/network latency**. Satu warmup terpisah "
        "dilakukan sebelum loop dan tidak masuk statistik; audit `warmup_included=false` diperiksa.\n",
        "## Integritas holdout, ID, template, dan seed\n",
        "Sumber held-out `synth_test_frozen.jsonl` tidak dibuka oleh writer, bahkan untuk hashing. "
        "Hash sumber dibaca dari manifest dan dicocokkan dengan audit final. "
        "[Manifest lengkap](../eval/ner_diagnosis/artifacts/synth_test_manifest.json) memuat "
        "seluruh 500 `ids`, `template_ids`, `record_templates` (mapping ID→template), "
        "sampling pools, definisi template, dan pemeriksaan disjointness. Tidak perlu memadatkan "
        "500 ID ke tabel yang sulit diaudit.\n",
        table(["Atribut", "Nilai"], [
            ("Seed DEV historis", "42 (synthetic_person_metrics.json)"),
            ("Seed SYNTH-TEST", manifest["seed"]), ("Seed bootstrap", 42),
            ("Prompt TEST", manifest["rows"]), ("Jumlah template TEST", len(manifest["template_definitions"])),
            ("SHA-256 input TEST (manifest)", manifest["sha256"]),
            ("SHA-256 manifest", digest(read_bytes(ART / "synth_test_manifest.json"))),
            ("Generator SHA-256", manifest["generator_sha256"]),
            ("Generator lama SHA-256", manifest["old_generator_sha256"]),
            ("Faker versi/locale", f"{manifest['faker_version']} / {manifest['faker_locale']}"),
            ("Kategori", json.dumps(manifest["category_counts"], sort_keys=True)),
            ("Subtipe kontrol", json.dumps(manifest["control_counts"], sort_keys=True)),
            ("Sampling terealisasi", json.dumps(manifest["realized_sampling_counts"], sort_keys=True)),
            ("Pemeriksaan pembekuan", json.dumps(manifest["checks"], sort_keys=True)),
        ]),
        "Flag `evaluation_run=false` pada manifest merupakan keadaan **saat pembekuan**, "
        "bukan penyangkalan terhadap run final yang kemudian selesai.\n",
        "Marker integritas once-only: `synth_test_run_started.json` dibuat eksklusif sebelum "
        "held-out dibuka oleh evaluator; `synth_test_run_completed.json` menyatakan selesai. "
        "Writer memverifikasi status/count, hash config, hash prediksi/metrik, audit satu inference pass, "
        "hash manifest dan DEV, ID final, serta warmup. Marker melindungi entrypoint evaluator resmi; "
        "bukan bukti kriptografis bahwa tidak pernah ada eksekusi di luar prosedur tersebut.\n",
        "```json\n" + json.dumps(marker, ensure_ascii=False, indent=2) + "\n```",
        "### Source hashes yang dibekukan sebelum run final\n",
        table(["Source", "SHA-256 frozen"], sorted(frozen["source_hashes"].items())),
        "Source hashes di atas merupakan provenance run pada final_config, bukan klaim bahwa "
        "writer telah mengeksekusi atau mengubah source tersebut.\n",
        "### Definisi semua template TEST (tanpa teks instansiasi held-out)\n",
        table(["Template ID", "Definisi"], sorted(manifest["template_definitions"].items())),
        "## Audit error strict final live\n",
        "FP/FN berasal dari exact one-to-one offsets, bukan field `strict_fp_items`/`pred_person` "
        "historis yang mungkin terbawa di record replay. Hanya `gold_person` dan **pred_all final live** "
        "dipakai. Satu boundary mismatch dapat menghasilkan satu FP dan satu FN. "
        "`split` berarti ≥2 bagian terpisah mengiris gold tanpa prediksi penuh; `overlap_boundary` "
        "berarti overlap tetapi tidak cocok exact (termasuk duplikat exact yang kehabisan pasangan); "
        "`unmatched` FN tidak memiliki overlap PERSON; `spurious_control` dan "
        "`spurious_noncontrol` membedakan FP kontrol dan nonkontrol tanpa overlap. "
        "Kategori hanya diagnosis berbasis offset, bukan klaim sebab model/trimming tanpa bukti raw. "
        "Urutan: frekuensi kategori menurun, tie nama kategori alfabetis, lalu ID dan offset menaik. "
        "CSV berisi **semua** error; masing-masing tabel menampilkan maksimal 30, tanpa contoh rekaan.\n",
    ])
    for split in ("dev", "test"):
        for kind in ("fp", "fn"):
            rows = error_sets[split][kind]
            counts = Counter(r["error_category"] for r in rows)
            sections.extend([
                f"### {split.upper()} {kind.upper()} — {len(rows)} aktual, {min(30, len(rows))} ditampilkan\n",
                ("Jumlah kurang dari 30; semua kasus aktual ditampilkan.\n" if len(rows) < 30 else ""),
                table(["Kategori", "Jumlah"], sorted(counts.items(), key=lambda x: (-x[1], x[0]))),
                f"[CSV lengkap {split}_{kind}.csv](../eval/ner_diagnosis/artifacts/person_revision/{split}_{kind}.csv)",
                table(["ID", "Offset", "Span error", "Kategori", "Skor", "Overlap counterpart", "Teks prompt"],
                      [(r["id"], f"[{r['start']},{r['end']})", r["value"], r["error_category"],
                        r["score"], r["overlapping_counterparts"], r["text"]) for r in rows[:30]]),
            ])
    sections.extend([
        "## Reproduksi tanpa menjalankan ulang evaluasi final\n",
        "Dari root proyek, setelah seluruh artefak final tersedia:\n",
        "```text\n.venv/Scripts/python.exe eval/ner_diagnosis/write_person_revision_report.py\n```",
        "Opsional `--tokenizer-config PATH` menunjuk `tokenizer_config.json` cache untuk mencatat "
        "`do_lower_case`; tidak mengunduh atau memuat model. Writer hanya menulis laporan ini dan "
        "`eval/ner_diagnosis/artifacts/person_revision/{dev,test}_{fp,fn}.csv`. "
        "Tidak menjalankan `person_final_evaluation.py` lagi. Perintah/provenance tahap sebelumnya "
        "(dokumentasi saja, **jangan rerun setelah freeze/TEST**):\n",
        "```text\n"
        ".venv/Scripts/python.exe eval/ner_diagnosis/diagnose_synth_dev.py\n"
        ".venv/Scripts/python.exe eval/ner_diagnosis/person_dev_experiments.py\n"
        ".venv/Scripts/python.exe eval/ner_diagnosis/person_final_evaluation.py freeze\n"
        ".venv/Scripts/python.exe eval/ner_diagnosis/person_final_evaluation.py latency-dev\n"
        ".venv/Scripts/python.exe eval/ner_diagnosis/person_final_evaluation.py test\n```",
        "Tidak ada perintah IndoNLU TEST. Nama sumber historis "
        "`eval/ner_diagnosis/data/nerp_test_preprocess.txt` tidak berarti eksperimen menggunakan "
        "IndoNLU TEST: loader memakai hanya `dev_ids` tersimpan pada "
        "`eval/ner_diagnosis/artifacts/split_dev_test.json`, dicocokkan dengan "
        "`dev_predictions_cahya_bert_simple.jsonl`. Writer tidak membuka korpus tersebut. "
        "Backend diff/patch dihasilkan terpisah oleh proses induk, bukan oleh writer.\n",
        "### Provenance input laporan\n",
        table(["Input", "SHA-256"], [(p.relative_to(ROOT).as_posix() if p.is_relative_to(ROOT)
                                               else p.as_posix(), sha)
                                              for p, sha in sorted(INPUT_HASHES.items(), key=lambda x: str(x[0]))]),
        "## Diagnosis DEV asli — konten lengkap\n",
        "Bagian berikut menyertakan **seluruh** `reports/synthetic_person_diagnosis.md`, "
        "termasuk 25 contoh trailing, 25 split, 11 kontrol, kebijakan gold, dan batas buktinya. "
        "Angka di dalam diagnosis adalah baseline historis, bukan metrik final di atas. "
        "Keterangan tidak mengakses TEST pada dokumen itu berlaku pada pekerjaan diagnosis aslinya.\n",
        diagnosis,
    ])
    return "\n\n".join(sections).rstrip() + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tokenizer-config", type=Path, help="Cached tokenizer_config.json; read JSON only")
    args = parser.parse_args()
    completion = OUT / "synth_test_run_completed.json"
    # This is intentionally before any TEST predictions/metrics are read or hashed.
    if not completion.is_file():
        print("Menunggu synth_test_run_completed.json; tidak membaca prediksi TEST atau menulis output.",
              file=sys.stderr)
        return 2
    marker = load(completion)
    require(marker["status"] == "completed" and marker["count"] == 500, "Incomplete TEST marker")
    required = [OUT / name for name in (
        "synth_test_run_started.json", "synth_dev_live_predictions.jsonl", "synth_dev_live_metrics.json",
        "synth_test_predictions.jsonl", "synth_test_metrics.json", "dev_experiments.json",
        "rejected_broad_lexical_experiment.json", "final_config.json")]
    require(all(p.is_file() for p in required), "Final artifacts incomplete; no outputs written")
    frozen = load(OUT / "final_config.json")
    check_hash(OUT / "final_config.json", marker["final_config_sha256"])
    check_hash(OUT / "synth_test_metrics.json", marker["metrics_sha256"])
    check_hash(OUT / "synth_test_predictions.jsonl", marker["prediction_sha256"])
    started = load(OUT / "synth_test_run_started.json")
    require(started["status"] == "started", "Invalid start marker")
    require(started["final_config_sha256"] == marker["final_config_sha256"], "Run config mismatch")
    require(started["started_unix"] <= marker["completed_unix"], "Invalid marker chronology")
    manifest = load(ART / "synth_test_manifest.json")
    require(manifest["rows"] == 500 and len(manifest["ids"]) == 500, "Invalid TEST manifest")
    require(started["test_sha256"] == frozen["synth_test_sha256"] == manifest["sha256"],
            "Frozen TEST hash mismatch")
    check_hash(ART / "synth_test_manifest.json", frozen["test_manifest_sha256"])
    check_hash(OUT / "dev_experiments.json", frozen["dev_results_sha256"])
    data = load(OUT / "dev_experiments.json")
    rejected = load(OUT / "rejected_broad_lexical_experiment.json")
    require(data["final_config"] == frozen["config"], "DEV/frozen config mismatch")
    dev, test = (load(OUT / name) for name in ("synth_dev_live_metrics.json", "synth_test_metrics.json"))
    for name, metrics, input_hash in (("synth_dev_live", dev, data["hashes"]["synth_dev"]),
                                      ("synth_test", test, manifest["sha256"])):
        validate_metrics(metrics)
        audit = metrics["audit"]
        require(audit["final_config_sha256"] == marker["final_config_sha256"], "Final audit config mismatch")
        require(audit["input_sha256"] == input_hash, "Final audit input hash mismatch")
        require(audit["inference_passes"] == 1 and audit["warmup_included"] is False,
                "Expected single pass and excluded warmup")
        check_hash(OUT / f"{name}_predictions.jsonl", audit["prediction_sha256"])
    # Safe now: the completed marker and saved prediction hashes have been checked.
    dev_records = jsonl(OUT / "synth_dev_live_predictions.jsonl")
    test_records = jsonl(OUT / "synth_test_predictions.jsonl")
    validate_records(dev_records, dev)
    validate_records(test_records, test, manifest)
    error_sets = {"dev": errors(dev_records, dev), "test": errors(test_records, test)}
    tokenizer = tokenizer_evidence(args.tokenizer_config)
    diagnosis = read_bytes(DIAGNOSIS).decode("utf-8").replace("\r\n", "\n")
    historical = load(ART / "synthetic_person_metrics.json")
    require(historical["seed"] == 42, "Historical DEV seed changed")
    posthoc = test_posthoc(test_records, test, manifest)
    content = render(data, rejected, frozen, manifest, marker, dev, test,
                     error_sets, tokenizer, diagnosis, posthoc)
    # Catch concurrent evaluator writes before touching any allowed output.
    for path, expected in INPUT_HASHES.items():
        require(digest(path.read_bytes()) == expected, f"Input changed: {path.name}")
    for split in ("dev", "test"):
        for kind in ("fp", "fn"):
            (OUT / f"{split}_{kind}.csv").write_text(
                csv_text(error_sets[split][kind]), encoding="utf-8", newline="\n")
    REPORT.write_text(content, encoding="utf-8", newline="\n")
    print("Laporan dan empat CSV error ditulis; tidak ada inference/evaluasi ulang.")
    print(f"DEV: {len(error_sets['dev']['fp'])} FP, {len(error_sets['dev']['fn'])} FN; "
          f"TEST: {len(error_sets['test']['fp'])} FP, {len(error_sets['test']['fn'])} FN")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"Laporan tidak dibuat: {exc}", file=sys.stderr)
        raise SystemExit(2)
