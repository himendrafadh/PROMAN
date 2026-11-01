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
tokenizer = pipe.tokenizer
model = pipe.model
id2label = model.config.id2label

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

def run_v3_direct_batch(text: str, S: int = 500):
    segments = create_overlapping_segments(text, max_segment_size=S)
    seg_texts = [s[2] for s in segments]
    
    # 1. Regex recognizers on full text
    struct_results = api.analyzer.analyze(
        text=text,
        entities=["ID_NIK", "ID_PHONE", "ID_NPWP", "ID_ADDRESS", "EMAIL_ADDRESS"],
        language=api.LANGUAGE,
        score_threshold=0.0,
    )
    
    # 2. Tokenize segments in batch
    inputs = tokenizer(
        seg_texts,
        padding=True,
        truncation=True,
        max_length=512,
        return_offsets_mapping=True,
        return_tensors="pt"
    )
    
    # 3. Single batched forward pass
    with torch.inference_mode():
        outputs = model(input_ids=inputs["input_ids"], attention_mask=inputs["attention_mask"])
        logits_batch = outputs.logits
        probs_batch = torch.softmax(logits_batch, dim=-1)
        per_probs_batch = probs_batch[:, :, per_indices].sum(dim=-1)
        argmax_batch = logits_batch.argmax(dim=-1)
        
    candidates = list(struct_results)
    
    # Extract entities from logits
    for k, (seg_start, seg_end, seg_txt) in enumerate(segments):
        offsets_k = inputs["offset_mapping"][k].tolist()
        per_p_k = per_probs_batch[k].tolist()
        argmax_k = argmax_batch[k].tolist()
        
        # PER tokens (either argmax is PER or P3 recovered)
        token_map = {}
        for i, (tok_s, tok_e) in enumerate(offsets_k):
            if tok_s == tok_e:
                continue
            lbl = id2label[argmax_k[i]]
            # PER tokens
            if "PER" in lbl:
                candidates.append(
                    api.RecognizerResult(
                        entity_type="PERSON",
                        start=seg_start + tok_s,
                        end=seg_start + tok_e,
                        score=per_p_k[i],
                    )
                )
            elif argmax_k[i] in org_loc_indices and per_p_k[i] >= api.PERSON_RECOVERY_THRESHOLD:
                token_map[(tok_s, tok_e)] = per_p_k[i]
                
        # P3 recovery merge
        recovered_spans = api._spans_from_token_map(token_map, api.PERSON_RECOVERY_THRESHOLD)
        for r in recovered_spans:
            candidates.append(
                api.RecognizerResult(
                    entity_type="PERSON",
                    start=seg_start + r.start,
                    end=seg_start + r.end,
                    score=r.score,
                )
            )
            
    # 4. Postprocess & Deduplicate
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
    _ = run_v3_direct_batch(text_1000, S=500)

# Measure 30 runs
latencies = []
for _ in range(30):
    t0 = time.perf_counter()
    res_text, ents = run_v3_direct_batch(text_1000, S=500)
    latencies.append((time.perf_counter() - t0) * 1000)

latencies.sort()
print(f"Entities found: {ents}")
print(f"Latency for 1000 chars (Direct Batch): Median = {latencies[len(latencies)//2]:.2f} ms, p95 = {latencies[int(len(latencies)*0.95)]:.2f} ms, Mean = {sum(latencies)/len(latencies):.2f} ms")
