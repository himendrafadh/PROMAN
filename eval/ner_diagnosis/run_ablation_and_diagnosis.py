"""Run SYNTH-TEST-2 ablation, latency benchmarks, and leak diagnostics.
Strictly read-only evaluation: backend files and final configurations remain frozen.
"""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from collections import Counter
import numpy as np
import torch

import sys
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
ART = ROOT / "eval/ner_diagnosis/artifacts"
OUT = ART / "person_revision"

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

import main as api
from eval.ner_diagnosis.person_metrics import evaluate
import person_postprocessing as p2_post
import eval.ner_diagnosis.legacy_person_postprocessing as legacy_post

def read_jsonl(path: Path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]

def wilson_ci(k: int, n: int, z: float = 1.95996) -> tuple[float, float]:
    if n == 0:
        return 0.0, 0.0
    p = k / n
    denom = 1 + z**2 / n
    center = (p + z**2 / (2 * n)) / denom
    margin = (z * np.sqrt((p * (1 - p) + z**2 / (4 * n)) / n)) / denom
    return max(0.0, float(center - margin)), min(1.0, float(center + margin))

_WORD_PUNCT = re.compile(r"\w+|[^\w\s]", re.UNICODE)

def get_coverage(preds):
    merged = []
    for p in sorted(preds, key=lambda x: (x["start"], x["end"])):
        if merged and p["start"] <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(p["end"], merged[-1][1]))
        else:
            merged.append((p["start"], p["end"]))
    return merged

def analyze_breakdowns(records):
    # K4 breakdown
    controls = [r for r in records if r.get("control")]
    k4_subtypes = {}
    for r in controls:
        subtype = r.get("control_subtype", "unknown")
        has_fp = bool([p for p in r["pred_all"] if p["entity_type"] == "PERSON"])
        k4_subtypes.setdefault(subtype, []).append(has_fp)
        
    k4_summary = {}
    total_fp = 0
    total_ctl = 0
    for st, flags in sorted(k4_subtypes.items()):
        n_fp = sum(flags)
        tot = len(flags)
        total_fp += n_fp
        total_ctl += tot
        low, high = wilson_ci(n_fp, tot)
        k4_summary[st] = {
            "fp": n_fp,
            "total": tot,
            "rate": n_fp / tot if tot else 0.0,
            "ci95": [low, high]
        }
    low_tot, high_tot = wilson_ci(total_fp, total_ctl)
    k4_summary["total"] = {
        "fp": total_fp,
        "total": total_ctl,
        "rate": total_fp / total_ctl if total_ctl else 0.0,
        "ci95": [low_tot, high_tot]
    }

    # Leakage breakdown by length
    leak_by_len = {1: Counter(), 2: Counter(), 3: Counter()}
    gold_by_len = Counter()
    leak_classes = Counter()
    
    for r in records:
        if r.get("control"):
            continue
        text = r["text"]
        preds = [p for p in r["pred_all"] if p["entity_type"] == "PERSON"]
        cov = get_coverage(preds)
        
        for g in r["gold_person"]:
            words = g["value"].split()
            tok_len = len(words)
            gold_by_len[tok_len] += 1
            
            overlaps = [p for p in preds if max(g["start"], p["start"]) < min(g["end"], p["end"])]
            leaked_tokens = []
            for token in _WORD_PUNCT.finditer(text[g["start"]:g["end"]]):
                if sum(c.isalpha() for c in token.group()) < 3:
                    continue
                ts, te = g["start"] + token.start(), g["start"] + token.end()
                if not any(left <= ts and te <= right for left, right in cov):
                    leaked_tokens.append(token.group())
                    
            if leaked_tokens:
                c = "ii. terdeteksi sebagian" if overlaps else "i. tidak terdeteksi sama sekali"
                leak_classes[c] += 1
                leak_by_len[tok_len][c] += 1

    leak_len_summary = {}
    for l in sorted(gold_by_len.keys()):
        tot = gold_by_len[l]
        lk = sum(leak_by_len[l].values())
        rate = lk / tot if tot else 0.0
        low, high = wilson_ci(lk, tot)
        leak_len_summary[str(l)] = {
            "gold": tot,
            "leaked": lk,
            "rate": rate,
            "ci95": [low, high],
            "classes": dict(leak_by_len[l])
        }
    tot_gold = sum(gold_by_len.values())
    tot_leaked = sum(leak_classes.values())
    low_lktot, high_lktot = wilson_ci(tot_leaked, tot_gold)
    leak_len_summary["total"] = {
        "gold": tot_gold,
        "leaked": tot_leaked,
        "rate": tot_leaked / tot_gold if tot_gold else 0.0,
        "ci95": [low_lktot, high_lktot],
        "classes": dict(leak_classes)
    }

    return {"k4": k4_summary, "leak_by_len": leak_len_summary}


