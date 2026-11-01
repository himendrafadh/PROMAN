"""Parity and Latency Evaluation for /sanitize optimizations.
Evaluates:
- Baseline (current main.py)
- Step 2a (Shared Forward Pass for Presidio + P3)
- Step 2b (torch.inference_mode + torch.set_num_threads(4))
- Step 2c (torch.quantization.quantize_dynamic INT8)
- Comprehensive latency benchmark on 100, 500, 1000 chars (n=100, warmup=10)
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
from pathlib import Path
import platform
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]
ART = ROOT / "eval/ner_diagnosis/artifacts"

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

import numpy as np
import torch

import main as api
from person_dev_experiments import read_jsonl, selected_indonlu_dev
from person_metrics import evaluate


def get_cpu_info():
    uname = platform.uname()
    return {
        "machine": uname.machine,
        "processor": uname.processor,
        "cpu_count_logical": os.cpu_count(),
        "torch_version": torch.__version__,
    }


def run_eval_on_dataset(records, sanitize_fn, name="DEV"):
    outputs = []
    latencies = []
    for i, r in enumerate(records):
        t0 = time.perf_counter()
        resp = sanitize_fn(api.PromptRequest(text=r["text"]))
        elapsed = (time.perf_counter() - t0) * 1000
        latencies.append(elapsed)

        preds = [
            {
                "entity_type": e.entity_type,
                "start": e.start,
                "end": e.end,
                "score": e.score,
                "value": r["text"][e.start : e.end],
            }
            for e in resp.extracted_entities
        ]
        outputs.append(dict(r, pred_all=preds, latency_ms=elapsed))
        if (i + 1) % 150 == 0 or (i + 1) == len(records):
            print(f"[{name}] {i+1}/{len(records)} evaluated (last latency: {elapsed:.1f}ms)", flush=True)

    metrics = evaluate(outputs)
    metrics["latency_median"] = float(np.median(latencies))
    metrics["latency_p95"] = float(np.percentile(latencies, 95))
    metrics["latency_mean"] = float(np.mean(latencies))
    metrics["latency_std"] = float(np.std(latencies))
    return outputs, metrics


def compare_outputs(baseline_outputs, test_outputs):
    """Compare extracted PERSON entities per prompt between baseline and test configuration."""
    assert len(baseline_outputs) == len(test_outputs)
    total = len(baseline_outputs)
    exact_matches = 0
    mismatches = []

    for b, t in zip(baseline_outputs, test_outputs):
        assert b["text"] == t["text"]
        b_persons = [
            (p["start"], p["end"], p["value"])
            for p in b["pred_all"]
            if p["entity_type"] == "PERSON"
        ]
        t_persons = [
            (p["start"], p["end"], p["value"])
            for p in t["pred_all"]
            if p["entity_type"] == "PERSON"
        ]
        if b_persons == t_persons:
            exact_matches += 1
        else:
            mismatches.append(
                {
                    "id": b.get("id"),
                    "text": b["text"],
                    "baseline": b_persons,
                    "test": t_persons,
                }
            )

    match_rate = exact_matches / total
    return {
        "total": total,
        "exact_matches": exact_matches,
        "match_rate": match_rate,
        "mismatches_count": len(mismatches),
        "sample_mismatches": mismatches[:5],
    }


def setup_shared_forward_pass():
    """Installs shared forward pass hook and cached P3 candidate recovery."""
    pipe, per_indices, org_loc_indices = api._get_hf_pipe_components()

    # Shared cache
    cache = {
        "sentence": None,
        "logits": None,
        "offset_mapping": None,
    }

    orig_forward = pipe._forward

    def hooked_forward(model_inputs):
        out = orig_forward(model_inputs)
        cache["sentence"] = out.get("sentence")
        cache["logits"] = out.get("logits")
        cache["offset_mapping"] = out.get("offset_mapping")
        return out

    pipe._forward = hooked_forward

    def cached_recover(text: str, recovery_threshold: float):
        if (
            cache["sentence"] == text
            and cache["logits"] is not None
            and cache["offset_mapping"] is not None
        ):
            # Fast-path: Reuse forward pass output directly
            offsets = cache["offset_mapping"][0].tolist()
            logits = cache["logits"][0]
            probs = torch.softmax(logits, dim=-1)
            per_probs = probs[:, per_indices].sum(dim=-1).tolist()
            argmax_indices = logits.argmax(dim=-1).tolist()

            tokens = []
            for i, (start, end) in enumerate(offsets):
                if start == end:
                    continue
                if argmax_indices[i] in org_loc_indices:
                    tokens.append((start, end, per_probs[i]))

            if not tokens:
                return []

            spans = []
            curr = [tokens[0]]
            for t in tokens[1:]:
                if t[0] <= curr[-1][1] + 1:
                    curr.append(t)
                else:
                    spans.append((curr[0][0], curr[-1][1], max(x[2] for x in curr)))
                    curr = [t]
            if curr:
                spans.append((curr[0][0], curr[-1][1], max(x[2] for x in curr)))

            recovered = []
            for start, end, max_per in spans:
                if max_per >= recovery_threshold:
                    recovered.append(
                        api.RecognizerResult(
                            entity_type="PERSON",
                            start=start,
                            end=end,
                            score=max(max_per, api.PERSON_SCORE_THRESHOLD),
                        )
                    )
            return recovered

        # Fallback to original recovery
        return orig_recover(text, recovery_threshold)

    orig_recover = api._recover_org_loc_candidates
    api._recover_org_loc_candidates = cached_recover

    return orig_forward, orig_recover


def benchmark_prompts(sanitize_fn, name, n_runs=100, n_warmup=10):
    p100 = (
        "Mohon proses pendaftaran atas nama Siti Rahmawati dan kirimkan konfirmasi ke email pribadinya sekarang."[:100]
    ).ljust(100, " ")
    p500 = (
        "Selamat pagi, kami ingin meminta konfirmasi terkait data pembaruan karyawan baru di sistem HR kami. "
        "Pertama, tolong verifikasi berkas milik Budi Santoso dan pastikan nomor identitas serta alamat domisili sudah "
        "tercatat dengan lengkap di basis data. Kedua, mohon cek kembali apakah laporan dari Dewi Lestari sudah diverifikasi "
        "oleh manajer divisi terkait sebelum akhir pekan ini. Semua pembaruan data harus dicatat secara rapi dan disinkronkan "
        "ke server utama agar tidak ada keterlambatan audit internal mendatang."[:500]
    ).ljust(500, " ")
    p1000 = ((p500 + " " + p500)[:1000]).ljust(1000, " ")

    prompts = {
        "100_chars": p100,
        "500_chars": p500,
        "1000_chars": p1000,
    }

    results = {}
    print(f"\n--- Running Benchmark: {name} (warmup={n_warmup}, runs={n_runs}) ---", flush=True)

    for length_name, text in prompts.items():
        # Warmup
        for _ in range(n_warmup):
            sanitize_fn(api.PromptRequest(text=text))

        times = []
        for _ in range(n_runs):
            t0 = time.perf_counter()
            sanitize_fn(api.PromptRequest(text=text))
            times.append((time.perf_counter() - t0) * 1000)

        times = np.array(times)
        res = {
            "median": float(np.median(times)),
            "p95": float(np.percentile(times, 95)),
            "mean": float(np.mean(times)),
            "std": float(np.std(times)),
            "min": float(np.min(times)),
            "max": float(np.max(times)),
            "n_runs": n_runs,
        }
        results[length_name] = res
        print(
            f"  {length_name:10s}: median={res['median']:6.2f} ms | p95={res['p95']:6.2f} ms | "
            f"mean={res['mean']:6.2f} ± {res['std']:5.2f} ms [min: {res['min']:.2f}, max: {res['max']:.2f}]",
            flush=True,
        )

    return results


def main():
    print("=" * 70, flush=True)
    print("LATENCY OPTIMIZATION AND PARITY EVALUATION", flush=True)
    print("=" * 70, flush=True)

    cpu_info = get_cpu_info()
    print("System Information:")
    for k, v in cpu_info.items():
        print(f"  {k}: {v}")

    # Load DEV datasets
    synth_prompts = read_jsonl(ART / "synthetic_person_prompts.jsonl")
    indo_records = selected_indonlu_dev()
    print(f"\nDatasets loaded: SYNTH-DEV={len(synth_prompts)}, IndoNLU-DEV={len(indo_records)}", flush=True)

    # -------------------------------------------------------------
    # 1. BASELINE EVALUATION (FP32, 2 forward passes, threads=2)
    # -------------------------------------------------------------
    print("\n[Step 0] Evaluating Baseline FP32 (2 forward passes, threads=2)...", flush=True)
    torch.set_num_threads(2)
    base_synth_out, base_synth_metrics = run_eval_on_dataset(synth_prompts, api.sanitize_prompt, "SYNTH-DEV Baseline")
    base_indo_out, base_indo_metrics = run_eval_on_dataset(indo_records, api.sanitize_prompt, "IndoNLU-DEV Baseline")

    bench_baseline = benchmark_prompts(api.sanitize_prompt, "Baseline FP32 (threads=2)")

    # -------------------------------------------------------------
    # 2. STEP 2a: SHARED FORWARD PASS (FP32, 1 forward pass, threads=2)
    # -------------------------------------------------------------
    print("\n[Step 2a] Installing Shared Forward Pass hook...", flush=True)
    orig_forward, orig_recover = setup_shared_forward_pass()

    step2a_synth_out, step2a_synth_metrics = run_eval_on_dataset(synth_prompts, api.sanitize_prompt, "SYNTH-DEV Step 2a")
    step2a_indo_out, step2a_indo_metrics = run_eval_on_dataset(indo_records, api.sanitize_prompt, "IndoNLU-DEV Step 2a")

    parity_2a_synth = compare_outputs(base_synth_out, step2a_synth_out)
    parity_2a_indo = compare_outputs(base_indo_out, step2a_indo_out)

    print(f"Step 2a Parity SYNTH-DEV: {parity_2a_synth['exact_matches']}/{parity_2a_synth['total']} ({parity_2a_synth['match_rate']*100:.2f}%)")
    print(f"Step 2a Parity IndoNLU-DEV: {parity_2a_indo['exact_matches']}/{parity_2a_indo['total']} ({parity_2a_indo['match_rate']*100:.2f}%)")

    bench_step2a = benchmark_prompts(api.sanitize_prompt, "Step 2a (Shared Forward, threads=2)")

    # -------------------------------------------------------------
    # 3. STEP 2b: INFERENCE_MODE + THREAD TUNING (threads=4)
    # -------------------------------------------------------------
    print("\n[Step 2b] Testing threads=4 + torch.inference_mode()...", flush=True)
    torch.set_num_threads(4)

    def sanitize_2b(req):
        with torch.inference_mode():
            return api.sanitize_prompt(req)

    step2b_synth_out, step2b_synth_metrics = run_eval_on_dataset(synth_prompts, sanitize_2b, "SYNTH-DEV Step 2b")
    step2b_indo_out, step2b_indo_metrics = run_eval_on_dataset(indo_records, sanitize_2b, "IndoNLU-DEV Step 2b")

    parity_2b_synth = compare_outputs(base_synth_out, step2b_synth_out)
    parity_2b_indo = compare_outputs(base_indo_out, step2b_indo_out)

    print(f"Step 2b Parity SYNTH-DEV: {parity_2b_synth['exact_matches']}/{parity_2b_synth['total']} ({parity_2b_synth['match_rate']*100:.2f}%)")
    print(f"Step 2b Parity IndoNLU-DEV: {parity_2b_indo['exact_matches']}/{parity_2b_indo['total']} ({parity_2b_indo['match_rate']*100:.2f}%)")

    bench_step2b = benchmark_prompts(sanitize_2b, "Step 2b (Shared Forward + threads=4 + inference_mode)")

    # -------------------------------------------------------------
    # 4. STEP 2c: DYNAMIC INT8 QUANTIZATION
    # -------------------------------------------------------------
    print("\n[Step 2c] Testing Dynamic INT8 Quantization...", flush=True)
    pipe, _, _ = api._get_hf_pipe_components()
    fp32_model = pipe.model
    int8_model = torch.quantization.quantize_dynamic(
        fp32_model,
        {torch.nn.Linear},
        dtype=torch.qint8,
    )
    pipe.model = int8_model

    def sanitize_2c(req):
        with torch.inference_mode():
            return api.sanitize_prompt(req)

    step2c_synth_out, step2c_synth_metrics = run_eval_on_dataset(synth_prompts, sanitize_2c, "SYNTH-DEV Step 2c (INT8)")
    step2c_indo_out, step2c_indo_metrics = run_eval_on_dataset(indo_records, sanitize_2c, "IndoNLU-DEV Step 2c (INT8)")

    parity_2c_synth = compare_outputs(base_synth_out, step2c_synth_out)
    parity_2c_indo = compare_outputs(base_indo_out, step2c_indo_out)

    print(f"Step 2c (INT8) Parity SYNTH-DEV: {parity_2c_synth['exact_matches']}/{parity_2c_synth['total']} ({parity_2c_synth['match_rate']*100:.2f}%)")
    print(f"Step 2c (INT8) Parity IndoNLU-DEV: {parity_2c_indo['exact_matches']}/{parity_2c_indo['total']} ({parity_2c_indo['match_rate']*100:.2f}%)")

    bench_step2c = benchmark_prompts(sanitize_2c, "Step 2c (INT8 + threads=4 + inference_mode)")

    # Restore FP32 model
    pipe.model = fp32_model

    # -------------------------------------------------------------
    # 5. PARITY GATES AUDIT
    # -------------------------------------------------------------
    print("\n" + "=" * 70, flush=True)
    print("PARITY GATES SUMMARY", flush=True)
    print("=" * 70, flush=True)

    def check_gates(name, s_met, i_met, s_par, i_par, require_100_percent=False):
        f1_strict_s_diff = abs(s_met["strict"]["f1"] - base_synth_metrics["strict"]["f1"]) * 100
        f1_part_s_diff = abs(s_met["partial"]["f1"] - base_synth_metrics["partial"]["f1"]) * 100
        f1_strict_i_diff = abs(i_met["strict"]["f1"] - base_indo_metrics["strict"]["f1"]) * 100
        f1_part_i_diff = abs(i_met["partial"]["f1"] - base_indo_metrics["partial"]["f1"]) * 100

        leak_diff = s_met["fragment_leakage"]["leaked"] - base_synth_metrics["fragment_leakage"]["leaked"]

        req_match = 1.0 if require_100_percent else 0.99
        pass_synth_par = s_par["match_rate"] >= req_match
        pass_indo_par = i_par["match_rate"] >= req_match
        pass_f1 = max(f1_strict_s_diff, f1_part_s_diff, f1_strict_i_diff, f1_part_i_diff) <= 0.30001
        pass_leak = leak_diff <= 0

        all_pass = pass_synth_par and pass_indo_par and pass_f1 and pass_leak

        print(f"\nConfiguration: {name}")
        print(f"  SYNTH-DEV Parity:    {s_par['match_rate']*100:.2f}% (Threshold: >={req_match*100:.1f}%) -> {'PASS' if pass_synth_par else 'FAIL'}")
        print(f"  IndoNLU-DEV Parity:  {i_par['match_rate']*100:.2f}% (Threshold: >={req_match*100:.1f}%) -> {'PASS' if pass_indo_par else 'FAIL'}")
        print(f"  SYNTH-DEV F1 Delta:  Strict={f1_strict_s_diff:.3f} pp, Partial={f1_part_s_diff:.3f} pp")
        print(f"  IndoNLU F1 Delta:    Strict={f1_strict_i_diff:.3f} pp, Partial={f1_part_i_diff:.3f} pp")
        print(f"  F1 Delta Gate (<=0.3 pp): {'PASS' if pass_f1 else 'FAIL'}")
        print(f"  Leakage Delta (leaked):   {leak_diff} ({s_met['fragment_leakage']['leaked']} vs {base_synth_metrics['fragment_leakage']['leaked']}) -> {'PASS' if pass_leak else 'FAIL'}")
        print(f"  OVERALL GATE:        {'PASSED' if all_pass else 'FAILED'}")

        return {
            "all_pass": all_pass,
            "pass_synth_parity": pass_synth_par,
            "pass_indo_parity": pass_indo_par,
            "pass_f1": pass_f1,
            "pass_leakage": pass_leak,
            "f1_strict_synth_diff_pp": f1_strict_s_diff,
            "f1_part_synth_diff_pp": f1_part_s_diff,
            "f1_strict_indo_diff_pp": f1_strict_i_diff,
            "f1_part_indo_diff_pp": f1_part_i_diff,
            "leak_diff": leak_diff,
        }

    gate_2a = check_gates("Step 2a (Shared Forward Pass)", step2a_synth_metrics, step2a_indo_metrics, parity_2a_synth, parity_2a_indo, require_100_percent=True)
    gate_2b = check_gates("Step 2b (Shared + threads=4 + inference_mode)", step2b_synth_metrics, step2b_indo_metrics, parity_2b_synth, parity_2b_indo, require_100_percent=True)
    gate_2c = check_gates("Step 2c (INT8 Quantization)", step2c_synth_metrics, step2c_indo_metrics, parity_2c_synth, parity_2c_indo, require_100_percent=False)

    # Save comprehensive report data
    report_data = {
        "cpu_info": cpu_info,
        "baseline": {
            "synth_metrics": base_synth_metrics,
            "indo_metrics": base_indo_metrics,
            "benchmarks": bench_baseline,
        },
        "step2a": {
            "synth_metrics": step2a_synth_metrics,
            "indo_metrics": step2a_indo_metrics,
            "parity_synth": parity_2a_synth,
            "parity_indo": parity_2a_indo,
            "gate": gate_2a,
            "benchmarks": bench_step2a,
        },
        "step2b": {
            "synth_metrics": step2b_synth_metrics,
            "indo_metrics": step2b_indo_metrics,
            "parity_synth": parity_2b_synth,
            "parity_indo": parity_2b_indo,
            "gate": gate_2b,
            "benchmarks": bench_step2b,
        },
        "step2c_int8": {
            "synth_metrics": step2c_synth_metrics,
            "indo_metrics": step2c_indo_metrics,
            "parity_synth": parity_2c_synth,
            "parity_indo": parity_2c_indo,
            "gate": gate_2c,
            "benchmarks": bench_step2c,
        },
    }

    out_file = ART / "latency_optimization_data.json"
    out_file.write_text(json.dumps(report_data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nArtifact saved to: {out_file}", flush=True)


if __name__ == "__main__":
    main()
