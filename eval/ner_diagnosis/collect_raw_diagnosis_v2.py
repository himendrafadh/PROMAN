"""Collect raw (pre-threshold) model outputs for DIAGNOSIS ONLY.

Read-only with respect to the frozen configuration: it never edits backend code,
never selects thresholds, and refuses to run if the frozen source hashes differ.
It runs the already-frozen backend components on SYNTH-DEV and SYNTH-TEST (first
test set) to expose raw scores that the final evaluator did not store, then
replays postprocessing and asserts the replay equals the saved final predictions
exactly (types, offsets, 4-decimal scores). SYNTH-TEST-2 is never opened.

Run from project root:
    .venv/Scripts/python.exe eval/ner_diagnosis/collect_raw_diagnosis_v2.py
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]
ART = ROOT / "eval/ner_diagnosis/artifacts"
REV = ART / "person_revision"
OUT = ART / "diagnosis_v2"
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def main() -> None:
    frozen = json.loads((REV / "final_config.json").read_text(encoding="utf-8"))
    for name, expected in frozen["source_hashes"].items():
        assert sha(ROOT / name) == expected, f"Frozen source changed: {name}"
    cfg = frozen["config"]

    import torch

    torch.set_num_threads(frozen["environment"]["torch_threads"])
    from presidio_analyzer import RecognizerResult

    import main as api
    import person_postprocessing as pp

    assert api.PERSON_ENGINE == api.PERSON_MODEL, "Fallback engine is prohibited"
    assert (api.PERSON_AGGREGATION_STRATEGY, api.PERSON_SCORE_THRESHOLD,
            api.PERSON_MERGE_ADJACENT, api.PERSON_FILTER_LEXICAL_MENTIONS) == (
        cfg["aggregation_strategy"], cfg["threshold"], cfg["merge_adjacent"],
        cfg["filter_lexical_mentions"])
    hf = api.nlp_engine.nlp["id"].get_pipe("hf_token_pipe").hf_pipeline
    api.sanitize_prompt(api.PromptRequest(text="Andi bertemu Siti."))
    OUT.mkdir(exist_ok=True)

    sets = [
        ("dev", ART / "synthetic_person_prompts.jsonl", REV / "synth_dev_live_predictions.jsonl"),
        ("test1", ART / "synth_test_frozen.jsonl", REV / "synth_test_predictions.jsonl"),
    ]
    for name, prompts_path, saved_path in sets:
        prompts, saved = read_jsonl(prompts_path), read_jsonl(saved_path)
        assert len(prompts) == len(saved) == 500
        target = OUT / f"raw_{name}.jsonl"
        with target.open("x", encoding="utf-8") as handle:
            for i, (prompt, final) in enumerate(zip(prompts, saved)):
                text = prompt["text"]
                assert final["text"] == text and final["id"] == prompt["id"]
                raw = api.analyzer.analyze(
                    text=text, entities=api.ENTITY_TYPES, language=api.LANGUAGE,
                    score_threshold=0.0)
                groups = hf(text)
                replay = pp.postprocess_person_results(
                    [RecognizerResult(r.entity_type, r.start, r.end, r.score) for r in raw],
                    text, api.PERSON_SCORE_THRESHOLD,
                    merge_adjacent=api.PERSON_MERGE_ADJACENT,
                    filter_lexical_mentions=api.PERSON_FILTER_LEXICAL_MENTIONS)
                replay = sorted(api._clean_analysis_results(replay, text),
                                key=lambda r: (r.start, r.end))
                got = [(r.entity_type, r.start, r.end, round(float(r.score), 4)) for r in replay]
                want = [(e["entity_type"], e["start"], e["end"], e["score"]) for e in final["pred_all"]]
                assert got == want, f"Replay differs from saved final predictions: {name}/{prompt['id']}"
                handle.write(json.dumps({
                    "id": prompt["id"],
                    "raw_presidio": [dict(entity_type=r.entity_type, start=r.start, end=r.end,
                                          score=float(r.score)) for r in raw],
                    "hf_groups": [dict(entity_group=g["entity_group"], start=int(g["start"]),
                                       end=int(g["end"]), score=float(g["score"])) for g in groups],
                    "final": final["pred_all"],
                }, ensure_ascii=False) + "\n")
                if (i + 1) % 100 == 0:
                    print(f"{name}: {i + 1}/500", flush=True)
        print(f"{name}: replay == saved final predictions for all 500 prompts; sha256={sha(target)}")


if __name__ == "__main__":
    main()
