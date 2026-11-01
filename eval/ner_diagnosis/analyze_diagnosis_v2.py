"""Diagnosis v2: descriptive analysis of SYNTH-TEST (first test set) and SYNTH-DEV.

Reads only saved artifacts (frozen prompts, saved final predictions, raw scores
from collect_raw_diagnosis_v2.py). No model call, no backend import, no
threshold/rule selection. SYNTH-TEST-2 and IndoNLU TEST are never opened. The
first SYNTH-TEST is read for diagnosis only; because its errors are now known it
must not be used to tune anything.

Run from project root:
    .venv/Scripts/python.exe eval/ner_diagnosis/analyze_diagnosis_v2.py
"""
from __future__ import annotations

import ast
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
import re
import statistics
import string
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
ART = ROOT / "eval/ner_diagnosis/artifacts"
REV = ART / "person_revision"
OUT = ART / "diagnosis_v2"
SECTIONS = OUT / "sections"

from person_metrics import _WORD_PUNCT, _leaked, evaluate, match_entities  # noqa: E402

FROZEN = json.loads((REV / "final_config.json").read_text(encoding="utf-8"))
THR = FROZEN["config"]["threshold"]
PREPOSITIONS = {"kepada", "untuk", "bagi", "oleh", "dari", "ke", "sama", "buat", "di",
                "pada", "dengan", "antara", "tentang", "bersama", "soal"}
POSSESSIVE = {"milik", "punya"}


# ------------------------------------------------------------------ helpers
def read_jsonl(path):
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def md(headers, rows):
    esc = lambda v: str(v).replace("|", "\\|").replace("\n", " ")
    lines = ["| " + " | ".join(map(esc, headers)) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    lines += ["| " + " | ".join(map(esc, r)) + " |" for r in rows]
    return "\n".join(lines)


def wilson(k, n, z=1.96):
    if n == 0:
        return "—"
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return f"{100 * p:.1f}% [{100 * max(0, c - h):.1f}, {100 * min(1, c + h):.1f}]"


def pct(k, n):
    return f"{100 * k / n:.1f}%" if n else "—"


def overlap(a, b):
    return max(a["start"], b["start"]) < min(a["end"], b["end"])


def covered_by_union(spans, start, end):
    merged = []
    for s, e in sorted((x["start"], x["end"]) for x in spans):
        if merged and s <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(e, merged[-1][1]))
        else:
            merged.append((s, e))
    return any(l <= start and end <= r for l, r in merged)


def clip(text, n=95):
    text = text.replace("\n", " ")
    return text if len(text) <= n else text[: n - 1] + "…"


# ------------------------------------------------------------------ templates
def dev_templates():
    tree = ast.parse((ROOT / "eval/ner_diagnosis/synthetic_person_eval.py").read_text(encoding="utf-8"))
    out = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            n = node.targets[0].id
            if n in {"FORMAL_TEMPLATES", "COLLOQUIAL_TEMPLATES", "MIXED_TEMPLATES",
                     "GENERIC_CONTROL_TEMPLATES", "ENTITY_CONTROL_TEMPLATES",
                     "COMMON_CONTROL_TEMPLATES"}:
                out[n] = ast.literal_eval(node.value)
    return out


def template_regex(t):
    parts = []
    for lit, field, _, _ in string.Formatter().parse(t):
        parts.append(re.escape(lit))
        if field is None:
            continue
        if field == "title":
            parts.append(r"(?:(?:Bapak|Ibu|Pak|Bu|Dr\.|Prof\.|Sdr\.|H\.) )?")
        elif field == "extra":
            parts.append(r"(?: .*)?")
        else:
            parts.append(r"(.+?)")
    return re.compile("".join(parts), re.I | re.S)


def assign_dev_templates(prompts):
    groups = dev_templates()
    by_type = {"formal": groups["FORMAL_TEMPLATES"], "colloquial": groups["COLLOQUIAL_TEMPLATES"],
               "mixed": groups["MIXED_TEMPLATES"]}
    ctrl = {"safe_generic": groups["GENERIC_CONTROL_TEMPLATES"],
            "non_person_entity": groups["ENTITY_CONTROL_TEMPLATES"],
            "common_word": groups["COMMON_CONTROL_TEMPLATES"]}
    defs, ambiguous = {}, 0
    for p in prompts:
        if p["control"]:
            sub = p["control_subtype"]
            cands = [(f"dev_control_{sub}_{i:02d}", t) for i, t in enumerate(ctrl[sub], 1)]
        else:
            ty = p["template_type"]
            cands = [(f"dev_{ty}_{i:02d}", t) for i, t in enumerate(by_type[ty], 1)]
        hits = [(tid, t) for tid, t in cands if template_regex(t).fullmatch(p["text"])]
        if len(hits) > 1:
            ambiguous += 1
            hits.sort(key=lambda h: -len(re.sub(r"\{[^}]*\}", "", h[1])))
        assert hits, f"DEV template unmatched for id={p['id']}"
        p["template_id"] = hits[0][0]
        defs[hits[0][0]] = hits[0][1]
    return defs, ambiguous


