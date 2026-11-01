import logging
import threading
from typing import List, NamedTuple, Optional, Tuple

import torch
torch.set_num_threads(4)

logger = logging.getLogger("privacy_protection_api")

class PipelineChunk(NamedTuple):
    logits: torch.Tensor
    offsets: List[Tuple[int, int]]

class RequestPipelineCache(NamedTuple):
    sentence: str
    chunks: Tuple[PipelineChunk, ...]

_REQUEST_STATE = threading.local()
_INFERENCE_SEMAPHORE = threading.Semaphore(4)

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from presidio_analyzer import AnalyzerEngine, Pattern, PatternRecognizer, RecognizerResult
from presidio_analyzer.nlp_engine import NlpEngineProvider
from presidio_anonymizer import AnonymizerEngine
from presidio_anonymizer.entities import OperatorConfig
from spacy.language import Language

from person_postprocessing import postprocess_person_results

# =====================================================================
# 1. INISIALISASI APLIKASI FASTAPI + CORS
# =====================================================================
app = FastAPI(title="Privacy Protection API", version="1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://chatgpt.com",
        "https://chat.openai.com",
        "https://gemini.google.com",
        "https://claude.ai",
    ],
    allow_origin_regex=r"^chrome-extension://.*$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    allow_private_network=True,
)

# =====================================================================
# 2. KONFIGURASI NLP ENGINE
# =====================================================================
LANGUAGE = "id"
PERSON_MODEL = "cahya/bert-base-indonesian-NER"
PERSON_SCORE_THRESHOLD = 0.50
PERSON_AGGREGATION_STRATEGY = "max"
PERSON_MERGE_ADJACENT = True
PERSON_FILTER_LEXICAL_MENTIONS = True
PERSON_RECOVERY_THRESHOLD = 0.14

print("Menginisialisasi NLP Engine Presidio...")

try:
    from presidio_analyzer.nlp_engine import TransformersNlpEngine
    from presidio_analyzer.nlp_engine.ner_model_configuration import (
        NerModelConfiguration,
    )

    nlp_engine = TransformersNlpEngine(
        models=[
            {
                "lang_code": LANGUAGE,
                "model_name": {
                    "spacy": "xx_ent_wiki_sm",
                    "transformers": PERSON_MODEL,
                },
            }
        ],
        ner_model_configuration=NerModelConfiguration(
            aggregation_strategy=PERSON_AGGREGATION_STRATEGY,
            model_to_presidio_entity_mapping={
                "PER": "PERSON",
                "PERSON": "PERSON",
                "LOC": "LOCATION",
                "GPE": "LOCATION",
                "ORG": "ORGANIZATION",
            },
        ),
    )
    nlp_engine.load()
    PERSON_ENGINE = PERSON_MODEL
except Exception as exc:
    print(f"Transformer engine tidak tersedia ({exc}); fallback ke xx_ent_wiki_sm.")
    NLP_CONFIGURATION = {
        "nlp_engine_name": "spacy",
        "models": [
            {"lang_code": LANGUAGE, "model_name": "xx_ent_wiki_sm"},
        ],
    }
    nlp_engine = NlpEngineProvider(nlp_configuration=NLP_CONFIGURATION).create_engine()
    PERSON_ENGINE = "xx_ent_wiki_sm"

@Language.component("lowercase_lemmatizer")
def lowercase_lemmatizer(doc):
    for token in doc:
        token.lemma_ = token.text.lower()
    return doc


for nlp in nlp_engine.nlp.values():
    if (
        "lemmatizer" not in nlp.pipe_names
        and "lowercase_lemmatizer" not in nlp.pipe_names
    ):
        nlp.add_pipe("lowercase_lemmatizer", last=True)

analyzer = AnalyzerEngine(
    nlp_engine=nlp_engine,
    supported_languages=[LANGUAGE],
    default_score_threshold=0.0,
)

# =====================================================================
# 3. CUSTOM RECOGNIZERS INDONESIA
# =====================================================================
class NikRecognizer(PatternRecognizer):
    def __init__(self):
        super().__init__(
            supported_entity="ID_NIK",
            supported_language=LANGUAGE,
            name="IndonesianNikRecognizer",
            patterns=[
                Pattern(
                    name="nik_16_digit",
                    regex=r"\b\d{16}\b",
                    score=0.85,
                )
            ],
            context=["nik", "ktp", "nomor induk", "identitas"],
        )


