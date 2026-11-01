import os
import sys
import time
from pathlib import Path

ROOT = Path(".").resolve()
sys.path[:0] = [str(ROOT), str(ROOT / "eval/ner_diagnosis")]

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

import torch
import main as api
from tune_s_long_dev import create_overlapping_segments, deduplicate_overlapping_results
from person_postprocessing import postprocess_person_results

pipe, per_indices, org_loc_indices = api._get_hf_pipe_components()

target_entities = ["EMAIL_ADDRESS", "ID_NIK", "ID_PHONE", "ID_NPWP", "ID_ADDRESS"]
recogs = [
    r for r in api.analyzer.registry.recognizers
    if any(e in target_entities for e in r.supported_entities)
]

text_1000 = (
    "Halo semuanya, nama saya Budi Santoso. Saya bekerja sebagai analis data di Jakarta. "
    "Setiap pagi saya berangkat menggunakan kereta dan tiba di kantor pada pukul delapan. "
    "Proyek utama kami adalah membangun sistem perlindungan data pribadi dan privasi prompt AI. "
    "Kemarin kami berdiskusi dengan Siti Rahma dari divisi kepatuhan mengenai standar keamanan. "
    "Siti Rahma menyarankan agar kami memastikan seluruh entitas sensitif tersanitasi dengan benar. "
    "Selain itu, kami juga berkoordinasi dengan Hendra Gunawan untuk integrasi API backend. "
    "Hendra Gunawan telah menyelesaikan modul validasi regex untuk nomor identitas kependudukan. "
    "Pertemuan ini sangat produktif dan menghasilkan rencana aksi yang jelas untuk minggu depan."
)

def run_pipe_segmented(text: str, S: int = 500):
    segments = create_overlapping_segments(text, max_segment_size=S)
    seg_texts = [s[2] for s in segments]
    
    # 1. Regex recognizers on full text (0.12 ms)
    struct_results = []
    for r in recogs:
        struct_results.extend(r.analyze(text=text, entities=target_entities))
        
    # 2. Batched pipe run on segments
    with torch.inference_mode():
        seg_preds = pipe(seg_texts, batch_size=len(seg_texts))
        if len(segments) == 1 and isinstance(seg_preds, dict):
            seg_preds = [seg_preds]
            
    candidates = list(struct_results)
    for (seg_start, seg_end, seg_txt), p_list in zip(segments, seg_preds):
        for ent in p_list:
            grp = ent.get("entity_group", ent.get("entity", ""))
            if grp in ("PER", "PERSON"):
                candidates.append(
                    api.RecognizerResult(
                        entity_type="PERSON",
                        start=seg_start + ent["start"],
                        end=seg_start + ent["end"],
                        score=float(ent["score"]),
                    )
                )
                
    analysis_results = postprocess_person_results(
        candidates,
        text,
        api.PERSON_SCORE_THRESHOLD,
        merge_adjacent=api.PERSON_MERGE_ADJACENT,
        filter_lexical_mentions=api.PERSON_FILTER_LEXICAL_MENTIONS,
    )
    analysis_results = deduplicate_overlapping_results(analysis_results)
    analysis_results = api._clean_analysis_results(analysis_results, text)
    
    anon = api.anonymizer.anonymize(
        text=text,
        analyzer_results=analysis_results,
        operators=api.ANONYMIZER_OPERATORS,
    )
    return anon.text, [text[r.start:r.end] for r in analysis_results]

# Warmup
for _ in range(5):
    _ = run_pipe_segmented(text_1000, S=500)

times = []
for _ in range(30):
    t0 = time.perf_counter()
    res_text, ents = run_pipe_segmented(text_1000, S=500)
    times.append((time.perf_counter() - t0) * 1000)

times.sort()
print(f"Entities found: {ents}")
print(f"Latency with batched pipe for 1000 chars: Median = {times[len(times)//2]:.2f} ms, p95 = {times[int(len(times)*0.95)]:.2f} ms, Mean = {sum(times)/len(times):.2f} ms")