def template_features(t):
    idx = t.index("{name}")
    before = t[:idx].replace("{title}", "")
    after = t[idx + len("{name}"):]
    words = before.split()
    left_tokens = len(words)
    prev = re.sub(r"[^\w]", "", words[-1]).lower() if words else ""
    comma = bool(words) and words[-1].endswith(",")
    if not words:
        pos = "sentence_initial"
    elif prev in POSSESSIVE:
        pos = "after_possessive(milik/punya)"
    elif prev in PREPOSITIONS:
        pos = "after_preposition"
    elif comma:
        pos = "after_comma"
    elif prev == "si":
        pos = "after_si"
    else:
        pos = "after_verb_or_noun"
    nxt = after[:1]
    if after.startswith("{extra}") and after[len("{extra}"):] == "":
        follow = "final"
    elif nxt in ".?!" and after[1:].replace("{extra}", "") == "":
        follow = "final"
    elif nxt == ",":
        follow = "comma"
    else:
        follow = "continues"
    bucket = "0" if left_tokens == 0 else "1-2" if left_tokens <= 2 else "3-5" if left_tokens <= 5 else "6+"
    return {"position": pos, "prev_word": prev or "∅", "follows": follow,
            "left_tokens": left_tokens, "left_bucket": bucket}


# ------------------------------------------------------------------ data
def load_set(name, prompt_path, final_path):
    prompts = read_jsonl(prompt_path)
    raw = {r["id"]: r for r in read_jsonl(OUT / f"raw_{name}.jsonl")}
    final = {r["id"]: r for r in read_jsonl(final_path)}
    recs = []
    for p in prompts:
        r = dict(p)
        r["final"] = final[p["id"]]["pred_all"]
        r["raw_presidio"] = raw[p["id"]]["raw_presidio"]
        r["hf_groups"] = raw[p["id"]]["hf_groups"]
        assert raw[p["id"]]["final"] == r["final"]
        recs.append(r)
    return recs


def control_subtype(rec):
    if "control_subtype" in rec:
        return rec["control_subtype"]
    m = re.match(r"synth_test_control_(safe_generic|non_person_entity|common_word)_", rec["template_id"])
    return m.group(1)


def person_pred(rec):
    return [p for p in rec["final"] if p["entity_type"] == "PERSON"]


# ------------------------------------------------------------------ 1a K4
def k4_section(name, recs):
    rows, cause = [], Counter()
    ctrl = [r for r in recs if r["control"]]
    sub_tot, sub_hit, case_tot, case_hit, tmpl_hit = Counter(), Counter(), Counter(), Counter(), Counter()
    prev_words = Counter()
    for r in ctrl:
        sub, case = control_subtype(r), r["case"]
        sub_tot[sub] += 1
        case_tot[case] += 1
        if not r["final"]:
            continue
        sub_hit[sub] += 1
        case_hit[case] += 1
        tmpl_hit[r["template_id"]] += 1
        types = {e["entity_type"] for e in r["final"]}
        cause["PERSON saja" if types == {"PERSON"} else "non-PERSON saja" if "PERSON" not in types else "PERSON + lain"] += 1
        ents = []
        for e in r["final"]:
            hf = [g for g in r["hf_groups"] if max(g["start"], e["start"]) < min(g["end"], e["end"])]
            hf_txt = ", ".join(f"{g['entity_group']}={g['score']:.2f}" for g in hf) or "—"
            ents.append(f"{e['entity_type']} “{r['text'][e['start']:e['end']]}” [{e['start']},{e['end']}) skor {e['score']:.4f}; model: {hf_txt}")
            before = r["text"][: e["start"]].split()
            prev_words[(before[-1].lower() if before else "∅")] += 1
        rows.append([r["id"], r["template_id"].replace("synth_test_control_", "").replace("dev_control_", ""),
                     r["case"], clip(r["text"], 70), "<br>".join(ents)])
    total_hit = sum(cause.values())
    summary = md(["Penyebab K4", "Prompt", "Persen dari kontrol"],
                 [[k, v, pct(v, len(ctrl))] for k, v in cause.items()] + [["**Total**", total_hit, pct(total_hit, len(ctrl))]])
    by_sub = md(["Subtipe kontrol", "Kontrol", "Berubah", "Rate"],
                [[s, sub_tot[s], sub_hit[s], pct(sub_hit[s], sub_tot[s])] for s in sub_tot])
    by_case = md(["Casing", "Kontrol", "Berubah", "Rate"],
                 [[c, case_tot[c], case_hit[c], pct(case_hit[c], case_tot[c])] for c in sorted(case_tot)])
    by_tmpl = md(["Templat kontrol", "Prompt berubah"], [[t, n] for t, n in tmpl_hit.most_common()])
    prev = md(["Kata tepat sebelum pemicu", "Jumlah"], [[w, n] for w, n in prev_words.most_common()])
    detail = md(["ID", "Subtipe/templat", "Casing", "Teks", "Entitas pemicu: TIPE, nilai, offset, skor; label mentah model"], rows)
    return {"cause": dict(cause), "total": total_hit, "controls": len(ctrl), "sub": dict(sub_hit),
            "md": f"{summary}\n\n{by_sub}\n\n{by_case}\n\n{by_tmpl}\n\nKata sebelum pemicu:\n\n{prev}\n\n{detail}"}