class PhoneRecognizer(PatternRecognizer):
    def __init__(self):
        super().__init__(
            supported_entity="ID_PHONE",
            supported_language=LANGUAGE,
            name="IndonesianPhoneRecognizer",
            patterns=[
                Pattern(
                    name="phone_id_pattern",
                    regex=r"(?<![\w+])(?:\+62|62|0)[-\s.]?8[1-9](?:[-\s.]?\d){6,10}\b",
                    score=0.85,
                )
            ],
            context=["hp", "telepon", "nomor", "wa", "whatsapp"],
        )


class NpwpRecognizer(PatternRecognizer):
    def __init__(self):
        super().__init__(
            supported_entity="ID_NPWP",
            supported_language=LANGUAGE,
            name="IndonesianNpwpRecognizer",
            patterns=[
                Pattern(
                    name="npwp_old_15_digit",
                    regex=r"\b\d{2}\.\d{3}\.\d{3}\.\d{1}-\d{3}\.\d{3}\b",
                    score=0.85,
                ),
                Pattern(
                    name="npwp_new_16_digit",
                    regex=r"\b\d{16}\b",
                    score=0.60,
                ),
            ],
            context=["npwp", "pajak", "nomor pokok wajib pajak"],
        )


class AddressRecognizer(PatternRecognizer):
    def __init__(self):
        super().__init__(
            supported_entity="ID_ADDRESS",
            supported_language=LANGUAGE,
            name="IndonesianAddressRecognizer",
            patterns=[
                Pattern(
                    name="address_prefix_pattern",
                    regex=(
                        r"\b(?:Jl\.|Jalan|Gg\.|Gang|Blok)\s+"
                        r"[A-Za-z0-9](?:[A-Za-z0-9 .-]{0,78}[A-Za-z0-9])?"
                    ),
                    score=0.60,
                )
            ],
            context=[
                "rt",
                "rw",
                "kelurahan",
                "kecamatan",
                "kota",
                "kabupaten",
                "provinsi",
                "alamat",
                "domisili",
            ],
        )


for recognizer in (
    NikRecognizer(),
    PhoneRecognizer(),
    NpwpRecognizer(),
    AddressRecognizer(),
):
    analyzer.registry.add_recognizer(recognizer)

# =====================================================================
# 4. ANONYMIZER: PLACEHOLDER KURUNG SIKU
# =====================================================================
ENTITY_TYPES = [
    "PERSON",
    "EMAIL_ADDRESS",
    "ID_NIK",
    "ID_PHONE",
    "ID_NPWP",
    "ID_ADDRESS",
]

ANONYMIZER_OPERATORS = {
    entity: OperatorConfig("replace", {"new_value": f"[{entity}]"})
    for entity in ENTITY_TYPES
}

anonymizer = AnonymizerEngine()

# =====================================================================
# DATA MODELS (Request & Response API)
# =====================================================================
class PromptRequest(BaseModel):
    text: str


class DetectedEntity(BaseModel):
    entity_type: str
    entity_value: str
    start: int
    end: int
    score: float


class PromptResponse(BaseModel):
    original_text: str
    masked_text: str
    extracted_entities: List[DetectedEntity]

# =====================================================================
# HELPER: BERSIHKAN HASIL ANALISIS
# =====================================================================
FALSE_POSITIVE_PERSON_WORDS = {
    "halo",
    "hai",
    "hi",
    "selamat",
    "pagi",
    "siang",
    "sore",
    "malam",
    "saya",
    "aku",
    "kamu",
    "anda",
    "dia",
    "ia",
    "kami",
    "kita",
    "mereka",
    "kalian",
    "engkau",
    "gw",
    "gue",
    "gua",
    "lu",
    "elo",
    "loe",
    "sdr",
    "sdri",
    "yth",
    "dr",
    "prof",
    "h",
    "hj",
    "kak",
    "mr",
    "mrs",
    "ms",
    "miss",
    "tolong",
    "mohon",
    "silakan",
    "terima",
    "kasih",
}

ADMINISTRATIVE_WORDS = {
    "jl",
    "jalan",
    "gg",
    "gang",
    "blok",
    "rt",
    "rw",
    "kelurahan",
    "kecamatan",
    "kota",
    "kabupaten",
    "provinsi",
    "alamat",
    "domisili",
}

_HF_PIPE = None
_PER_INDICES = None
_ORG_LOC_INDICES = None