def main():
    print("=== 1. Running Ablation on SYNTH-TEST-2 ===")
    test2_source = ART / "synth_test2_frozen.jsonl"
    prompts = read_jsonl(test2_source)
    assert len(prompts) == 500

    torch.set_num_threads(2)

    # Warmup
    api.sanitize_prompt(api.PromptRequest(text="Andi bertemu Siti."))

    # Single pass inference: collect raw analyzer results + recovered P3 spans for all 500 prompts
    print("Inference on 500 prompts...")
    cached_inference = []
    t0 = time.time()
    for i, p in enumerate(prompts):
        text = p["text"]
        # Raw presidio analyzer results (before recovery or postprocessing)
        raw_res = api.analyzer.analyze(
            text=text,
            entities=api.ENTITY_TYPES,
            language=api.LANGUAGE,
            score_threshold=0.0,
        )
        # P3 recovery spans (threshold 0.14)
        rec_res = api._recover_org_loc_candidates(text, 0.14)
        cached_inference.append((raw_res, rec_res))
        if (i + 1) % 100 == 0:
            print(f"Processed {i+1}/500 ({time.time()-t0:.1f}s)")

    configs = {
        "a_baseline_no_p2_no_p3": {
            "name": "(a) Konfigurasi sebelum P2/P3 (hash TEST-1 beku)",
            "use_p2": False,
            "use_p3": False,
        },
        "b_p2_only": {
            "name": "(b) +P2 saja",
            "use_p2": True,
            "use_p3": False,
        },
        "c_p3_only": {
            "name": "(c) +P3 saja",
            "use_p2": False,
            "use_p3": True,
        },
        "d_final_p2_p3": {
            "name": "(d) +P2+P3 (final beku)",
            "use_p2": True,
            "use_p3": True,
        },
    }

    ablation_results = {}

    for cfg_key, cfg in configs.items():
        print(f"\nProcessing config: {cfg['name']}...")
        cfg_records = []
        for p, (raw_res, rec_res) in zip(prompts, cached_inference):
            text = p["text"]
            # Start with raw_res
            candidates = list(raw_res)
            if cfg["use_p3"] and rec_res:
                candidates = candidates + rec_res

            if cfg["use_p2"]:
                processed = p2_post.postprocess_person_results(
                    candidates,
                    text,
                    api.PERSON_SCORE_THRESHOLD,
                    merge_adjacent=api.PERSON_MERGE_ADJACENT,
                    filter_lexical_mentions=api.PERSON_FILTER_LEXICAL_MENTIONS,
                )
            else:
                processed = legacy_post.postprocess_person_results(
                    candidates,
                    text,
                    api.PERSON_SCORE_THRESHOLD,
                )

            cleaned = api._clean_analysis_results(processed, text)
            preds = [
                dict(
                    entity_type=e.entity_type,
                    start=e.start,
                    end=e.end,
                    score=e.score,
                    value=text[e.start:e.end],
                )
                for e in cleaned
            ]
            cfg_records.append(dict(p, pred_all=preds))

        eval_summary = evaluate(cfg_records)
        breakdowns = analyze_breakdowns(cfg_records)

        ablation_results[cfg_key] = {
            "name": cfg["name"],
            "config": cfg,
            "metrics": eval_summary,
            "breakdowns": breakdowns,
        }

    # Verify that config (d) exactly matches synth_test2_metrics.json
    frozen_test2_metrics = json.loads((OUT / "synth_test2_metrics.json").read_text(encoding="utf-8"))
    d_metrics = ablation_results["d_final_p2_p3"]["metrics"]
    for mode in ["strict", "partial", "token", "token_entity"]:
        for k in ["tp", "fp", "fn"]:
            assert d_metrics[mode][k] == frozen_test2_metrics[mode][k], f"Mismatch in mode {mode} {k}: {d_metrics[mode][k]} vs {frozen_test2_metrics[mode][k]}"
    print("\n[VERIFIED] Config (d) EXACTLY matches frozen SYNTH-TEST-2 results!")

    # === 2. Endpoint Latency Measurements for K6 ===
    print("\n=== 2. Endpoint /sanitize Latency Benchmark (100, 500, 1000 chars) ===")
    prompt_100 = "Mohon proses pendaftaran atas nama Siti Rahmawati dan kirimkan konfirmasi ke email pribadinya sekarang."
    prompt_500 = (
        "Selamat pagi, kami ingin meminta konfirmasi terkait data pembaruan karyawan baru di sistem HR kami. "
        "Pertama, tolong verifikasi berkas milik Budi Santoso dan pastikan nomor identitas serta alamat domisili "
        "sudah tercatat dengan lengkap di basis data. Kedua, mohon cek kembali apakah laporan dari Dewi Lestari "
        "sudah diverifikasi oleh manajer divisi terkait sebelum akhir pekan ini. Semua pembaruan data harus dicatat "
        "secara rapi dan disinkronkan ke server utama agar tidak ada keterlambatan audit internal mendatang."
    )
    # Ensure exact character lengths by padding/trimming smoothly
    prompt_100 = prompt_100[:100].ljust(100, " ")
    prompt_500 = prompt_500[:500].ljust(500, " ")
    prompt_1000 = (prompt_500 + " " + prompt_500)[:1000].ljust(1000, " ")

    assert len(prompt_100) == 100
    assert len(prompt_500) == 500
    assert len(prompt_1000) == 1000

    latency_benchmarks = {}
    test_cases = [("100_chars", prompt_100), ("500_chars", prompt_500), ("1000_chars", prompt_1000)]

    for label, text in test_cases:
        # Warmup
        for _ in range(5):
            api.sanitize_prompt(api.PromptRequest(text=text))
        
        times = []
        n_samples = 50
        for _ in range(n_samples):
            t_start = time.perf_counter()
            api.sanitize_prompt(api.PromptRequest(text=text))
            times.append((time.perf_counter() - t_start) * 1000)
            
        times = np.array(times)
        latency_benchmarks[label] = {
            "n_samples": n_samples,
            "char_length": len(text),
            "median_ms": float(np.median(times)),
            "p95_ms": float(np.percentile(times, 95)),
            "mean_ms": float(np.mean(times)),
            "std_ms": float(np.std(times)),
            "min_ms": float(np.min(times)),
            "max_ms": float(np.max(times)),
        }
        print(f"Latency {label}: median={np.median(times):.2f} ms, p95={np.percentile(times, 95):.2f} ms, min={np.min(times):.2f} ms, max={np.max(times):.2f} ms (n={n_samples})")

    # TEST-2 Operational Latency Stats from synth_test2_predictions.jsonl
    test2_preds = read_jsonl(OUT / "synth_test2_predictions.jsonl")
    test2_latencies = np.array([r["latency_ms"] for r in test2_preds if "latency_ms" in r])
    test2_timing_stats = {
        "n_samples": len(test2_latencies),
        "median_ms": float(np.median(test2_latencies)),
        "p95_ms": float(np.percentile(test2_latencies, 95)),
        "mean_ms": float(np.mean(test2_latencies)),
        "std_ms": float(np.std(test2_latencies)),
        "min_ms": float(np.min(test2_latencies)),
        "max_ms": float(np.max(test2_latencies)),
    }
    print(f"\nTEST-2 Timing Stats (n={len(test2_latencies)}): median={test2_timing_stats['median_ms']:.2f} ms, p95={test2_timing_stats['p95_ms']:.2f} ms")

    # === 3. Residual Leakage Diagnosis (Read-Only) ===
    print("\n=== 3. Residual Leakage Diagnosis ===")
    pipe, per_indices, org_loc_indices = api._get_hf_pipe_components()
    id2label = pipe.model.config.id2label

    # Diagnosing 29 1-token names
    diag_1tok = []
    diag_3tok = []

    for r in test2_preds:
        if r.get("control"):
            continue
        text = r["text"]
        preds = [p for p in r["pred_all"] if p["entity_type"] == "PERSON"]
        cov = get_coverage(preds)

        for g in r["gold_person"]:
            words = g["value"].split()
            tok_len = len(words)
            overlaps = [p for p in preds if max(g["start"], p["start"]) < min(g["end"], p["end"])]
            
            leaked_tokens = []
            for token in _WORD_PUNCT.finditer(text[g["start"]:g["end"]]):
                if sum(c.isalpha() for c in token.group()) < 3:
                    continue
                ts, te = g["start"] + token.start(), g["start"] + token.end()
                if not any(left <= ts and te <= right for left, right in cov):
                    leaked_tokens.append(token.group())

            if leaked_tokens:
                if tok_len == 1 and not overlaps:
                    # Run raw tokenizer to get labels and PER probabilities
                    inputs = pipe.tokenizer(text, return_offsets_mapping=True, return_tensors="pt")
                    offsets = inputs["offset_mapping"][0].tolist()
                    with torch.no_grad():
                        outputs = pipe.model(input_ids=inputs["input_ids"], attention_mask=inputs["attention_mask"])
                        logits = outputs.logits[0]
                        probs = torch.softmax(logits, dim=-1)
                    per_probs = probs[:, per_indices].sum(dim=-1).tolist()
                    argmax_indices = logits.argmax(dim=-1).tolist()

                    tok_info = []
                    for i, (ts, te) in enumerate(offsets):
                        if ts == te:
                            continue
                        if max(ts, g["start"]) < min(te, g["end"]):
                            tok_info.append({
                                "subword": text[ts:te],
                                "label": id2label[argmax_indices[i]],
                                "per_prob": float(per_probs[i]),
                                "max_prob": float(probs[i].max().item()),
                            })
                    m_score = max((t["per_prob"] for t in tok_info), default=0.0)
                    diag_1tok.append({
                        "id": r["id"],
                        "name": g["value"],
                        "start": g["start"],
                        "end": g["end"],
                        "text": text,
                        "tokens": tok_info,
                        "max_per_score": m_score,
                        "labels": [t["label"] for t in tok_info],
                    })

                elif tok_len == 3:
                    diag_3tok.append({
                        "id": r["id"],
                        "name": g["value"],
                        "start": g["start"],
                        "end": g["end"],
                        "text": text,
                        "gold_tokens": words,
                        "leaked_tokens": leaked_tokens,
                        "has_overlap": bool(overlaps),
                        "overlapping_preds": [
                            {"start": p["start"], "end": p["end"], "value": text[p["start"]:p["end"]], "score": p["score"]}
                            for p in overlaps
                        ],
                    })

    print(f"Diagnosed 1-tok missed: {len(diag_1tok)}")
    print(f"Diagnosed 3-tok leaked: {len(diag_3tok)}")
    assert len(diag_1tok) == 29
    assert len(diag_3tok) == 21

    output_payload = {
        "ablation": ablation_results,
        "latency_benchmarks": latency_benchmarks,
        "test2_timing_stats": test2_timing_stats,
        "diag_1tok": diag_1tok,
        "diag_3tok": diag_3tok,
    }

    out_file = ART / "ablation_test2_data.json"
    out_file.write_text(json.dumps(output_payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nAll ablation and diagnostic data saved successfully to {out_file}!")

if __name__ == "__main__":
    main()