# ------------------------------------------------------------------ 1b leakage
def leak_entities(recs):
    out = []
    for r in recs:
        text = r["text"]
        final_all = r["final"]
        final_person = person_pred(r)
        raw_person = [x for x in r["raw_presidio"] if x["entity_type"] == "PERSON"]
        for gi, g in enumerate(r["gold_person"]):
            gtoks = [(g["start"] + m.start(), g["start"] + m.end(), m.group())
                     for m in _WORD_PUNCT.finditer(text[g["start"]:g["end"]])]
            elig = [t for t in gtoks if sum(c.isalpha() for c in t[2]) >= 3]
            unc = [t for t in elig if not covered_by_union(final_all, t[0], t[1])]
            n_tok = len(g["value"].split())
            entry = {"id": r["id"], "gi": gi, "text": text, "gold": g, "n_tok": n_tok,
                     "template_id": r["template_id"], "template_type": r["template_type"],
                     "category": r["category"], "case": r["case"], "title": bool(r.get("title")),
                     "mention": "pertama" if gi == 0 else "kedua(extra)", "leaked": bool(unc),
                     "common_last": g["value"].split()[-1].casefold() in
                     {"putri", "raja", "ratu", "bulan", "putra", "sari", "dewi", "budi", "maya"}}
            if unc:
                final_ov = [p for p in final_all if overlap(g, p)]
                reasons = []
                for (s, e, tok) in unc:
                    span = {"start": s, "end": e}
                    rp = [x for x in raw_person if overlap(span, x)]
                    partial_cov = any(overlap(span, p) for p in final_all)
                    if partial_cov:
                        reasons.append(("token_terpotong_sebagian", None, tok))
                    elif any(x["score"] >= THR for x in rp):
                        reasons.append(("dibuang_postprocessing", max(x["score"] for x in rp), tok))
                    elif rp:
                        reasons.append(("di_bawah_threshold", max(x["score"] for x in rp), tok))
                    else:
                        other = [h for h in r["hf_groups"] if overlap(span, h) and h["entity_group"] != "PER"]
                        reasons.append(("tidak_terdeteksi_label_lain" if other else "tidak_terdeteksi", None, tok))
                entry["reasons"] = reasons
                kinds = {k for k, _, _ in reasons}
                if not final_ov:
                    if "dibuang_postprocessing" in kinds:
                        entry["class"] = "iv. dibuang postprocessing"
                    elif "di_bawah_threshold" in kinds:
                        entry["class"] = "iii. skor di bawah threshold (seluruh nama)"
                    else:
                        entry["class"] = "i. tidak terdeteksi sama sekali"
                else:
                    entry["class"] = "ii. terdeteksi sebagian (fragmen tertinggal)"
                entry["unc_roles"] = [("awal" if t[0] == gtoks[0][0] else "akhir" if t[0] == gtoks[-1][0] else "tengah")
                                      for t in unc]
                entry["final_overlap"] = [(p["entity_type"], text[p["start"]:p["end"]], p["score"]) for p in final_ov]
                entry["raw_scores"] = [(x["score"], text[x["start"]:x["end"]]) for x in raw_person if overlap(g, x)]
            out.append(entry)
    return out


CLASSES = ["i. tidak terdeteksi sama sekali", "ii. terdeteksi sebagian (fragmen tertinggal)",
           "iii. skor di bawah threshold (seluruh nama)", "iv. dibuang postprocessing"]