def _get_hf_pipe_components():
    global _HF_PIPE, _PER_INDICES, _ORG_LOC_INDICES
    if _HF_PIPE is None and PERSON_ENGINE == PERSON_MODEL:
        try:
            _HF_PIPE = nlp_engine.nlp[LANGUAGE].get_pipe("hf_token_pipe").hf_pipeline
            # Guard against out-of-bounds on long prompts
            _HF_PIPE.tokenizer.model_max_length = 512

            id2label = _HF_PIPE.model.config.id2label
            _PER_INDICES = [idx for idx, label in id2label.items() if "PER" in label]
            _ORG_LOC_INDICES = set(
                idx for idx, label in id2label.items()
                if "ORG" in label or "LOC" in label or "GPE" in label
            )

            # Hook pipeline forward pass to capture chunks in thread-local storage per request
            orig_forward = _HF_PIPE._forward

            def hooked_forward(model_inputs):
                out = orig_forward(model_inputs)
                active_text = getattr(_REQUEST_STATE, "active_text", None)
                if active_text is not None:
                    logits = out.get("logits")
                    offsets = out.get("offset_mapping")
                    if logits is not None and offsets is not None:
                        raw_offsets = offsets[0].tolist() if isinstance(offsets, torch.Tensor) else list(offsets[0])
                        chunk = PipelineChunk(logits=logits.detach(), offsets=raw_offsets)
                        collected = getattr(_REQUEST_STATE, "collected_chunks", None)
                        if collected is not None:
                            collected.append(chunk)
                return out

            _HF_PIPE._forward = hooked_forward
        except Exception as exc:
            logger.exception("Gagal menginisialisasi komponen HF pipeline: %s", type(exc).__name__)
            _HF_PIPE = False
    return _HF_PIPE, _PER_INDICES, _ORG_LOC_INDICES


def _spans_from_token_map(
    token_map: dict[tuple[int, int], float], recovery_threshold: float
) -> list[RecognizerResult]:
    """Helper to merge contiguous recovered tokens into entity spans."""
    if not token_map:
        return []

    sorted_tokens = sorted(token_map.items(), key=lambda x: x[0][0])
    spans = []
    curr = [sorted_tokens[0]]
    for t in sorted_tokens[1:]:
        (s, e), prob = t
        (curr_s, curr_e), curr_p = curr[-1]
        if s <= curr_e + 1:
            curr.append(t)
        else:
            span_start = curr[0][0][0]
            span_end = curr[-1][0][1]
            max_prob = max(x[1] for x in curr)
            spans.append((span_start, span_end, max_prob))
            curr = [t]
    if curr:
        span_start = curr[0][0][0]
        span_end = curr[-1][0][1]
        max_prob = max(x[1] for x in curr)
        spans.append((span_start, span_end, max_prob))

    recovered = []
    for start, end, max_per in spans:
        if max_per >= recovery_threshold:
            recovered.append(
                RecognizerResult(
                    entity_type="PERSON",
                    start=start,
                    end=end,
                    score=max(max_per, PERSON_SCORE_THRESHOLD),
                )
            )
    return recovered


def _recover_org_loc_candidates(text: str, recovery_threshold: float) -> list[RecognizerResult]:
    """Recover spans classified as ORG/LOC if their token-level PER probability >= recovery_threshold."""
    pipe, per_indices, org_loc_indices = _get_hf_pipe_components()
    if not pipe or not per_indices or recovery_threshold <= 0.0 or recovery_threshold >= 1.0:
        return []

    cache = getattr(_REQUEST_STATE, "cache", None)

    # Fast-Path: single chunk exactly matching active request text
    if cache is not None and cache.sentence == text and len(cache.chunks) == 1:
        chunk = cache.chunks[0]
        offsets = chunk.offsets
        logits = chunk.logits[0] if chunk.logits.dim() == 3 else chunk.logits
        probs = torch.softmax(logits, dim=-1)
        per_probs = probs[:, per_indices].sum(dim=-1).tolist()
        argmax_indices = logits.argmax(dim=-1).tolist()

        token_map = {}
        for i, (start, end) in enumerate(offsets):
            if start == end:
                continue
            if argmax_indices[i] in org_loc_indices:
                token_map[(start, end)] = per_probs[i]
        return _spans_from_token_map(token_map, recovery_threshold)

    # Multi-chunk cached path: prompt > 512 tokens with multiple recorded chunks
    if cache is not None and cache.sentence == text and len(cache.chunks) > 1:
        token_map = {}
        for chunk in cache.chunks:
            logits = chunk.logits[0] if chunk.logits.dim() == 3 else chunk.logits
            probs = torch.softmax(logits, dim=-1)
            per_probs = probs[:, per_indices].sum(dim=-1).tolist()
            argmax_indices = logits.argmax(dim=-1).tolist()
            for i, (start, end) in enumerate(chunk.offsets):
                if start == end:
                    continue
                if argmax_indices[i] in org_loc_indices:
                    key = (start, end)
                    token_map[key] = max(token_map.get(key, 0.0), per_probs[i])
        return _spans_from_token_map(token_map, recovery_threshold)

    # Fallback path (cache absent or standalone call without prior analyzer run)
    try:
        inputs = pipe.tokenizer(
            text,
            return_offsets_mapping=True,
            return_tensors="pt",
            truncation=True,
            max_length=512,
            return_overflowing_tokens=True,
            stride=64,
            padding=True,
        )
        num_chunks = len(inputs["input_ids"])
        token_map = {}
        with torch.no_grad():
            for k in range(num_chunks):
                chunk_input_ids = inputs["input_ids"][k : k + 1]
                chunk_attention_mask = inputs["attention_mask"][k : k + 1]
                outputs = pipe.model(input_ids=chunk_input_ids, attention_mask=chunk_attention_mask)
                logits = outputs.logits[0]
                probs = torch.softmax(logits, dim=-1)
                per_probs = probs[:, per_indices].sum(dim=-1).tolist()
                argmax_indices = logits.argmax(dim=-1).tolist()
                offsets = inputs["offset_mapping"][k].tolist()
                for i, (start, end) in enumerate(offsets):
                    if start == end:
                        continue
                    if argmax_indices[i] in org_loc_indices:
                        key = (start, end)
                        token_map[key] = max(token_map.get(key, 0.0), per_probs[i])
        return _spans_from_token_map(token_map, recovery_threshold)
    except Exception as exc:
        logger.exception("P3 recovery fallback exception: %s", type(exc).__name__)
        return []


