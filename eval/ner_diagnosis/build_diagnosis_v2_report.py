"""Assemble reports/synthetic_diagnosis_v2.md from the narrative template and the
generated section files. Pure text assembly; no model, no inference. TEST-2 is
described by labels only (ids, tags, counts, hashes); template text stays in its
frozen manifest and is never rendered here.
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "eval/ner_diagnosis/artifacts"
SECTIONS = ART / "diagnosis_v2"
TEMPLATE = ROOT / "eval/ner_diagnosis/diagnosis_v2_template.md"
OUT = ROOT / "reports/synthetic_diagnosis_v2.md"


def md(headers, rows):
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    lines += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(lines)


def test2_summary() -> str:
    m = json.loads((ART / "synth_test2_manifest.json").read_text(encoding="utf-8"))
    lock = json.loads((ART / "synth_test2_lock.json").read_text(encoding="utf-8"))
    ids = m["ids"]
    tags = m["template_tags"]
    non_control_templates = [t for t in m["template_ids"] if t in tags]
    pos = Counter(t["name_position"] for t in tags.values())
    reg = Counter(t["register"] for t in tags.values())

    head = md(["Properti", "Nilai"], [
        ["Seed", m["seed"]],
        ["Baris", f"{m['rows']} (ID `{ids[0]}` … `{ids[-1]}`)"],
        ["SHA-256 `synth_test2_frozen.jsonl`", f"`{lock['frozen_sha256']}`"],
        ["SHA-256 manifest", f"`{lock['manifest_sha256']}`"],
        ["SHA-256 generator", f"`{lock['generator_sha256']}`"],
        ["Komposisi", ", ".join(f"{k} {v}" for k, v in m["category_counts"].items())],
        ["Kontrol", ", ".join(f"{k} {v}" for k, v in m["control_counts"].items())
         + f"; lowercase {m['control_case_counts']['lower']}, normal {m['control_case_counts']['normal']}"],
        ["Panjang nama (token)", json.dumps(lock["checks"]["name_token_lengths"])],
        ["Templat baru", f"{lock['checks']['template_count']} (bertag eksplisit: {len(non_control_templates)} = nama-1 + kalimat tambahan; sisanya kontrol); "
                         f"tabrakan dengan DEV/TEST-1: {lock['checks']['template_collisions_with_dev_or_test1']}"],
        ["Tabrakan teks prompt", f"DEV {lock['checks']['text_collisions_dev']}; TEST-1 {lock['checks']['text_collisions_test1']}; duplikat internal {lock['checks']['duplicate_texts_within']}"],
        ["Status", f"`{lock['status']}`: berkas read-only; tidak ada artefak prediksi TEST-2"],
    ])
    tag_rows = []
    for tid in non_control_templates:
        t = tags[tid]
        tag_rows.append([f"`{tid}`", t["name_position"], t["register"], "ya" if t["has_list"] else "tidak"])
    return (head + "\n\nDistribusi tag templat (label eksplisit dari generator, bukan dari hasil model): "
            f"posisi nama {dict(pos)}; register {dict(reg)}.\n\n"
            + md(["Templat (ID)", "Posisi nama", "Register", "Daftar nama"], tag_rows)
            + "\n\nTeks templat sengaja tidak dicetak di sini; lihat `eval/ner_diagnosis/artifacts/synth_test2_manifest.json` "
              "(`template_definitions`, `record_templates`, `ids`) untuk audit lengkap per ID.")


def main() -> None:
    text = TEMPLATE.read_text(encoding="utf-8")
    text = re.sub(r"\{\{include:([^}]+)\}\}",
                  lambda m: (SECTIONS / m.group(1)).read_text(encoding="utf-8").strip(), text)
    text = text.replace("{{test2_summary}}", test2_summary())
    assert "{{" not in text, "Unresolved placeholder"
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(text.replace("\r\n", "\n"), encoding="utf-8", newline="\n")
    print(f"wrote {OUT} ({len(text.split())} words)")


if __name__ == "__main__":
    main()