def leak_section(name, recs, expected):
    ents = leak_entities(recs)
    leaked = [e for e in ents if e["leaked"]]
    assert len(leaked) == expected, (len(leaked), expected)
    assert len(leaked) == sum(_leaked(r["text"], r["gold_person"], r["final"]) for r in recs)
    cls = Counter(e["class"] for e in leaked)
    top = md(["Kelas kebocoran", "Entitas gold", "% dari bocor", "% dari semua gold"],
             [[c, cls[c], pct(cls[c], len(leaked)), pct(cls[c], len(ents))] for c in CLASSES]
             + [["**Total bocor**", len(leaked), "100%", wilson(len(leaked), len(ents))]])
    sub = Counter()
    for e in leaked:
        if e["class"].startswith("ii."):
            for k in {k for k, _, _ in e["reasons"]}:
                sub[k] += 1
    roles = Counter(r for e in leaked if e["class"].startswith("ii.") for r in e["unc_roles"])
    sub_tbl = md(["Alasan fragmen tertinggal (kelas ii)", "Entitas"], [[k, v] for k, v in sub.most_common()])
    role_tbl = md(["Posisi token yang tertinggal (kelas ii)", "Token"], [[k, v] for k, v in roles.most_common()])

    def dim(label, keyf):
        groups = defaultdict(list)
        for e in ents:
            groups[keyf(e)].append(e)
        rows = []
        for k in sorted(groups, key=str):
            g = groups[k]
            lk = [e for e in g if e["leaked"]]
            c = Counter(e["class"].split(".")[0] for e in lk)
            rows.append([k, len(g), len(lk), wilson(len(lk), len(g)), c["i"], c["ii"], c["iii"], c["iv"]])
        return f"**{label}**\n\n" + md([label, "Gold", "Bocor", "Rate [Wilson 95%]", "i", "ii", "iii", "iv"], rows)


    dims = [
        dim("Panjang nama (token)", lambda e: "3+" if e["n_tok"] >= 3 else str(e["n_tok"])),
        dim("Jenis templat", lambda e: e["template_type"]),
        dim("Kategori prompt", lambda e: e["category"]),
        dim("Casing", lambda e: e["case"]),
        dim("Ada gelar di depan nama", lambda e: "ya" if e["title"] else "tidak"),
        dim("Penyebutan nama", lambda e: e["mention"]),
        dim("Token akhir termasuk nama belakang umum (Putri/Raja/…)", lambda e: "ya" if e["common_last"] else "tidak"),
    ]
    by_tmpl = defaultdict(list)
    for e in ents:
        by_tmpl[e["template_id"]].append(e)
    trows = sorted(([t, len(g), sum(e["leaked"] for e in g)] for t, g in by_tmpl.items()),
                   key=lambda r: (-r[2] / r[1], -r[1], r[0]))
    tmpl_tbl = md(["Templat", "Gold", "Bocor", "Rate"], [[t, n, k, pct(k, n)] for t, n, k in trows])
    examples = []
    for c in CLASSES:
        items = [e for e in leaked if e["class"] == c][:8]
        for e in items:
            examples.append([c[:3], e["id"], clip(e["text"], 80), e["gold"]["value"],
                             "; ".join(f"{t} “{v}” {s:.2f}" for t, v, s in e["final_overlap"]) or "—",
                             "; ".join(f"“{v}” {s:.2f}" for s, v in e["raw_scores"]) or "—"])
    ex_tbl = md(["Kelas", "ID", "Teks", "Gold", "Prediksi final yang beririsan", "Skor mentah PERSON (<thr bila tidak lolos)"], examples)
    below = [s for e in leaked for k, s, _ in e.get("reasons", []) if k == "di_bawah_threshold"]
    score_note = (f"Skor mentah fragmen/nama di bawah threshold ({len(below)} token): min {min(below):.2f}, median "
                  f"{statistics.median(below):.2f}, maks {max(below):.2f}. Ini deskriptif; pemilihan ulang threshold "
                  f"tidak boleh memakai angka ini." if below else "Tidak ada token di bawah threshold.")
    n_len = Counter(("3+" if e["n_tok"] >= 3 else str(e["n_tok"])) for e in ents)
    return {"total": len(ents), "leaked": len(leaked), "classes": dict(cls), "sub": dict(sub), "n_len": dict(n_len),
            "md": "\n\n".join([top, sub_tbl, role_tbl, score_note, *dims,
                               "**Per templat (urut rate bocor)**\n\n" + tmpl_tbl,
                               "**Contoh tiap kelas (8 pertama menurut ID)**\n\n" + ex_tbl])}


# ------------------------------------------------------------------ 1c templates
def classify_fn(g, preds):
    ov = [p for p in preds if overlap(g, p)]
    if not ov:
        return "tidak_terdeteksi", ""
    contain = [p for p in ov if p["start"] <= g["start"] and p["end"] >= g["end"]]
    if contain:
        return "prediksi_terlalu_panjang", ""
    inside = [p for p in ov if p["start"] >= g["start"] and p["end"] <= g["end"]]
    if len(inside) >= 2:
        return "terpecah_tidak_digabung", ""
    if inside:
        return "prediksi_terlalu_pendek", ""
    return "bergeser", ""


def error_rows(recs):
    fn, fp = [], []
    for r in recs:
        text = r["text"]
        preds = person_pred(r)
        matched, miss, extra = match_entities(r["gold_person"], preds, "strict")
        for g in miss:
            kind, _ = classify_fn(g, preds)
            ext = ""
            if kind == "prediksi_terlalu_panjang":
                p = next(p for p in preds if p["start"] <= g["start"] and p["end"] >= g["end"])
                ext = f"kiri=“{text[p['start']:g['start']].strip()}” kanan=“{text[g['end']:p['end']].strip()}”"
            fn.append({"id": r["id"], "tid": r["template_id"], "kind": kind, "ext": ext, "gold": g["value"], "ctrl": r["control"]})
        for p in extra:
            gold = r["gold_person"]
            ov = [g for g in gold if overlap(g, p)]
            if r["control"]:
                kind = "spurious_kontrol"
            elif not ov:
                kind = "spurious_non_kontrol"
            elif any(p["start"] <= g["start"] and p["end"] >= g["end"] for g in ov):
                kind = "terlalu_panjang"
            elif sum(1 for q in preds if any(overlap(q, g) for g in ov)) >= 2:
                kind = "potongan_terpecah"
            elif any(p["start"] >= g["start"] and p["end"] <= g["end"] for g in ov):
                kind = "terlalu_pendek"
            else:
                kind = "bergeser"
            ext = ""
            if kind == "terlalu_panjang":
                g = next(g for g in ov if p["start"] <= g["start"] and p["end"] >= g["end"])
                ext = f"kiri=“{text[p['start']:g['start']].strip()}” kanan=“{text[g['end']:p['end']].strip()}”"
            fp.append({"id": r["id"], "tid": r["template_id"], "kind": kind, "ext": ext,
                       "value": text[p["start"]:p["end"]], "ctrl": r["control"], "score": p["score"]})
    return fn, fp


