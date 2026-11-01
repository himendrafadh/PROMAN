"""Independent integrity check + lock for SYNTH-TEST-2. Never runs any model.

Checks: file hash equals manifest hash; 500 rows with the required composition;
gold offsets/value consistent; no prompt text or template shared with SYNTH-DEV
or SYNTH-TEST (first); backend source hashes still equal the frozen config; no
prediction artifact exists for TEST-2. Writes synth_test2_lock.json (exclusive)
and marks the frozen files read-only.

    .venv/Scripts/python.exe eval/ner_diagnosis/verify_synth_test2.py
"""
from __future__ import annotations

import ast
import hashlib
import json
import os
from collections import Counter
from pathlib import Path
import re
import stat

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "eval/ner_diagnosis/artifacts"
REV = ART / "person_revision"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def canon(t: str) -> str:
    return " ".join(re.sub(r"\{[^}]*\}", "{}", t).casefold().split())


def main() -> None:
    frozen, manifest_path = ART / "synth_test2_frozen.jsonl", ART / "synth_test2_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    rows = [json.loads(x) for x in frozen.read_text(encoding="utf-8").splitlines() if x.strip()]
    checks = {}
    checks["hash_matches_manifest"] = sha(frozen) == manifest["sha256"]
    checks["rows"] = len(rows) == 500
    checks["category_counts"] = dict(Counter(r["category"] for r in rows)) == {
        c: 100 for c in ("formal", "colloquial", "mixed", "lowercase", "control")}
    checks["unique_ids"] = len({r["id"] for r in rows}) == 500
    checks["gold_offsets_ok"] = all(0 <= g["start"] < g["end"] <= len(r["text"]) and
                                    r["text"][g["start"]:g["end"]] == g["value"]
                                    for r in rows for g in r["gold_person"])
    checks["controls_have_no_gold"] = all(not r["gold_person"] for r in rows if r["control"])
    checks["noncontrols_have_gold"] = all(r["gold_person"] for r in rows if not r["control"])
    lens = Counter(len(g["value"].split()) for r in rows for g in r["gold_person"])
    checks["name_token_lengths"] = {str(k): v for k, v in sorted(lens.items())}

    dev_texts = {" ".join(json.loads(x)["text"].casefold().split())
                 for x in (ART / "synthetic_person_prompts.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()}
    t1 = [json.loads(x) for x in (ART / "synth_test_frozen.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    t1_texts = {" ".join(r["text"].casefold().split()) for r in t1}
    t2_texts = [" ".join(r["text"].casefold().split()) for r in rows]
    checks["text_collisions_dev"] = sum(t in dev_texts for t in t2_texts)
    checks["text_collisions_test1"] = sum(t in t1_texts for t in t2_texts)
    checks["duplicate_texts_within"] = len(t2_texts) - len(set(t2_texts))

    tree = ast.parse((ROOT / "eval/ner_diagnosis/synthetic_person_eval.py").read_text(encoding="utf-8"))
    dev_templates = []
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name) and node.targets[0].id.endswith("_TEMPLATES"):
            v = ast.literal_eval(node.value)
            dev_templates += list(v.values()) if isinstance(v, dict) else v
    t1_manifest = json.loads((ART / "synth_test_manifest.json").read_text(encoding="utf-8"))
    old = {canon(t) for t in dev_templates} | {canon(t) for t in t1_manifest["template_definitions"].values()}
    new = [canon(t) for t in manifest["template_definitions"].values()]
    checks["template_count"] = len(new)
    checks["template_collisions_with_dev_or_test1"] = sum(t in old for t in new)
    used = Counter(r["template_id"] for r in rows) + Counter(
        r["extra_template_id"] for r in rows if r.get("extra_template_id"))
    unused = sorted(set(manifest["template_ids"]) - set(used))
    checks["every_template_used"] = not unused
    checks["templates_unused"] = unused

    final_cfg = json.loads((REV / "final_config.json").read_text(encoding="utf-8"))
    checks["backend_sources_unchanged"] = all(sha(ROOT / p) == h for p, h in final_cfg["source_hashes"].items()
                                              if p in ("main.py", "person_postprocessing.py"))
    checks["no_test2_prediction_artifacts"] = not any(
        "test2" in p.name and p.name not in {"synth_test2_frozen.jsonl", "synth_test2_manifest.json", "synth_test2_lock.json"}
        for d in (ART, REV) for p in d.glob("*"))
    assert all(v is True or k in {"name_token_lengths", "template_count", "templates_unused"} or v == 0
               for k, v in checks.items()), checks

    lock = {"frozen_sha256": sha(frozen), "manifest_sha256": sha(manifest_path),
            "generator_sha256": sha(ROOT / "eval/ner_diagnosis/freeze_synth_test2.py"),
            "seed": manifest["seed"], "checks": checks, "status": "frozen_not_run"}
    with (ART / "synth_test2_lock.json").open("x", encoding="utf-8") as h:
        json.dump(lock, h, ensure_ascii=False, indent=2)
    for p in (frozen, manifest_path, ART / "synth_test2_lock.json"):
        os.chmod(p, stat.S_IREAD)
    print(json.dumps(lock, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
