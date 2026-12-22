import logging
import threading
from collections import OrderedDict
from typing import Dict, List, NamedTuple, Optional, Tuple
import numpy as np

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

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from presidio_analyzer import AnalyzerEngine, EntityRecognizer, Pattern, PatternRecognizer, RecognizerResult
from presidio_analyzer.nlp_engine import NlpEngineProvider
from presidio_anonymizer import AnonymizerEngine
from presidio_anonymizer.entities import OperatorConfig
from spacy.language import Language

from person_postprocessing import postprocess_person_results
from prompt_segmentation import create_overlapping_segments, deduplicate_overlapping_results

import os
import re
import hashlib
import secrets
from pathlib import Path


def _load_dotenv_if_present() -> None:
    """Lightweight stdlib .env loader (never overrides existing environment variables)."""
    env_path = Path(__file__).resolve().parent / ".env"
    if not env_path.is_file():
        return
    try:
        for raw_line in env_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value
    except OSError:
        logger.warning("Failed to read .env file; continuing with process environment.")


_load_dotenv_if_present()

# Server binding and guard configuration (strict loopback by default; Docker sets PROMAN_HOST=0.0.0.0)
PROMAN_HOST = os.getenv("PROMAN_HOST", "127.0.0.1").strip() or "127.0.0.1"
PROMAN_PORT = int(os.getenv("PROMAN_PORT", "8000"))
PROMAN_MAX_BODY_BYTES = int(os.getenv("PROMAN_MAX_BODY_BYTES", "131072"))  # 128 KiB header guard

# Backend inference configuration: "onnx" or "pytorch"
INFERENCE_BACKEND = os.getenv("INFERENCE_BACKEND", "onnx").lower()
ONNX_INTRA_OP_THREADS = int(os.getenv("ONNX_INTRA_OP_THREADS", "8"))
ONNX_MODEL_PATH = Path(__file__).resolve().parent / "eval/ner_diagnosis/artifacts/onnx_models/bert_ner_fp32.onnx"
_ONNX_SESSION = None

LONG_PROMPT_CHAR_THRESHOLD = 500
MAX_SEGMENT_SIZE = 500

# =====================================================================
# 1. INISIALISASI APLIKASI FASTAPI + CORS + SECURITY MIDDLEWARE
# =====================================================================
# Strict CORS policy:
# - Never uses allow_origins=["*"] and never allows public web origins (ChatGPT/Claude/Gemini).
# - Default: explicit chrome-extension://<ID> whitelist via ALLOWED_EXTENSION_IDS.
# - Optional: PROMAN_ALLOW_ANY_EXTENSION=true enables ^chrome-extension://[a-z]{32}$
#   for unpacked extension reviewers using a different generated Chrome ID.
# - Optional: PROMAN_ALLOW_LOCAL_DEV=true allows localhost/127.0.0.1 for Locust/pytest browser dev.
ALLOWED_EXTENSION_IDS = [
    ext_id.strip()
    for ext_id in os.getenv("ALLOWED_EXTENSION_IDS", "aocfjkanlkpekijgbbdoecepmdogkfcc").split(",")
    if ext_id.strip()
]
ALLOWED_CORS_ORIGINS = [f"chrome-extension://{ext_id}" for ext_id in ALLOWED_EXTENSION_IDS]
PROMAN_ALLOW_ANY_EXTENSION = os.getenv("PROMAN_ALLOW_ANY_EXTENSION", "false").lower() in ("true", "1", "yes")
PROMAN_ALLOW_LOCAL_DEV = os.getenv("PROMAN_ALLOW_LOCAL_DEV", "false").lower() in ("true", "1", "yes")

_cors_regex_parts: List[str] = []
if PROMAN_ALLOW_ANY_EXTENSION:
    _cors_regex_parts.append(r"chrome-extension://[a-z]{32}")
if PROMAN_ALLOW_LOCAL_DEV:
    _cors_regex_parts.append(r"https?://(?:127\.0\.0\.1|localhost)(?::\d+)?")
ALLOWED_CORS_ORIGIN_REGEX = (
    rf"^(?:{'|'.join(_cors_regex_parts)})$" if _cors_regex_parts else None
)

app = FastAPI(title="PROMAN — AI Privacy Shield API", version="1.3.0")


@app.middleware("http")
async def security_guard_middleware(request: Request, call_next):
    """Header-only payload size guard, optional X-PROMAN-Token auth, and defensive headers.

    Never reads or logs HTTP request/response payloads.
    """
    # 1. Payload size guard via Content-Length header (complements PromptRequest max_length=20000)
    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            length_val = int(content_length)
        except ValueError:
            return JSONResponse(status_code=400, content={"detail": "Invalid Content-Length header"})
        if length_val < 0:
            return JSONResponse(status_code=400, content={"detail": "Invalid Content-Length header"})
        if length_val > PROMAN_MAX_BODY_BYTES:
            return JSONResponse(
                status_code=413,
                content={"detail": f"Request payload exceeds {PROMAN_MAX_BODY_BYTES} bytes limit"},
            )

    # 2. Optional shared token authentication (non-breaking: disabled when PROMAN_API_TOKEN is empty)
    expected_token = os.getenv("PROMAN_API_TOKEN", "").strip()
    if expected_token and request.method != "OPTIONS" and request.url.path != "/health":
        provided_token = request.headers.get("x-proman-token", "")
        if not provided_token or not secrets.compare_digest(provided_token, expected_token):
            return JSONResponse(
                status_code=401,
                content={"detail": "Invalid or missing X-PROMAN-Token header"},
            )

    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Cache-Control", "no-store")
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_CORS_ORIGINS,
    allow_origin_regex=ALLOWED_CORS_ORIGIN_REGEX,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "X-PROMAN-Token", "Accept"],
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
PERSON_EXPAND_WORD_BOUNDARY = os.getenv("PERSON_EXPAND_WORD_BOUNDARY", "true").lower() in ("true", "1", "yes")
PERSON_EXPAND_ADJACENT = os.getenv("PERSON_EXPAND_ADJACENT", "true").lower() in ("true", "1", "yes")
PERSON_TAU_EXPAND = float(os.getenv("PERSON_TAU_EXPAND", "0.02"))
PERSON_CONTEXT_TRIGGER = os.getenv("PERSON_CONTEXT_TRIGGER", "true").lower() in ("true", "1", "yes")
PERSON_TAU_CTX = float(os.getenv("PERSON_TAU_CTX", "0.08"))