def template_section(name, recs, defs):
    feats = {t: template_features(s) for t, s in defs.items() if "{name}" in s}
    fn, fp = error_rows(recs)
    ents = {(e["id"], e["gi"]): e for e in leak_entities(recs)}
    per = defaultdict(lambda: Counter())
    for r in recs:
        if r["control"]:
            continue
        c = per[r["template_id"]]
        preds = person_pred(r)
        c["prompts"] += 1
        c["gold"] += len(r["gold_person"])
        _, miss, extra = match_entities(r["gold_person"], preds, "strict")
        _, pmiss, pextra = match_entities(r["gold_person"], preds, "partial")
        c["fn"] += len(miss)
        c["fn1"] += sum(r["gold_person"].index(g) == 0 for g in miss)
        c["fn2"] += sum(r["gold_person"].index(g) > 0 for g in miss)
        c["gold2"] += max(0, len(r["gold_person"]) - 1)
        c["fp"] += len(extra)
        c["pfn"] += len(pmiss)
        c["pfp"] += len(pextra)
        c["leak"] += sum(ents[(r["id"], gi)]["leaked"] for gi in range(len(r["gold_person"])))
    rows = []
    for tid, c in sorted(per.items(), key=lambda kv: (-kv[1]["fn"], kv[0])):
        f = feats.get(tid, {})
        rows.append([tid, clip(defs[tid], 68), f.get("position", "?"), f.get("prev_word", "?"),
                     c["prompts"], c["gold"], c["fn"], pct(c["fn"], c["gold"]),
                     f"{c['fn1']} / {c['fn2']} (dari {c['gold2']} nama-2)", c["fp"], c["pfn"], c["pfp"], pct(c["leak"], c["gold"])])
    ttab = md(["Templat", "Isi", "Posisi nama", "Kata sebelum", "Prompt", "Gold", "FN strict", "FN/gold",
               "FN nama-1 / nama-2", "FP strict", "FN partial", "FP partial", "Bocor/gold"], rows)
    # Second-name (extra sentence) errors by register, separated from the main-name template.
    ex_rows = []
    for ty in ("formal", "colloquial", "mixed"):
        n2 = fn2 = ol2 = 0
        for r in recs:
            if r["control"] or r["template_type"] != ty or len(r["gold_person"]) < 2:
                continue
            preds = person_pred(r)
            _, miss, _ = match_entities(r["gold_person"], preds, "strict")
            n2 += 1
            for g in miss:
                if r["gold_person"].index(g) > 0:
                    fn2 += 1
                    ol2 += classify_fn(g, preds)[0] == "prediksi_terlalu_panjang"
        ex_rows.append([ty, n2, fn2, pct(fn2, n2), ol2])
    ex_tab = md(["Kalimat tambahan (nama-2) menurut register", "Nama-2", "FN strict", "FN/gold", "di antaranya terlalu panjang"], ex_rows)
    # feature aggregation
    agg = defaultdict(Counter)
    for tid, c in per.items():
        f = feats.get(tid)
        if not f:
            continue
        for key in ("position", "left_bucket", "follows"):
            agg[(key, f[key])].update(c)
    arows = []
    for (key, val), c in sorted(agg.items()):
        arows.append([key, val, c["prompts"], c["gold"], c["fn"], pct(c["fn"], c["gold"]),
                      c["pfn"], pct(c["pfn"], c["gold"]), c["fp"], c["pfp"], pct(c["leak"], c["gold"])])
    # register / mention / case
    reg = defaultdict(Counter)
    for r in recs:
        if r["control"]:
            continue
        preds = person_pred(r)
        _, miss, extra = match_entities(r["gold_person"], preds, "strict")
        _, pmiss, pextra = match_entities(r["gold_person"], preds, "partial")
        for key, val in (("register", r["template_type"]), ("casing", r["case"])):
            c = reg[(key, val)]
            c["prompts"] += 1
            c["gold"] += len(r["gold_person"])
            c["fn"] += len(miss)
            c["fp"] += len(extra)
            c["pfn"] += len(pmiss)
            c["pfp"] += len(pextra)
        for gi, g in enumerate(r["gold_person"]):
            c = reg[("mention", "pertama" if gi == 0 else "kedua(extra)")]
            c["gold"] += 1
            c["leak"] += ents[(r["id"], gi)]["leaked"]
            c["fn"] += int(any((x["id"], x["gold"]) == (r["id"], g["value"]) for x in fn))
    for (key, val), c in reg.items():
        if key != "mention":
            c["leak"] = sum(ents[(r["id"], gi)]["leaked"] for r in recs if not r["control"] and
                            ((key == "register" and r["template_type"] == val) or (key == "casing" and r["case"] == val))
                            for gi in range(len(r["gold_person"])))
    for (key, val), c in sorted(reg.items()):
        arows.append([key, val, c["prompts"] or "—", c["gold"], c["fn"], pct(c["fn"], c["gold"]),
                      c["pfn"] or "—", pct(c["pfn"], c["gold"]) if c["pfn"] else "—",
                      c["fp"] if "fp" in c else "—", c["pfp"] or "—", pct(c["leak"], c["gold"])])
    atab = md(["Fitur", "Nilai", "Prompt", "Gold", "FN strict", "FN/gold", "FN partial", "FNp/gold", "FP strict", "FP partial", "Bocor/gold"], arows)
    # error types
    fnk, fpk = Counter(e["kind"] for e in fn if not e["ctrl"]), Counter(e["kind"] for e in fp)
    ktab = md(["Jenis FN strict (non-kontrol)", "Jumlah"], [[k, v] for k, v in fnk.most_common()]) + "\n\n" + \
        md(["Jenis FP strict", "Jumlah"], [[k, v] for k, v in fpk.most_common()])
    left, right = Counter(), Counter()
    # Count from FN only: every boundary FN is paired with exactly one FP.
    for e in fn:
        m = re.match(r"kiri=“(.*)” kanan=“(.*)”", e["ext"])
        if m:
            for t in m.group(1).split():
                left[t.lower()] += 1
            for t in m.group(2).split():
                right[t.lower()] += 1
    ext_tab = md(["Token tambahan di KIRI nama (prediksi terlalu panjang)", "Jumlah"], [[t, n] for t, n in left.most_common(12)]) + "\n\n" + \
        md(["Token tambahan di KANAN nama (prediksi terlalu panjang)", "Jumlah"], [[t, n] for t, n in right.most_common(12)])
    top_fn = Counter(e["tid"] for e in fn if not e["ctrl"])
    top_fp = Counter(e["tid"] for e in fp)
    return {"per": {k: dict(v) for k, v in per.items()}, "feats": feats, "fn_total": sum(top_fn.values()),
            "fp_total": len(fp), "fnk": dict(fnk), "fpk": dict(fpk),
            "md": "\n\n".join(["**Per templat (urut FN strict)**\n\n" + ttab, ex_tab,
                               "**Agregat fitur linguistik (otomatis dari struktur templat)**\n\n" + atab,
                               "**Jenis kesalahan**\n\n" + ktab, "**Token yang ikut terprediksi pada kasus ‘terlalu panjang’**\n\n" + ext_tab]),
            "top_fn": top_fn.most_common(8), "top_fp": top_fp.most_common(8)}