def _is_false_positive_person(entity_type, value):
    if entity_type != "PERSON":
        return False

    words = value.strip().lower().rstrip(".,;:").split()
    if not words:
        return False

    if len(words) == 1 and words[0] in FALSE_POSITIVE_PERSON_WORDS:
        return True

    return words[0] in ADMINISTRATIVE_WORDS


def _clean_analysis_results(results, text):
    protected_spans = [
        (result.start, result.end)
        for result in results
        if result.entity_type != "PERSON"
    ]

    filtered_results = []
    for result in results:
        value = text[result.start : result.end]

        if _is_false_positive_person(result.entity_type, value):
            continue

        if result.entity_type != "PERSON":
            filtered_results.append(result)
            continue

        overlaps_protected = any(
            result.start < end and start < result.end
            for start, end in protected_spans
        )
        if not overlaps_protected:
            filtered_results.append(result)

    return filtered_results

# =====================================================================
# API ENDPOINT
# =====================================================================
@app.post("/sanitize", response_model=PromptResponse)
def sanitize_prompt(request: PromptRequest):
    # Initialize thread-local state for this request
    _REQUEST_STATE.active_text = request.text
    _REQUEST_STATE.collected_chunks = []
    _REQUEST_STATE.cache = None

    try:
        with _INFERENCE_SEMAPHORE, torch.inference_mode():
            analysis_results = analyzer.analyze(
                text=request.text,
                entities=ENTITY_TYPES,
                language=LANGUAGE,
                score_threshold=0.0,
            )

            # Atomically build immutable cache for this request
            collected = getattr(_REQUEST_STATE, "collected_chunks", [])
            _REQUEST_STATE.cache = RequestPipelineCache(
                sentence=request.text,
                chunks=tuple(collected),
            )

            if PERSON_RECOVERY_THRESHOLD > 0.0:
                recovered = _recover_org_loc_candidates(request.text, PERSON_RECOVERY_THRESHOLD)
                if recovered:
                    analysis_results = list(analysis_results) + recovered

        analysis_results = postprocess_person_results(
            analysis_results,
            request.text,
            PERSON_SCORE_THRESHOLD,
            merge_adjacent=PERSON_MERGE_ADJACENT,
            filter_lexical_mentions=PERSON_FILTER_LEXICAL_MENTIONS,
        )
        analysis_results = _clean_analysis_results(analysis_results, request.text)

        anonymized_result = anonymizer.anonymize(
            text=request.text,
            analyzer_results=analysis_results,
            operators=ANONYMIZER_OPERATORS,
        )

        extracted_entities = [
            DetectedEntity(
                entity_type=result.entity_type,
                entity_value=request.text[result.start : result.end],
                start=result.start,
                end=result.end,
                score=round(float(result.score), 4),
            )
            for result in sorted(analysis_results, key=lambda r: (r.start, r.end))
        ]

        return PromptResponse(
            original_text=request.text,
            masked_text=anonymized_result.text,
            extracted_entities=extracted_entities,
        )
    finally:
        _REQUEST_STATE.active_text = None
        _REQUEST_STATE.collected_chunks = None
        _REQUEST_STATE.cache = None


print(f"Sistem NLP siap! Engine PERSON: {PERSON_ENGINE}. Menunggu request...")
