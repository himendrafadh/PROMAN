from typing import List

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from presidio_analyzer import AnalyzerEngine, Pattern, PatternRecognizer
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
    analysis_results = analyzer.analyze(
        text=request.text,
        entities=ENTITY_TYPES,
        language=LANGUAGE,
        score_threshold=0.0,
    )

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


print(f"Sistem NLP siap! Engine PERSON: {PERSON_ENGINE}. Menunggu request...")