# ------------------------------------------------------------------ IndoNLU evidence for proposals
def indonlu_kata_evidence():
    recs = read_jsonl(REV / "indonlu_dev_final.jsonl")
    total = person = after_punct = person_after_punct = 0
    for r in recs:
        text = r["text"]
        for m in re.finditer(r"\bkata\s+(\w+)", text, re.I):
            s, e = m.start(1), m.end(1)
            total += 1
            is_p = any(g["start"] <= s and e <= g["end"] for g in r["gold_person"])
            before = text[: m.start()].rstrip()
            punct = (not before) or before[-1] in ',."”\')'
            after_punct += punct
            person += is_p
            person_after_punct += is_p and punct
    return {"kata_total": total, "kata_person": person, "kata_after_punct": after_punct,
            "kata_person_after_punct": person_after_punct, "sentences": len(recs)}


HONORIFICS = {"bapak", "ibu", "pak", "bu", "mas", "mbak", "kak", "sdr", "saudara", "tuan", "nyonya",
              "dr", "prof", "h", "hj", "si", "mr", "mrs", "ms", "yth"}
RELATIONAL = {"kepada", "untuk", "bagi", "buat", "ke", "sama", "oleh", "milik", "punya", "dari", "dengan"}


def prev_word_class(text, start):
    before = text[:start].split()
    if not before:
        return "awal_kalimat"
    w = re.sub(r"[^\w]", "", before[-1]).lower()
    if before[-1][-1] in ".?!" and w not in HONORIFICS:
        return "awal_kalimat"
    if w in HONORIFICS:
        return "honorifik"
    if w in RELATIONAL:
        return "preposisi/posesif relasional"
    return "lainnya"