NER_ENGINE = os.getenv("NER_ENGINE", "indobert").lower()
print(f"Menginisialisasi NLP Engine Presidio (NER_ENGINE={NER_ENGINE})...")

if NER_ENGINE == "spacy":
    print("NER_ENGINE=spacy: Menginisialisasi Presidio dengan spacy xx_ent_wiki_sm (tanpa fallback)...")
    NLP_CONFIGURATION = {
        "nlp_engine_name": "spacy",
        "models": [
            {"lang_code": LANGUAGE, "model_name": "xx_ent_wiki_sm"},
        ],
    }
    nlp_engine = NlpEngineProvider(nlp_configuration=NLP_CONFIGURATION).create_engine()
    PERSON_ENGINE = "xx_ent_wiki_sm"
else:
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
def is_valid_nik(raw_text: str) -> bool:
    """Validate Indonesian NIK (Nomor Induk Kependudukan).
    Matches v7 baseline behavior: exactly 16 numeric digits.
    For separated NIKs, strips space, dot, and dash separators first,
    then applies the exact same 16-digit v7 validation without additions.
    """
    digits = re.sub(r"[\s.-]", "", raw_text)
    return len(digits) == 16 and digits.isdigit()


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
                ),
                Pattern(
                    name="nik_4_4_4_4",
                    regex=r"\b\d{4}[ .-]?\d{4}[ .-]?\d{4}[ .-]?\d{4}\b",
                    score=0.85,
                ),
                Pattern(
                    name="nik_6_6_4",
                    regex=r"\b\d{6}[ .-]?\d{6}[ .-]?\d{4}\b",
                    score=0.85,
                ),
                Pattern(
                    name="nik_2_4_6_4",
                    regex=r"\b\d{2}[ .-]?\d{4}[ .-]?\d{6}[ .-]?\d{4}\b",
                    score=0.85,
                ),
            ],
            context=["nik", "ktp", "nomor induk", "identitas"],
        )

    def validate_result(self, pattern_text: str) -> bool:
        return is_valid_nik(pattern_text)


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


def is_valid_npwp(pattern_text: str) -> bool:
    digits = re.sub(r"[\s.-]", "", pattern_text)
    return digits.isdigit() and len(digits) in (15, 16)


class NpwpRecognizer(PatternRecognizer):
    def __init__(self):
        super().__init__(
            supported_entity="ID_NPWP",
            supported_language=LANGUAGE,
            name="IndonesianNpwpRecognizer",
            patterns=[
                Pattern(
                    name="npwp_15_digit",
                    regex=r"\b\d{2}[ .-]?\d{3}[ .-]?\d{3}[ .-]?\d{1}[ .-]?\d{3}[ .-]?\d{3}\b",
                    score=0.85,
                ),
                Pattern(
                    name="npwp_16_digit_separated",
                    regex=r"\b\d{4}[ .-]\d{4}[ .-]\d{4}[ .-]\d{4}\b",
                    score=0.60,
                ),
                Pattern(
                    name="npwp_new_16_digit",
                    regex=r"\b\d{16}\b",
                    score=0.60,
                ),
            ],
            context=[
                "npwp",
                "pajak",
                "nomor pokok wajib pajak",
                "wajib pajak",
                "faktur",
                "spt",
                "djp",
            ],
        )

    def validate_result(self, pattern_text: str) -> bool:
        return is_valid_npwp(pattern_text)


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


def luhn_checksum(card_number: str) -> bool:
    digits = [int(c) for c in card_number if c.isdigit()]
    if len(digits) < 13 or len(digits) > 19:
        return False
    checksum = 0
    reverse_digits = digits[::-1]
    for i, digit in enumerate(reverse_digits):
        if i % 2 == 1:
            doubled = digit * 2
            checksum += doubled - 9 if doubled > 9 else doubled
        else:
            checksum += digit
    return checksum % 10 == 0


class IndonesianCreditCardRecognizer(PatternRecognizer):
    def __init__(self, **kwargs):
        super().__init__(
            supported_entity="CREDIT_CARD",
            supported_language=LANGUAGE,
            name=kwargs.get("name", "IndonesianCreditCardRecognizer"),
            patterns=[
                Pattern(
                    name="credit_card_standard",
                    regex=r"\b(?:4[0-9]{12}(?:[0-9]{3})?|5[1-5][0-9]{14}|6(?:011|5[0-9]{2})[0-9]{12}|(?:2131|1800|35\d{3})\d{11}|(?:\d{4}[ -]?){3}\d{4})\b",
                    score=0.85,
                ),
                Pattern(
                    name="credit_card_amex",
                    regex=r"\b3[47]\d{2}(?:[ -]?\d{6}[ -]?\d{5}|\d{11})\b",
                    score=0.85,
                ),
                Pattern(
                    name="credit_card_diners",
                    regex=r"\b3(?:0[0-5]|[68]\d)\d(?:[ -]?\d{6}[ -]?\d{4}|\d{10})\b",
                    score=0.85,
                ),
            ],
            context=["kartu", "kredit", "credit", "card", "visa", "mastercard", "amex", "diners", "cvv", "cc", "debit", "nomor kartu", "pembayaran"],
        )

    def validate_result(self, pattern_text: str) -> bool:
        return luhn_checksum(pattern_text)


