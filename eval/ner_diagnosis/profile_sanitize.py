"""Detailed profiling of /sanitize pipeline for 100, 500, and 1000 characters.
Measures time of each subcomponent across n>=100 iterations (warmup=10).
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path
import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import main as api

def make_prompts():
    p100 = "Mohon proses pendaftaran atas nama Siti Rahmawati dan kirimkan konfirmasi ke email pribadinya sekarang."
    p500 = (
        "Selamat pagi, kami ingin meminta konfirmasi terkait data pembaruan karyawan baru di sistem HR kami. "
        "Pertama, tolong verifikasi berkas milik Budi Santoso dan pastikan nomor identitas serta alamat domisili "
        "sudah tercatat dengan lengkap di basis data. Kedua, mohon cek kembali apakah laporan dari Dewi Lestari "
        "sudah diverifikasi oleh manajer divisi terkait sebelum akhir pekan ini. Semua pembaruan data harus dicatat "
        "secara rapi dan disinkronkan ke server utama agar tidak ada keterlambatan audit internal mendatang."
    )
    p100 = p100[:100].ljust(100, " ")
    p500 = p500[:500].ljust(500, " ")
    p1000 = (p500 + " " + p500)[:1000].ljust(1000, " ")
    return [("100_chars", p100), ("500_chars", p500), ("1000_chars", p1000)]

def profile():
    torch.set_num_threads(2)
    prompts = make_prompts()
    
    # Warmup
    print("Warmup 10 iterations...")
    for _, text in prompts:
        for _ in range(10):
            api.sanitize_prompt(api.PromptRequest(text=text))
            
    results = {}
    pipe, per_indices, org_loc_indices = api._get_hf_pipe_components()

    # We will hook or instrument each step
    # Specifically:
    # 1. Presidio nlp (which runs spacy and hf_token_pipe -> forward pass 1)
    # 2. Presidio recognizers (regex pattern recognizers)
    # 3. P3 recovery tokenization & forward pass 2 & span grouping
    # 4. Postprocessing P2 (postprocess_person_results)
    # 5. _clean_analysis_results
    # 6. Anonymizer
    # 7. Request/Response serialization
    
    n_runs = 100
    for label, text in prompts:
        print(f"\nProfiling {label} (length={len(text)}, n={n_runs})...")
        timings = {
            "e2e": [],
            "serialization_req": [],
            "presidio_nlp_spacy": [],
            "presidio_forward_pass_1": [],
            "presidio_recognizers_regex": [],
            "p3_tokenization": [],
            "p3_forward_pass_2": [],
            "p3_span_grouping": [],
            "postprocessing_p2": [],
            "clean_results": [],
            "anonymizer": [],
            "serialization_resp": [],
        }

        # To separate Presidio's forward pass 1 from spaCy overhead:
        # We can instrument pipe.model.forward
        forward_pass_times = []
        orig_forward = pipe.model.forward

        for run_idx in range(n_runs):
            t_total_start = time.perf_counter()

            # Serialization req
            t0 = time.perf_counter()
            req = api.PromptRequest(text=text)
            t_ser_req = time.perf_counter() - t0

            # Analyzer analyze breakdown
            # We instrument pipe.model to record forward passes
            call_records = []
            def instrumented_forward(*args, **kwargs):
                t_fwd_start = time.perf_counter()
                out = orig_forward(*args, **kwargs)
                call_records.append(time.perf_counter() - t_fwd_start)
                return out
            
            pipe.model.forward = instrumented_forward

            t_nlp_start = time.perf_counter()
            # In Presidio AnalyzerEngine.analyze:
            # 1. nlp_artifacts = self.nlp_engine.process_text(text, language)
            nlp_artifacts = api.analyzer.nlp_engine.process_text(req.text, api.LANGUAGE)
            t_nlp_end = time.perf_counter()

            t_rec_start = time.perf_counter()
            # 2. Recognizers
            # recognizer_results = []
            # for recognizer in all_recognizers: ...
            analysis_results = api.analyzer.analyze(
                text=req.text,
                entities=api.ENTITY_TYPES,
                language=api.LANGUAGE,
                score_threshold=0.0,
            )
            t_rec_end = time.perf_counter()

            # P3 recovery breakdown
            t_p3_tok_start = time.perf_counter()
            inputs = pipe.tokenizer(req.text, return_offsets_mapping=True, return_tensors="pt")
            offsets = inputs["offset_mapping"][0].tolist()
            t_p3_tok_end = time.perf_counter()

            t_p3_fwd_start = time.perf_counter()
            with torch.no_grad():
                outputs = pipe.model(input_ids=inputs["input_ids"], attention_mask=inputs["attention_mask"])
                logits = outputs.logits[0]
                probs = torch.softmax(logits, dim=-1)
            t_p3_fwd_end = time.perf_counter()

            t_p3_group_start = time.perf_counter()
            per_probs = probs[:, per_indices].sum(dim=-1).tolist()
            argmax_indices = logits.argmax(dim=-1).tolist()
            tokens = []
            for i, (start, end) in enumerate(offsets):
                if start == end:
                    continue
                if argmax_indices[i] in org_loc_indices:
                    tokens.append((start, end, per_probs[i]))

            spans = []
            if tokens:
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
                if max_per >= api.PERSON_RECOVERY_THRESHOLD:
                    recovered.append(
                        api.RecognizerResult(
                            entity_type="PERSON",
                            start=start,
                            end=end,
                            score=max(max_per, api.PERSON_SCORE_THRESHOLD),
                        )
                    )
            if recovered:
                analysis_results = list(analysis_results) + recovered
            t_p3_group_end = time.perf_counter()

            # Restore forward
            pipe.model.forward = orig_forward

            # Postprocessing P2
            t_post_start = time.perf_counter()
            analysis_results = api.postprocess_person_results(
                analysis_results,
                req.text,
                api.PERSON_SCORE_THRESHOLD,
                merge_adjacent=api.PERSON_MERGE_ADJACENT,
                filter_lexical_mentions=api.PERSON_FILTER_LEXICAL_MENTIONS,
            )
            t_post_end = time.perf_counter()

            # Clean results
            t_clean_start = time.perf_counter()
            analysis_results = api._clean_analysis_results(analysis_results, req.text)
            t_clean_end = time.perf_counter()

            # Anonymizer
            t_anon_start = time.perf_counter()
            anonymized_result = api.anonymizer.anonymize(
                text=req.text,
                analyzer_results=analysis_results,
                operators=api.ANONYMIZER_OPERATORS,
            )
            t_anon_end = time.perf_counter()

            # Response serialization
            t_resp_start = time.perf_counter()
            extracted_entities = [
                api.DetectedEntity(
                    entity_type=res.entity_type,
                    entity_value=req.text[res.start : res.end],
                    start=res.start,
                    end=res.end,
                    score=res.score,
                )
                for res in analysis_results
            ]
            response = api.PromptResponse(
                original_text=req.text,
                masked_text=anonymized_result.text,
                extracted_entities=extracted_entities,
            )
            _ = response.model_dump()
            t_resp_end = time.perf_counter()

            t_total_end = time.perf_counter()

            # Record
            timings["e2e"].append((t_total_end - t_total_start) * 1000)
            timings["serialization_req"].append(t_ser_req * 1000)
            # In process_text, call_records[0] is forward pass 1
            fwd1_time = call_records[0] if len(call_records) >= 1 else 0.0
            timings["presidio_forward_pass_1"].append(fwd1_time * 1000)
            timings["presidio_nlp_spacy"].append(max(0.0, (t_nlp_end - t_nlp_start - fwd1_time) * 1000))
            # Recognizer regex time = total analyze time minus nlp process_text
            timings["presidio_recognizers_regex"].append(max(0.0, (t_rec_end - t_rec_start - (t_nlp_end - t_nlp_start)) * 1000))
            timings["p3_tokenization"].append((t_p3_tok_end - t_p3_tok_start) * 1000)
            # call_records[1] is forward pass 2
            fwd2_time = call_records[1] if len(call_records) >= 2 else (t_p3_fwd_end - t_p3_fwd_start)
            timings["p3_forward_pass_2"].append(fwd2_time * 1000)
            timings["p3_span_grouping"].append((t_p3_group_end - t_p3_group_start) * 1000)
            timings["postprocessing_p2"].append((t_post_end - t_post_start) * 1000)
            timings["clean_results"].append((t_clean_end - t_clean_start) * 1000)
            timings["anonymizer"].append((t_anon_end - t_anon_start) * 1000)
            timings["serialization_resp"].append((t_resp_end - t_resp_start) * 1000)

        # Summary stats
        summary = {}
        for k, v in timings.items():
            arr = np.array(v)
            summary[k] = {
                "median_ms": float(np.median(arr)),
                "p95_ms": float(np.percentile(arr, 95)),
                "mean_ms": float(np.mean(arr)),
                "std_ms": float(np.std(arr)),
                "min_ms": float(np.min(arr)),
                "max_ms": float(np.max(arr)),
            }
        results[label] = {
            "char_length": len(text),
            "n_samples": n_runs,
            "forward_passes_per_request": 2,
            "components": summary,
        }
        print(f"  Total e2e: median={summary['e2e']['median_ms']:.2f} ms, p95={summary['e2e']['p95_ms']:.2f} ms")
        print(f"    - Forward Pass 1 (Presidio): median={summary['presidio_forward_pass_1']['median_ms']:.2f} ms")
        print(f"    - Forward Pass 2 (P3):       median={summary['p3_forward_pass_2']['median_ms']:.2f} ms")
        print(f"    - Total Model Forward Time:  median={summary['presidio_forward_pass_1']['median_ms'] + summary['p3_forward_pass_2']['median_ms']:.2f} ms ({((summary['presidio_forward_pass_1']['median_ms'] + summary['p3_forward_pass_2']['median_ms'])/summary['e2e']['median_ms'])*100:.1f}% of total e2e!)")
        print(f"    - Presidio spaCy/overhead:   median={summary['presidio_nlp_spacy']['median_ms']:.2f} ms")
        print(f"    - Presidio Regex patterns:   median={summary['presidio_recognizers_regex']['median_ms']:.2f} ms")
        print(f"    - P3 Tokenization:           median={summary['p3_tokenization']['median_ms']:.2f} ms")
        print(f"    - P3 Span Grouping:          median={summary['p3_span_grouping']['median_ms']:.2f} ms")
        print(f"    - Postprocessing P2:         median={summary['postprocessing_p2']['median_ms']:.2f} ms")
        print(f"    - Anonymizer Presidio:       median={summary['anonymizer']['median_ms']:.2f} ms")
        print(f"    - Serialization (Req+Resp):  median={summary['serialization_req']['median_ms'] + summary['serialization_resp']['median_ms']:.2f} ms")

    out_path = ROOT / "eval/ner_diagnosis/artifacts/profiling_results.json"
    out_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"\nProfiling results saved to {out_path}!")

if __name__ == "__main__":
    profile()