def proposal_evidence(recs):
    """Descriptive counts used to phrase hypotheses; not a selection procedure."""
    ents = [e for e in leak_entities(recs) if e["leaked"]]
    by_id = {r["id"]: r for r in recs}
    rows = []
    for cls in CLASSES[:3]:
        sel = [e for e in ents if e["class"] == cls]
        cap = adj = other_label = 0
        trig = Counter()
        for e in sel:
            r = by_id[e["id"]]
            text = r["text"]
            g = e["gold"]
            first_unc = None
            for m in _WORD_PUNCT.finditer(text[g["start"]:g["end"]]):
                s, t = g["start"] + m.start(), g["start"] + m.end()
                if sum(c.isalpha() for c in m.group()) >= 3 and not covered_by_union(r["final"], s, t):
                    first_unc = (s, t)
                    break
            s, t = first_unc
            cap += text[s].isupper()
            adj += any(p["entity_type"] == "PERSON" and (p["end"] + 1 == s or t + 1 == p["start"]) and
                       (text[p["end"]:s] == " " or text[t:p["start"]] == " ") for p in r["final"])
            other_label += any(h["entity_group"] != "PER" and max(h["start"], s) < min(h["end"], t) for h in r["hf_groups"])
            g_start_class = prev_word_class(text, g["start"])
            trig[g_start_class] += 1
        rows.append([cls, len(sel), f"{cap} ({pct(cap, len(sel))})", f"{adj}", f"{other_label}",
                     trig["honorifik"], trig["preposisi/posesif relasional"], trig["awal_kalimat"], trig["lainnya"]])
    tbl = md(["Kelas bocor", "Entitas", "Token tertinggal berhuruf kapital", "Bersebelahan dgn PERSON terdeteksi",
              "Berlabel non-PER oleh model", "Didahului honorifik", "Didahului preposisi/posesif relasional",
              "Awal kalimat", "Lainnya"], rows)
    # Boundary over-extension: what kind of token was absorbed on the left?
    fn, _ = error_rows(recs)[0], None
    left_kinds = Counter()
    for e in fn:
        m = re.match(r"kiri=“(.*)” kanan=“(.*)”", e["ext"])
        if not m:
            continue
        for side, val in ("kiri", m.group(1)), ("kanan", m.group(2)):
            for tok in val.split():
                w = re.sub(r"[^\w]", "", tok).lower()
                kind = "honorifik" if w in HONORIFICS else ("huruf_kapital" if tok[:1].isupper() else "huruf_kecil")
                left_kinds[(side, kind)] += 1
    kinds = md(["Sisi", "Jenis token tambahan", "Jumlah token tambahan (pada FN ‘terlalu panjang’)"],
               [[s, k, n] for (s, k), n in sorted(left_kinds.items())])
    # Hazard: capitalized mid-sentence non-person tokens after relational prepositions in controls.
    haz_total = haz_trig = 0
    for r in recs:
        if not r["control"]:
            continue
        text = r["text"]
        for m in re.finditer(r"\S+", text):
            tok = m.group()
            if m.start() == 0 or not tok[:1].isupper() or text[:m.start()].rstrip()[-1:] in ".?!":
                continue
            haz_total += 1
            haz_trig += prev_word_class(text, m.start()) in ("honorifik", "preposisi/posesif relasional")
    return {"md": tbl + "\n\n" + kinds,
            "hazard": {"capitalized_midsentence_in_controls": haz_total, "after_trigger": haz_trig}}


def class_i_labels(recs):
    """Which non-PER labels did the model give to fully undetected gold names?"""
    labels, scores, total = Counter(), [], 0
    by_id = {r["id"]: r for r in recs}
    for e in leak_entities(recs):
        if not e["leaked"] or not e["class"].startswith("i."):
            continue
        total += 1
        r, g = by_id[e["id"]], e["gold"]
        hit = [h for h in r["hf_groups"] if max(h["start"], g["start"]) < min(h["end"], g["end"])]
        if not hit:
            labels["(tidak ada label; argmax=O)"] += 1
        for h in hit:
            labels[h["entity_group"]] += 1
            scores.append(h["score"])
    return {"total": total, "labels": dict(labels),
            "score_median": statistics.median(scores) if scores else None}


def title_merge_audit(recs):
    """For FN 'prediksi_terlalu_panjang' with a leading honorific that old rules already know:
    was the honorific a separate raw PERSON span (merge interplay) or part of one span?"""
    known = {"bapak", "ibu", "pak", "bu", "sdr", "dr", "prof"}
    separate = joined = 0
    for r in recs:
        if r["control"]:
            continue
        text = r["text"]
        preds = person_pred(r)
        _, miss, _ = match_entities(r["gold_person"], preds, "strict")
        for g in miss:
            p = next((p for p in preds if p["start"] <= g["start"] and p["end"] >= g["end"]), None)
            if not p:
                continue
            left = text[p["start"]:g["start"]].split()
            if left and re.sub(r"[^\w]", "", left[0]).lower() in known:
                raw = [x for x in r["raw_presidio"] if x["entity_type"] == "PERSON" and
                       x["start"] >= p["start"] and x["end"] <= p["end"]]
                if len(raw) >= 2:
                    separate += 1
                else:
                    joined += 1
    return {"honorific_in_known_list": separate + joined, "raw_separate_spans": separate, "raw_single_span": joined}