CreditCardRecognizer = IndonesianCreditCardRecognizer


class ApiKeyRecognizer(PatternRecognizer):
    def __init__(self):
        super().__init__(
            supported_entity="API_KEY",
            supported_language=LANGUAGE,
            name="IndonesianApiKeyRecognizer",
            patterns=[
                Pattern(name="api_key_sk", regex=r"\bsk-[A-Za-z0-9_-]{20,}\b", score=0.95),
                Pattern(name="api_key_aiza", regex=r"\bAIza[0-9A-Za-z_-]{35}\b", score=0.95),
                Pattern(name="api_key_github", regex=r"\bgh[pousr]_[A-Za-z0-9_]{36,}\b", score=0.95),
                Pattern(name="api_key_slack", regex=r"\bxox[bpar]-[0-9A-Za-z-]{10,}\b", score=0.95),
                Pattern(name="api_key_jwt", regex=r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b", score=0.95),
                Pattern(name="api_key_aws", regex=r"\bAKIA[0-9A-Z]{16}\b", score=0.95),
                Pattern(name="api_key_bearer", regex=r"\b(?:Bearer\s+)[A-Za-z0-9_\-\.]{20,}\b", score=0.95),
            ],
            context=["api", "key", "token", "secret", "bearer", "auth", "credential", "apikey"],
        )


def _compile_valid_pattern(name: str, regex: str, score: float = 0.95) -> Optional[Pattern]:
    try:
        re.compile(regex)
    except re.error as exc:
        logger.warning("Pola regex CUSTOM_SECRET_PATTERNS tidak valid (%s), dilewati.", type(exc).__name__)
        return None
    return Pattern(name=name, regex=regex, score=score)


def _parse_custom_secret_patterns(raw: Optional[str] = None) -> List[Pattern]:
    if raw is None:
        raw = os.getenv("CUSTOM_SECRET_PATTERNS", "").strip()
    else:
        raw = raw.strip()
    if not raw:
        return []
    patterns: List[Pattern] = []
    if raw.startswith("[") and raw.endswith("]"):
        try:
            import json
            items = json.loads(raw)
            if isinstance(items, list):
                for i, item in enumerate(items):
                    if isinstance(item, str) and item.strip():
                        pat = _compile_valid_pattern(f"custom_secret_{i+1}", item.strip(), 0.95)
                        if pat is not None:
                            patterns.append(pat)
                    elif isinstance(item, dict) and isinstance(item.get("regex"), str) and item["regex"].strip():
                        pat = _compile_valid_pattern(
                            str(item.get("name", f"custom_secret_{i+1}")),
                            item["regex"],
                            float(item.get("score", 0.95)),
                        )
                        if pat is not None:
                            patterns.append(pat)
                return patterns
        except Exception as e:
            logger.warning("Gagal mem-parsing CUSTOM_SECRET_PATTERNS sebagai JSON: %s", type(e).__name__)

    for i, part in enumerate(raw.split(",")):
        clean = part.strip()
        if clean:
            pat = _compile_valid_pattern(f"custom_secret_{i+1}", clean, 0.95)
            if pat is not None:
                patterns.append(pat)
    return patterns


class EnterpriseSecretRecognizer(PatternRecognizer):
    """Recognizer kustom untuk mendeteksi kredensial/rahasia perusahaan berdasarkan pola regex dinamis."""

    def __init__(self, **kwargs):
        self._lock = threading.Lock()
        self._cached_env: Optional[str] = None
        self._cached_compiled: Tuple[Tuple[str, re.Pattern, float], ...] = ()
        super().__init__(
            supported_entity="API_KEY",
            supported_language=LANGUAGE,
            name=kwargs.get("name", "EnterpriseSecretRecognizer"),
            patterns=[Pattern(name="enterprise_secret_none", regex=r"(?!)", score=0.0)],
            context=["api", "key", "token", "secret", "bearer", "auth", "credential", "corp", "internal"],
        )

    def _get_compiled_patterns(self) -> Tuple[Tuple[str, re.Pattern, float], ...]:
        current_env = os.getenv("CUSTOM_SECRET_PATTERNS", "").strip()
        with self._lock:
            if current_env != self._cached_env:
                self._cached_env = current_env
                compiled: List[Tuple[str, re.Pattern, float]] = []
                if current_env:
                    flags = self.global_regex_flags or (re.DOTALL | re.MULTILINE | re.IGNORECASE)
                    for pat in _parse_custom_secret_patterns(current_env):
                        try:
                            compiled.append((pat.name, re.compile(pat.regex, flags=flags), float(pat.score)))
                        except re.error as exc:
                            logger.warning("Pola regex CUSTOM_SECRET_PATTERNS tidak valid (%s), dilewati.", type(exc).__name__)
                self._cached_compiled = tuple(compiled)
            return self._cached_compiled

    def analyze(self, text: str, entities: List[str], nlp_artifacts=None) -> List[RecognizerResult]:
        if "API_KEY" not in entities or not text:
            return []
        compiled_patterns = self._get_compiled_patterns()
        if not compiled_patterns:
            return []

        results: List[RecognizerResult] = []
        for pat_name, regex_obj, score in compiled_patterns:
            try:
                for match in regex_obj.finditer(text):
                    start, end = match.span()
                    if start == end:
                        continue
                    description = self.build_regex_explanation(
                        self.name,
                        pat_name,
                        regex_obj.pattern,
                        score,
                        None,
                        regex_obj.flags,
                    )
                    results.append(
                        RecognizerResult(
                            entity_type="API_KEY",
                            start=start,
                            end=end,
                            score=score,
                            analysis_explanation=description,
                            recognition_metadata={
                                RecognizerResult.RECOGNIZER_NAME_KEY: self.name,
                                RecognizerResult.RECOGNIZER_IDENTIFIER_KEY: self.id,
                            },
                        )
                    )
            except Exception as exc:
                logger.warning("Gagal menjalankan EnterpriseSecretRecognizer (%s): %s", pat_name, type(exc).__name__)
        return EntityRecognizer.remove_duplicates(results)


ENABLE_DETECT_SECRETS = os.getenv("ENABLE_DETECT_SECRETS", "true").lower() in ("true", "1", "yes")


class DetectSecretsRecognizer(EntityRecognizer):
    """Integrasi plugin regex detect-secrets v1.5.0 pada jalur rahasia (API_KEY)."""

    def __init__(self):
        super().__init__(
            supported_entities=["API_KEY"],
            supported_language=LANGUAGE,
            name="DetectSecretsRecognizer",
        )
        self.plugins = []
        try:
            from detect_secrets.plugins.aws import AWSKeyDetector
            from detect_secrets.plugins.github_token import GitHubTokenDetector
            from detect_secrets.plugins.slack import SlackDetector
            from detect_secrets.plugins.stripe import StripeDetector
            from detect_secrets.plugins.jwt import JwtTokenDetector
            from detect_secrets.plugins.private_key import PrivateKeyDetector
            from detect_secrets.plugins.openai import OpenAIDetector
            from detect_secrets.plugins.discord import DiscordBotTokenDetector
            from detect_secrets.plugins.gitlab_token import GitLabTokenDetector
            from detect_secrets.plugins.sendgrid import SendGridDetector
            from detect_secrets.plugins.telegram_token import TelegramBotTokenDetector
            from detect_secrets.plugins.twilio import TwilioKeyDetector
            from detect_secrets.plugins.pypi_token import PypiTokenDetector
            from detect_secrets.plugins.npm import NpmDetector
            from detect_secrets.plugins.mailchimp import MailchimpDetector
            from detect_secrets.plugins.square_oauth import SquareOAuthDetector
            from detect_secrets.plugins.artifactory import ArtifactoryDetector
            from detect_secrets.plugins.azure_storage_key import AzureStorageKeyDetector
            from detect_secrets.plugins.ibm_cloud_iam import IbmCloudIamDetector
            from detect_secrets.plugins.ibm_cos_hmac import IbmCosHmacDetector

            self.plugins = [
                AWSKeyDetector(),
                GitHubTokenDetector(),
                SlackDetector(),
                StripeDetector(),
                JwtTokenDetector(),
                PrivateKeyDetector(),
                OpenAIDetector(),
                DiscordBotTokenDetector(),
                GitLabTokenDetector(),
                SendGridDetector(),
                TelegramBotTokenDetector(),
                TwilioKeyDetector(),
                PypiTokenDetector(),
                NpmDetector(),
                MailchimpDetector(),
                SquareOAuthDetector(),
                ArtifactoryDetector(),
                AzureStorageKeyDetector(),
                IbmCloudIamDetector(),
                IbmCosHmacDetector(),
            ]
        except Exception as e:
            logger.warning("Gagal menginisialisasi plugin detect-secrets: %s", e)

    def analyze(self, text: str, entities: List[str], nlp_artifacts=None) -> List[RecognizerResult]:
        if not ENABLE_DETECT_SECRETS:
            return []
        if "API_KEY" not in entities:
            return []
        if not text or not self.plugins:
            return []

        results = []
        seen_spans = set()

        for plugin in self.plugins:
            try:
                for secret in plugin.analyze_string(text):
                    if not secret or len(secret) < 8:
                        continue
                    start_search = 0
                    while True:
                        idx = text.find(secret, start_search)
                        if idx == -1:
                            break
                        end_idx = idx + len(secret)
                        span = (idx, end_idx)
                        if span not in seen_spans:
                            seen_spans.add(span)
                            results.append(
                                RecognizerResult(
                                    entity_type="API_KEY",
                                    start=idx,
                                    end=end_idx,
                                    score=0.95,
                                )
                            )
                        start_search = end_idx
            except Exception:
                continue

        return results


for recognizer in (
    NikRecognizer(),
    PhoneRecognizer(),
    NpwpRecognizer(),
    AddressRecognizer(),
    IndonesianCreditCardRecognizer(),
    ApiKeyRecognizer(),
    EnterpriseSecretRecognizer(),
    DetectSecretsRecognizer(),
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
    "CREDIT_CARD",
    "API_KEY",
]

ANONYMIZER_OPERATORS = {
    entity: OperatorConfig("replace", {"new_value": f"[{entity}]"})
    for entity in ENTITY_TYPES
}

anonymizer = AnonymizerEngine()

TYPE_PREFIX_MAP = {
    "PERSON": "PERSON",
    "EMAIL_ADDRESS": "EMAIL",
    "ID_NIK": "NIK",
    "ID_PHONE": "PHONE",
    "ID_NPWP": "NPWP",
    "ID_ADDRESS": "ADDRESS",
    "CREDIT_CARD": "CARD",
    "API_KEY": "APIKEY",
}


def anonymize_text_with_numbered_placeholders(
    text: str,
    analysis_results: List[RecognizerResult],
) -> Tuple[str, Dict[str, str]]:
    """
    Anonymize text by replacing detected entities with typed, numbered placeholders:
    - Numbered per entity type (1-indexed, e.g. {{PERSON_1}}, {{PERSON_2}}, {{EMAIL_1}}).
    - Consistent for identical entity values (case-insensitive) within the same entity type.
    - Preserves detection spans untouched; resolves overlapping spans by score and length.
    - Returns (masked_text, placeholder_map).
    """
    if not text or not analysis_results:
        return text, {}

    # Sort candidates by (start ascending, -span_length descending, -score descending)
    sorted_candidates = sorted(
        analysis_results,
        key=lambda r: (r.start, -(r.end - r.start), -float(r.score)),
    )

    # Merge overlapping/adjacent spans into union intervals so no characters from detected entities leak
    merged_spans: List[RecognizerResult] = []
    for cand in sorted_candidates:
        if not merged_spans:
            merged_spans.append(cand)
            continue
        prev = merged_spans[-1]
        if cand.start < prev.end:
            # Overlapping span: compute union interval [min_start, max_end]
            u_start = min(prev.start, cand.start)
            u_end = max(prev.end, cand.end)
            # Pick best type: higher score; if tied, structured entity over PERSON
            if cand.score > prev.score:
                best_type = cand.entity_type
                best_score = cand.score
            elif prev.score > cand.score:
                best_type = prev.entity_type
                best_score = prev.score
            else:
                best_type = prev.entity_type if prev.entity_type != "PERSON" else cand.entity_type
                best_score = prev.score
            merged_spans[-1] = RecognizerResult(best_type, u_start, u_end, best_score)
        else:
            merged_spans.append(cand)

    merged_spans.sort(key=lambda r: r.start)

    type_counters: Dict[str, int] = {}
    seen_entities: Dict[Tuple[str, str], str] = {}
    placeholder_map: Dict[str, str] = {}
    replacements: List[Tuple[int, int, str]] = []

    for res in merged_spans:
        ptype = TYPE_PREFIX_MAP.get(res.entity_type, res.entity_type.removeprefix("ID_"))
        original_val = text[res.start : res.end]
        norm_key = (ptype, original_val.strip().lower())

        if norm_key not in seen_entities:
            type_counters[ptype] = type_counters.get(ptype, 0) + 1
            num = type_counters[ptype]
            placeholder = f"{{{{{ptype}_{num}}}}}"
            seen_entities[norm_key] = placeholder
            placeholder_map[placeholder] = original_val
        else:
            placeholder = seen_entities[norm_key]

        replacements.append((res.start, res.end, placeholder))

    pieces: List[str] = []
    last_idx = 0
    for start, end, placeholder in replacements:
        pieces.append(text[last_idx:start])
        pieces.append(placeholder)
        last_idx = end
    pieces.append(text[last_idx:])
    masked_text = "".join(pieces)

    return masked_text, placeholder_map

STRUCTURED_ENTITIES = [e for e in ENTITY_TYPES if e != "PERSON"]
_STRUCTURED_RECOGNIZERS = [
    r for r in analyzer.registry.recognizers
    if any(e in STRUCTURED_ENTITIES for e in r.supported_entities)
]

# =====================================================================
# DATA MODELS (Request & Response API)
# =====================================================================
class PromptRequest(BaseModel):
    text: str = Field(..., max_length=20000)
    conversation_id: Optional[str] = None


class DetectedEntity(BaseModel):
    entity_type: str
    entity_value: str
    start: int
    end: int
    score: float


class PolicyAction(BaseModel):
    entity_type: str
    action: str  # "mask" | "block" | "warn"


class PromptResponse(BaseModel):
    original_text: str
    masked_text: str
    extracted_entities: List[DetectedEntity]
    placeholder_map: Dict[str, str] = {}
    mapping: Dict[str, str] = {}
    policy_actions: List[PolicyAction] = []
    warnings: List[str] = []
    blocked: bool = False
    block_reason: Optional[str] = None


_AUDIT_LOCK = threading.RLock()
_AUDIT_STATS = {
    "total_requests": 0,
    "blocked_requests": 0,
    "entity_counts": {},
    "by_conversation": OrderedDict(),
}

POLICY_ACTIONS_CONFIG = {
    "PERSON": os.getenv("POLICY_PERSON", "mask"),
    "EMAIL_ADDRESS": os.getenv("POLICY_EMAIL", "mask"),
    "ID_NIK": os.getenv("POLICY_NIK", "mask"),
    "ID_PHONE": os.getenv("POLICY_PHONE", "mask"),
    "ID_NPWP": os.getenv("POLICY_NPWP", "mask"),
    "ID_ADDRESS": os.getenv("POLICY_ADDRESS", "mask"),
    "CREDIT_CARD": os.getenv("POLICY_CREDIT_CARD", "mask"),
    "API_KEY": os.getenv("POLICY_API_KEY", "block"),
}


def hash_conversation_id(raw_id: str) -> str:
    """Non-reversible 8-character cryptographic hex digest of conversation ID.
    Uses SHA-256 truncated to 8 hex characters (32 bits of entropy) with salt 'aips_conv_'
    to guarantee zero PII or raw session UUID is retained in audit logs."""
    salted = f"aips_conv_{raw_id}".encode("utf-8")
    return hashlib.sha256(salted).hexdigest()[:8]


MAX_CONVERSATION_STATS = 5000


def _record_audit_stats(entity_types: List[str], conversation_id: Optional[str] = None, blocked: bool = False):
    with _AUDIT_LOCK:
        _AUDIT_STATS["total_requests"] += 1
        if blocked:
            _AUDIT_STATS["blocked_requests"] += 1
        for etype in entity_types:
            _AUDIT_STATS["entity_counts"][etype] = _AUDIT_STATS["entity_counts"].get(etype, 0) + 1
        if conversation_id:
            conv_hash = hash_conversation_id(conversation_id)
            by_conv = _AUDIT_STATS["by_conversation"]
            if conv_hash in by_conv:
                by_conv.move_to_end(conv_hash)
            elif len(by_conv) >= MAX_CONVERSATION_STATS:
                by_conv.popitem(last=False)
            conv_counts = by_conv.setdefault(conv_hash, {})
            for etype in entity_types:
                conv_counts[etype] = conv_counts.get(etype, 0) + 1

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
    global _HF_PIPE, _PER_INDICES, _ORG_LOC_INDICES, _ONNX_SESSION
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

            # Initialize ONNX session if configured
            if INFERENCE_BACKEND == "onnx":
                if ONNX_MODEL_PATH.exists():
                    try:
                        import onnxruntime as ort
                        sess_opts = ort.SessionOptions()
                        sess_opts.intra_op_num_threads = ONNX_INTRA_OP_THREADS
                        sess_opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
                        _ONNX_SESSION = ort.InferenceSession(str(ONNX_MODEL_PATH), sess_opts, providers=["CPUExecutionProvider"])
                        logger.info("ONNX Runtime session loaded successfully (threads=%d).", ONNX_INTRA_OP_THREADS)
                    except Exception as ort_err:
                        logger.warning("Gagal memuat ONNX session (%s); fallback ke PyTorch.", ort_err)
                        _ONNX_SESSION = None
                else:
                    logger.warning("ONNX model path %s tidak ditemukan; fallback ke PyTorch.", ONNX_MODEL_PATH)
                    _ONNX_SESSION = None

            # Hook pipeline forward pass to capture chunks in thread-local storage per request
            orig_forward = _HF_PIPE._forward

            def hooked_forward(model_inputs):
                if _ONNX_SESSION is not None and INFERENCE_BACKEND == "onnx":
                    special_tokens_mask = model_inputs.pop("special_tokens_mask")
                    offset_mapping = model_inputs.pop("offset_mapping", None)
                    sentence = model_inputs.pop("sentence")
                    is_last = model_inputs.pop("is_last")
                    word_ids = model_inputs.pop("word_ids", None)
                    word_to_chars_map = model_inputs.pop("word_to_chars_map", None)

                    ort_inputs = {
                        "input_ids": model_inputs["input_ids"].numpy(),
                        "attention_mask": model_inputs["attention_mask"].numpy(),
                        "token_type_ids": (
                            model_inputs["token_type_ids"].numpy()
                            if "token_type_ids" in model_inputs
                            else np.zeros_like(model_inputs["input_ids"].numpy())
                        ),
                    }
                    ort_logits = _ONNX_SESSION.run(None, ort_inputs)[0]
                    logits = torch.from_numpy(ort_logits)

                    out = {
                        "logits": logits,
                        "special_tokens_mask": special_tokens_mask,
                        "offset_mapping": offset_mapping,
                        "sentence": sentence,
                        "is_last": is_last,
                        "word_ids": word_ids,
                        "word_to_chars_map": word_to_chars_map,
                        **model_inputs,
                    }
                else:
                    out = orig_forward(model_inputs)

                active_text = getattr(_REQUEST_STATE, "active_text", None)
                if active_text is not None:
                    logits = out.get("logits")
                    offsets = out.get("offset_mapping")
                    if logits is not None and offsets is not None:
                        batch_size = logits.shape[0] if logits.dim() >= 2 else 1
                        collected = getattr(_REQUEST_STATE, "collected_chunks", None)
                        if collected is not None:
                            for b in range(batch_size):
                                b_logits = logits[b : b + 1] if logits.dim() == 3 else logits
                                b_offsets = offsets[b].tolist() if isinstance(offsets, torch.Tensor) else list(offsets[b])
                                chunk = PipelineChunk(logits=b_logits.detach(), offsets=b_offsets)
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


def _extract_token_per_map(
    chunks: list[PipelineChunk],
    per_indices: list[int],
    offset_base: int = 0,
) -> list[tuple[int, int, float]]:
    token_per_map = []
    for chunk in chunks:
        logits = chunk.logits[0] if chunk.logits.dim() == 3 else chunk.logits
        probs = torch.softmax(logits, dim=-1)
        per_probs = probs[:, per_indices].sum(dim=-1).tolist()
        for i, (tok_s, tok_e) in enumerate(chunk.offsets):
            if tok_s < tok_e:
                token_per_map.append((offset_base + tok_s, offset_base + tok_e, per_probs[i]))
    return token_per_map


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
    # 1. Disambiguate exact span collisions between CREDIT_CARD, ID_NIK, and ID_NPWP
    cleaned = []
    nik_spans = {(r.start, r.end): r for r in results if r.entity_type == "ID_NIK"}
    npwp_spans = {(r.start, r.end): r for r in results if r.entity_type == "ID_NPWP"}
    card_spans = {(r.start, r.end): r for r in results if r.entity_type == "CREDIT_CARD"}

    for r in results:
        span = (r.start, r.end)
        prefix = text[max(0, r.start - 60):r.start].lower()
        card_clue = bool(re.search(r"\b(?:kartu|kredit|credit|card|visa|mastercard|debit|cvv|exp)\b", prefix))
        nik_clue = bool(re.search(r"\b(?:nik|ktp|identitas|induk)\b", prefix))
        npwp_clue = bool(re.search(r"\b(?:npwp|pajak|faktur|spt|djp)\b", prefix))

        conflicting_types = [
            t for t, s in [("CREDIT_CARD", card_spans), ("ID_NPWP", npwp_spans), ("ID_NIK", nik_spans)]
            if span in s
        ]
        if len(conflicting_types) > 1:
            if card_clue and "CREDIT_CARD" in conflicting_types:
                if r.entity_type == "CREDIT_CARD":
                    cleaned.append(r)
            elif npwp_clue and not nik_clue and "ID_NPWP" in conflicting_types:
                if r.entity_type == "ID_NPWP":
                    cleaned.append(r)
            elif "ID_NIK" in conflicting_types:
                if r.entity_type == "ID_NIK":
                    cleaned.append(r)
            else:
                cleaned.append(r)
        else:
            cleaned.append(r)

    results = cleaned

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

    dedup = []
    seen = set()
    for r in filtered_results:
        key = (r.entity_type, r.start, r.end)
        if key not in seen:
            seen.add(key)
            dedup.append(r)
    return dedup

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
        # 1. Short prompt path (<= LONG_PROMPT_CHAR_THRESHOLD)
        if len(request.text) <= LONG_PROMPT_CHAR_THRESHOLD:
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

            pipe, per_indices, org_loc_indices = _get_hf_pipe_components()
            token_per_map = _extract_token_per_map(collected, per_indices) if per_indices else []

            analysis_results = postprocess_person_results(
                analysis_results,
                request.text,
                PERSON_SCORE_THRESHOLD,
                merge_adjacent=PERSON_MERGE_ADJACENT,
                filter_lexical_mentions=PERSON_FILTER_LEXICAL_MENTIONS,
                token_per_map=token_per_map,
                expand_word_boundary=PERSON_EXPAND_WORD_BOUNDARY,
                expand_adjacent=PERSON_EXPAND_ADJACENT,
                tau_expand=PERSON_TAU_EXPAND,
                context_trigger=PERSON_CONTEXT_TRIGGER,
                tau_ctx=PERSON_TAU_CTX,
            )
            analysis_results = _clean_analysis_results(analysis_results, request.text)

        else:
            # 2. Long prompt path (> LONG_PROMPT_CHAR_THRESHOLD) with sentence segmentation
            segments = create_overlapping_segments(request.text, max_segment_size=MAX_SEGMENT_SIZE)

            if len(segments) <= 1:
                with _INFERENCE_SEMAPHORE, torch.inference_mode():
                    analysis_results = analyzer.analyze(
                        text=request.text,
                        entities=ENTITY_TYPES,
                        language=LANGUAGE,
                        score_threshold=0.0,
                    )
                    collected = getattr(_REQUEST_STATE, "collected_chunks", [])
                    _REQUEST_STATE.cache = RequestPipelineCache(
                        sentence=request.text,
                        chunks=tuple(collected),
                    )
                    if PERSON_RECOVERY_THRESHOLD > 0.0:
                        recovered = _recover_org_loc_candidates(request.text, PERSON_RECOVERY_THRESHOLD)
                        if recovered:
                            analysis_results = list(analysis_results) + recovered
                pipe, per_indices, org_loc_indices = _get_hf_pipe_components()
                token_per_map = _extract_token_per_map(collected, per_indices) if per_indices else []
                analysis_results = postprocess_person_results(
                    analysis_results,
                    request.text,
                    PERSON_SCORE_THRESHOLD,
                    merge_adjacent=PERSON_MERGE_ADJACENT,
                    filter_lexical_mentions=PERSON_FILTER_LEXICAL_MENTIONS,
                    token_per_map=token_per_map,
                    expand_word_boundary=PERSON_EXPAND_WORD_BOUNDARY,
                    expand_adjacent=PERSON_EXPAND_ADJACENT,
                    tau_expand=PERSON_TAU_EXPAND,
                    context_trigger=PERSON_CONTEXT_TRIGGER,
                    tau_ctx=PERSON_TAU_CTX,
                )
                analysis_results = _clean_analysis_results(analysis_results, request.text)
            else:
                # A. Run structured regex recognizers on FULL TEXT
                structured_results = []
                for r in _STRUCTURED_RECOGNIZERS:
                    structured_results.extend(r.analyze(text=request.text, entities=STRUCTURED_ENTITIES))

                # B. Run batched NER on overlapping segments
                seg_texts = [s[2] for s in segments]
                pipe, per_indices, org_loc_indices = _get_hf_pipe_components()

                candidates = list(structured_results)
                if pipe:
                    safe_batch_size = min(len(seg_texts), 16)
                    with _INFERENCE_SEMAPHORE, torch.inference_mode():
                        seg_preds = pipe(seg_texts, batch_size=safe_batch_size)
                        if isinstance(seg_preds, dict):
                            seg_preds = [seg_preds]

                    for (seg_start, seg_end, seg_txt), p_list in zip(segments, seg_preds):
                        if isinstance(p_list, dict):
                            p_list = [p_list]
                        for ent in p_list:
                            grp = ent.get("entity_group", ent.get("entity", ""))
                            if grp in ("PER", "PERSON"):
                                candidates.append(
                                    RecognizerResult(
                                        entity_type="PERSON",
                                        start=seg_start + ent["start"],
                                        end=seg_start + ent["end"],
                                        score=float(ent["score"]),
                                    )
                                )
                else:
                    with _INFERENCE_SEMAPHORE:
                        for seg_start, seg_end, seg_txt in segments:
                            spacy_results = analyzer.analyze(
                                text=seg_txt,
                                entities=["PERSON"],
                                language=LANGUAGE,
                                score_threshold=0.0,
                            )
                            for ent in spacy_results:
                                candidates.append(
                                    RecognizerResult(
                                        entity_type="PERSON",
                                        start=seg_start + ent.start,
                                        end=seg_start + ent.end,
                                        score=float(ent.score),
                                    )
                                )

                # C. P3 Recovery for segments using captured chunks
                collected = getattr(_REQUEST_STATE, "collected_chunks", [])
                if (
                    PERSON_RECOVERY_THRESHOLD > 0.0
                    and per_indices
                    and org_loc_indices is not None
                    and len(collected) == len(segments)
                ):
                    for k, (seg_start, seg_end, seg_txt) in enumerate(segments):
                        chunk = collected[k]
                        logits = chunk.logits[0] if chunk.logits.dim() == 3 else chunk.logits
                        probs = torch.softmax(logits, dim=-1)
                        per_probs = probs[:, per_indices].sum(dim=-1).tolist()
                        argmax_indices = logits.argmax(dim=-1).tolist()
                        token_map = {}
                        for i, (tok_s, tok_e) in enumerate(chunk.offsets):
                            if tok_s == tok_e:
                                continue
                            if argmax_indices[i] in org_loc_indices:
                                token_map[(tok_s, tok_e)] = per_probs[i]
                        recovered = _spans_from_token_map(token_map, PERSON_RECOVERY_THRESHOLD)
                        for r in recovered:
                            candidates.append(
                                RecognizerResult(
                                    entity_type="PERSON",
                                    start=seg_start + r.start,
                                    end=seg_start + r.end,
                                    score=r.score,
                                )
                            )

                # D. Extract token PER probability map across segments
                token_per_map = []
                if per_indices and len(collected) == len(segments):
                    for k, (seg_start, seg_end, seg_txt) in enumerate(segments):
                        token_per_map.extend(
                            _extract_token_per_map([collected[k]], per_indices, offset_base=seg_start)
                        )

                # E. Postprocess merged results with P2 rules, expansion, deduplicate, and clean
                analysis_results = postprocess_person_results(
                    candidates,
                    request.text,
                    PERSON_SCORE_THRESHOLD,
                    merge_adjacent=PERSON_MERGE_ADJACENT,
                    filter_lexical_mentions=PERSON_FILTER_LEXICAL_MENTIONS,
                    token_per_map=token_per_map,
                    expand_word_boundary=PERSON_EXPAND_WORD_BOUNDARY,
                    expand_adjacent=PERSON_EXPAND_ADJACENT,
                    tau_expand=PERSON_TAU_EXPAND,
                    context_trigger=PERSON_CONTEXT_TRIGGER,
                    tau_ctx=PERSON_TAU_CTX,
                )
                # Disambiguate exact-span structured collisions (CREDIT_CARD / ID_NPWP / ID_NIK)
                # using context clues BEFORE segment deduplication, then deduplicate and clean.
                analysis_results = _clean_analysis_results(analysis_results, request.text)
                analysis_results = deduplicate_overlapping_results(analysis_results)
                analysis_results = _clean_analysis_results(analysis_results, request.text)

        masked_text, placeholder_map = anonymize_text_with_numbered_placeholders(
            text=request.text,
            analysis_results=analysis_results,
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

        detected_types = sorted(set(r.entity_type for r in analysis_results))
        policy_actions = [
            PolicyAction(
                entity_type=etype,
                action=POLICY_ACTIONS_CONFIG.get(etype, "mask")
            )
            for etype in detected_types
        ]

        # B2 minimal warnings: detect code fences and internal keywords without altering masked_text
        warnings_list: List[str] = []
        if "```" in request.text:
            warnings_list.append("CODE_FENCE")
        if re.search(r"\b(?:CONFIDENTIAL|INTERNAL[_\s-]?ONLY|RESTRICTED|PROPRIETARY|TOP[_\s-]?SECRET|INTERNAL[_\s-]?KEYWORD)\b", request.text, re.IGNORECASE):
            warnings_list.append("INTERNAL_KEYWORD")

        is_blocked = any(pa.action == "block" for pa in policy_actions)
        _record_audit_stats(detected_types, request.conversation_id, blocked=is_blocked)

        if is_blocked:
            return PromptResponse(
                original_text="",
                masked_text="",
                extracted_entities=[
                    DetectedEntity(
                        entity_type=result.entity_type,
                        entity_value="[REDACTED]",
                        start=result.start,
                        end=result.end,
                        score=round(float(result.score), 4),
                    )
                    for result in sorted(analysis_results, key=lambda r: (r.start, r.end))
                ],
                placeholder_map={},
                mapping={},
                policy_actions=policy_actions,
                warnings=warnings_list,
                blocked=True,
                block_reason="SECRET_BLOCKED",
            )

        return PromptResponse(
            original_text=request.text,
            masked_text=masked_text,
            extracted_entities=extracted_entities,
            placeholder_map=placeholder_map,
            mapping=placeholder_map,
            policy_actions=policy_actions,
            warnings=warnings_list,
            blocked=False,
            block_reason=None,
        )
    finally:
        _REQUEST_STATE.active_text = None
        _REQUEST_STATE.collected_chunks = None
        _REQUEST_STATE.cache = None


@app.get("/health")
def get_health():
    """Liveness probe for the extension popup. Returns no prompt data."""
    return {
        "status": "ok",
        "engine": "onnx" if (_ONNX_SESSION is not None and INFERENCE_BACKEND == "onnx") else (
            "torch" if PERSON_ENGINE == PERSON_MODEL else "spacy"
        ),
    }


@app.get("/audit/stats")
def get_audit_stats():
    """Returns aggregated entity counts without any prompt text, entity values, or placeholders."""
    with _AUDIT_LOCK:
        return {
            "total_requests": _AUDIT_STATS["total_requests"],
            "blocked_requests": _AUDIT_STATS["blocked_requests"],
            "entity_counts": dict(_AUDIT_STATS["entity_counts"]),
            "by_conversation": {k: dict(v) for k, v in _AUDIT_STATS["by_conversation"].items()},
        }


@app.post("/audit/reset")
def reset_audit_stats():
    """Resets audit stats (for testing)."""
    with _AUDIT_LOCK:
        _AUDIT_STATS["total_requests"] = 0
        _AUDIT_STATS["blocked_requests"] = 0
        _AUDIT_STATS["entity_counts"].clear()
        _AUDIT_STATS["by_conversation"].clear()
        return {"status": "ok"}


if PERSON_ENGINE == PERSON_MODEL:
    _get_hf_pipe_components()
    active_runtime = "onnx" if (_ONNX_SESSION is not None and INFERENCE_BACKEND == "onnx") else "torch"
    model_path_str = str(ONNX_MODEL_PATH) if active_runtime == "onnx" else PERSON_MODEL
    logger.info("NER Startup: runtime=%s, model_path=%s, threads=%d", active_runtime, model_path_str, ONNX_INTRA_OP_THREADS)
    print(f"NER Startup: runtime={active_runtime}, model_path={model_path_str}, threads={ONNX_INTRA_OP_THREADS}")
else:
    logger.info("NER Startup: runtime=spacy, model_path=%s", PERSON_ENGINE)
    print(f"NER Startup: runtime=spacy, model_path={PERSON_ENGINE}")

print(f"Sistem NLP siap! Engine PERSON: {PERSON_ENGINE}. Menunggu request...")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host=PROMAN_HOST, port=PROMAN_PORT)