def indonlu_trigger_exposure():
    """DEV only. Tag of the token right after each relational trigger word in IndoNLU DEV."""
    from common import load_sentences, load_split
    dev_ids, _ = load_split()
    dev = set(dev_ids)
    sentences, _ = load_sentences(dedup=True)
    triggers = ["kepada", "bagi", "untuk", "buat", "sama", "oleh", "milik", "punya", "ke", "dari", "dengan"]
    table = {t: Counter() for t in triggers}
    honorific = Counter()
    for s in sentences:
        if s["id"] not in dev:
            continue
        toks, tags = s["tokens"], s["tags"]
        for i, tok in enumerate(toks[:-1]):
            low = tok.lower()
            tag = tags[i + 1].split("-")[-1] if tags[i + 1] != "O" else "O"
            nxt_begin = tags[i + 1] == "O" or tags[i + 1].startswith("B-")
            if low in table and nxt_begin:
                table[low][tag] += 1
            if low in {"bapak", "ibu", "pak", "bu", "sdr", "dr", "prof", "h", "hj"} and nxt_begin:
                honorific[tag] += 1
    return {"triggers": {t: dict(c) for t, c in table.items()}, "honorific": dict(honorific)}


def indonlu_case_evidence():
    recs = read_jsonl(REV / "indonlu_dev_final.jsonl")
    return {"sentences": len(recs), "with_uppercase": sum(any(c.isupper() for c in r["text"]) for r in recs)}


def main():
    OUT.mkdir(exist_ok=True)
    SECTIONS.mkdir(exist_ok=True)
    manifest = json.loads((ART / "synth_test_manifest.json").read_text(encoding="utf-8"))
    dev = load_set("dev", ART / "synthetic_person_prompts.jsonl", REV / "synth_dev_live_predictions.jsonl")
    test = load_set("test1", ART / "synth_test_frozen.jsonl", REV / "synth_test_predictions.jsonl")
    dev_defs, ambiguous = assign_dev_templates(dev)
    test_defs = manifest["template_definitions"]
    metrics = {"dev": json.loads((REV / "dev_experiments.json").read_text(encoding="utf-8"))["final_synthetic"],
               "test": json.loads((REV / "synth_test_metrics.json").read_text(encoding="utf-8"))}

    results = {}
    for tag, recs, defs, exp in (("test1", test, test_defs, metrics["test"]["fragment_leakage"]["leaked"]),
                                 ("dev", dev, dev_defs, metrics["dev"]["fragment_leakage"]["leaked"])):
        ev = evaluate([dict(r, pred_all=r["final"]) for r in recs])
        assert ev["k4"]["total"] == metrics["test" if tag == "test1" else "dev"]["k4"]["total"]
        k4 = k4_section(tag, recs)
        leak = leak_section(tag, recs, exp)
        tmpl = template_section(tag, recs, defs)
        ev_sec = proposal_evidence(recs)
        (SECTIONS / f"{tag}_evidence.md").write_text(ev_sec["md"], encoding="utf-8")
        for key, sec in (("k4", k4), ("leak", leak), ("templates", tmpl)):
            (SECTIONS / f"{tag}_{key}.md").write_text(sec["md"], encoding="utf-8")
        results[tag] = {"k4": {k: v for k, v in k4.items() if k != "md"},
                        "leak": {k: v for k, v in leak.items() if k != "md"},
                        "templates": {k: v for k, v in tmpl.items() if k != "md"},
                        "hazard": ev_sec["hazard"]}
    evidence = indonlu_kata_evidence()
    results["indonlu_kata_evidence"] = evidence
    results["indonlu_case_evidence"] = indonlu_case_evidence()
    results["indonlu_trigger_exposure"] = indonlu_trigger_exposure()
    results["test1"]["class_i_labels"] = class_i_labels(test)
    results["dev"]["class_i_labels"] = class_i_labels(dev)
    results["test1"]["title_merge_audit"] = title_merge_audit(test)
    results["dev"]["title_merge_audit"] = title_merge_audit(dev)
    results["dev_template_ambiguous_prompts"] = ambiguous
    (OUT / "analysis.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({t: {"k4": results[t]["k4"]["cause"], "leak": results[t]["leak"]["classes"],
                          "n_len": results[t]["leak"]["n_len"], "fn": results[t]["templates"]["fn_total"],
                          "fp": results[t]["templates"]["fp_total"]} for t in ("test1", "dev")},
                     ensure_ascii=False, indent=1))
    print("hazard", {t: results[t]["hazard"] for t in ("test1", "dev")}, "| indonlu case:", results["indonlu_case_evidence"])
    print("indonlu kata evidence:", evidence, "| ambiguous DEV template matches:", ambiguous)


if __name__ == "__main__":
    main()
