from __future__ import annotations

import re
from typing import Iterable, List, Optional, Tuple

from presidio_analyzer import RecognizerResult

TITLE_WORDS = set(
    """
    mayjen mayor jenderal jendral letjen irjen komjen brigjen brigadir
    akbp akp kompol kombes kombespol aiptu iptu ipda bripka briptu
    serma serka kopda praka kapolri kapolres kapolda kapolsek
    pol polisi polda polres drs dra dr prof kh ustadz ustad ustadzah
    presiden wapres menteri menko ketua wakil direktur dirjen sekretaris
    anggota koordinator bendahara bapak ibu pak bu mas mbak saudara tuan nyonya
    sdr tn ny manajer pelatih kapten komandan panglima kepala kabid kasat kanit
    tim kuasa hukum personal
    h h. hj hj. haji hajjah kak kakak bang bung dek adik
    mr mr. mrs mrs. ms ms. miss sir madam yth yth. sdri sdri.
    nona nona. dr. drg drg. drs. dra. prof. ir ir. st st. sh sh. se se.
    skm skm. spd spd. kiai kyai habib romo pastur pendeta biksu bhikkhu si
    """.split()
)

PRONOUN_WORDS = {
    "saya", "aku", "kamu", "anda", "dia", "ia", "kami", "kita", "mereka",
    "kalian", "engkau", "gw", "gue", "gua", "lu", "elo", "loe"
}

COMMON_WORDS = set(
    """
    saya kami kita anda kamu dia mereka ia aku engkau kalian bapak ibu pak bu mas mbak saudara tuan nyonya
    presiden wakil menteri ketua anggota direktur jenderal jendral polisi guru dokter perawat artis aktor aktris
    pemain pelatih kiper penjaga penyerang gelandang bek kapten manajer
    orang warga masyarakat rakyat anak istri suami putra putri ayah kakak adik teman
    raja ratu pangeran tuhan allah nabi rasul
    kota kabupaten provinsi negara pulau sungai gunung
    hari bulan tahun minggu jam
    optimis pesimis yakin ragu mengatakan menyatakan ujar kata jelas tegas
    baru lama besar kecil tinggi rendah baik buruk salah benar masih akan
    telah sudah belum bisa dapat harus ingin mau tidak bukan juga saja lagi
    pula sangat lebih paling seperti sebagai dalam luar atas bawah depan
    belakang kiri kanan sini sana situ ini itu tersebut mantan almarhum mendiang
    """.split()
)

STOPWORDS_EXTRA = {
    "dan", "atau", "tetapi", "namun", "juga", "di", "ke", "dari", "pada", "dengan",
    "untuk", "yang", "dalam", "atas", "oleh", "tentang", "kepada", "karena", "jika",
    "bila", "kalau", "agar", "supaya", "hingga", "sampai", "setelah", "sebelum",
    "saat", "ketika", "sambil", "lalu", "kemudian", "bahwa", "seperti", "sebagai",
    "antara", "serta", "tanpa", "terhadap", "bagi", "menurut", "maupun", "bahkan",
    "adalah", "ialah", "merupakan", "yaitu", "yakni", "ini", "itu", "tersebut",
    "bukan", "tidak", "belum", "sudah", "telah", "sedang", "akan", "masih",
    "dapat", "bisa", "harus", "mesti", "wajib", "boleh", "mungkin", "paling",
    "sangat", "amat", "lebih", "kurang", "begitu", "hanya", "saja", "pun",
    "pula", "lagi", "pernah", "selalu", "sering", "kadang", "biasa", "ada",
}

ALL_EXCLUDED_WORDS = TITLE_WORDS | PRONOUN_WORDS | COMMON_WORDS | STOPWORDS_EXTRA

# Legal organization markers, not names of particular companies or products.
ORG_TOKENS = {"pt", "cv", "tbk", "inc"}

_LEXICAL_TERM = r"[\w]+"
_LEXICAL_PATTERNS = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        rf"\b(?:arti|makna|sinonim|antonim|definisi|ejaan)\s+(?:dari\s+)?(?:kata\s+)?(?P<term>{_LEXICAL_TERM})\b",
        rf"\bdengan\s+kata\s+(?P<term>{_LEXICAL_TERM})\b",
        r"\btermasuk\s+kata\s+(?P<term>baku)\b",
        rf"\b(?P<term>{_LEXICAL_TERM})\s+termasuk\s+kata\s+baku\b",
        rf"\b(?P<term>{_LEXICAL_TERM})\s+(?:penting|digunakan)\s+dalam\s+bahasa\b",
    )
)


def _is_lexical_mention(text: str, start: int, end: int) -> bool:
    # Only the governed term is exempt: a real name elsewhere stays protected.
    return any(
        start >= match.start("term") and end <= match.end("term")
        for pattern in _LEXICAL_PATTERNS
        for match in pattern.finditer(text)
    )


def _clean_token(token: str) -> str:
    return token.strip(".,;:!?()[]{}\"'")


def _is_standalone_title_or_pronoun(tokens: list[str]) -> bool:
    if not tokens:
        return True
    return all(
        _clean_token(t).lower() in TITLE_WORDS or _clean_token(t).lower() in PRONOUN_WORDS
        for t in tokens
    )


def _trim_result(
    text: str,
    result: RecognizerResult,
    *,
    discard_standalone: bool = True,
) -> list[RecognizerResult]:
    start = result.start
    end = result.end
    value = text[start:end]
    if not value:
        return []

    pieces = [value]
    if " - " in value:
        pieces = [piece for piece in value.split(" - ") if piece.strip()]

    output: list[RecognizerResult] = []
    search_from = 0
    for piece in pieces:
        index = value.find(piece, search_from)
        if index < 0:
            index = value.find(piece)
        if index < 0:
            continue
        search_from = index + len(piece)
        piece_start = start + index
        tokens = piece.split(" ")
        original_tokens = list(tokens)

        while len(tokens) > 1 and _clean_token(tokens[0]).lower() in TITLE_WORDS:
            tokens = tokens[1:]

        while len(tokens) > 1 and _clean_token(tokens[-1]).lower() in ORG_TOKENS:
            tokens = tokens[:-1]

        if discard_standalone and _is_standalone_title_or_pronoun(tokens):
            continue

        if not tokens or tokens == original_tokens:
            new_start = piece_start
            new_end = piece_start + len(piece)
        else:
            new_value = " ".join(tokens)
            relative = piece.find(new_value)
            if relative < 0:
                new_start = piece_start
                new_end = piece_start + len(piece)
            else:
                new_start = piece_start + relative
                new_end = new_start + len(new_value)

        output.append(
            RecognizerResult(
                entity_type="PERSON",
                start=new_start,
                end=new_end,
                score=result.score,
            )
        )
    return output


# --------------------------------------------------------------------------
# Rule A1: Expand span to complete word boundaries (letters, apostrophe, hyphens)
# --------------------------------------------------------------------------
def expand_to_word_boundary(text: str, start: int, end: int) -> tuple[int, int]:
    """Expand span [start, end] to word boundaries if cut mid-word."""
    n = len(text)
    # Expand leftwards
    while start > 0 and (text[start - 1].isalpha() or (text[start - 1] in "'-" and start > 1 and text[start - 2].isalpha())):
        start -= 1
    # Strip any leading apostrophe/hyphen
    while start < end and text[start] in "'-":
        start += 1

    # Expand rightwards
    while end < n and (text[end].isalpha() or (text[end] in "'-" and end + 1 < n and text[end + 1].isalpha())):
        end += 1
    # Strip any trailing apostrophe/hyphen
    while end > start and text[end - 1] in "'-":
        end -= 1

    return start, end


def lookup_span_per_prob(start: int, end: int, token_per_map: list[tuple[int, int, float]]) -> float:
    """Return max PER probability among tokens overlapping [start, end]."""
    if not token_per_map:
        return 0.0
    max_p = 0.0
    for tok_s, tok_e, p in token_per_map:
        if max(start, tok_s) < min(end, tok_e):
            if p > max_p:
                max_p = p
    return max_p


# --------------------------------------------------------------------------
# Rule A2: Expand to adjacent capitalized tokens if PER prob >= tau_expand
# --------------------------------------------------------------------------
def expand_adjacent_capitalized(
    text: str,
    start: int,
    end: int,
    tau_expand: float,
    token_per_map: list[tuple[int, int, float]],
) -> tuple[int, int]:
    """Expand span [start, end] to adjacent capitalized tokens if PER prob >= tau_expand."""
    if tau_expand >= 1.0 or not token_per_map:
        return start, end

    # 1. Expand rightward: single space followed by capitalized word
    while True:
        m = re.match(r"^ +([A-Z][a-z\u00C0-\u024F\'-]+)", text[end:])
        if not m:
            break
        cand_word = m.group(1).rstrip(".,;:!?")
        if _clean_token(cand_word).lower() in ALL_EXCLUDED_WORDS:
            break
        cand_start = end + m.start(1)
        cand_end = cand_start + len(cand_word)
        cand_prob = lookup_span_per_prob(cand_start, cand_end, token_per_map)
        if cand_prob >= tau_expand:
            end = cand_end
        else:
            break

    # 2. Expand leftward: single space preceded by capitalized word (not at sentence start)
    while True:
        prefix = text[:start]
        m = re.search(r"([A-Z][a-z\u00C0-\u024F\'-]+) +$", prefix)
        if not m:
            break
        cand_word = m.group(1)
        if _clean_token(cand_word).lower() in ALL_EXCLUDED_WORDS:
            break
        cand_start = m.start(1)
        cand_end = m.end(1)
        pre_cand = text[:cand_start].rstrip()
        if not pre_cand or pre_cand[-1] in ".!?\n":
            break
        cand_prob = lookup_span_per_prob(cand_start, cand_end, token_per_map)
        if cand_prob >= tau_expand:
            start = cand_start
        else:
            break

    return start, end


# --------------------------------------------------------------------------
# Rule B: Context trigger recognizer
# --------------------------------------------------------------------------
CONTEXT_TRIGGERS = [
    re.compile(r"\b(?:nama\s+saya|atas\s+nama|a\.n\.|bernama|kepada\s+yth\.?|yth\.?)\s+", re.IGNORECASE),
    re.compile(r"\b(?:sdr\.?|sdri\.?|saudara|saudari|bapak|ibu|pak|bu|tuan|nyonya|nona)\s+", re.IGNORECASE),
    re.compile(r"\b(?:identitas(?:\s+(?:sdr\.?|sdri\.?|bapak|ibu|pak|bu))?)\s+", re.IGNORECASE),
]


def find_context_candidates(
    text: str,
    existing_spans: list[tuple[int, int]],
    tau_ctx: float,
    token_per_map: list[tuple[int, int, float]],
) -> list[RecognizerResult]:
    """Find 1-3 capitalized tokens following a context trigger with PER prob >= tau_ctx."""
    if tau_ctx >= 0.50 or not token_per_map:
        return []

    results = []
    for pattern in CONTEXT_TRIGGERS:
        for m in pattern.finditer(text):
            trigger_end = m.end()
            tail = text[trigger_end:]
            word_matches = list(re.finditer(r"\b([A-Z][a-z\u00C0-\u024F\'-]+)\b", tail))
            if not word_matches:
                continue

            cand_tokens = []
            expected_start = 0
            for wm in word_matches:
                if wm.start() != expected_start:
                    break
                word = wm.group(1)
                if _clean_token(word).lower() in ALL_EXCLUDED_WORDS:
                    break
                cand_tokens.append(wm)
                expected_start = wm.end() + 1
                if expected_start < len(tail) and tail[wm.end()] != " ":
                    break
                if len(cand_tokens) >= 3:
                    break

            if not cand_tokens:
                continue

            cand_start = trigger_end + cand_tokens[0].start()
            cand_end = trigger_end + cand_tokens[-1].end()

            if any(s <= cand_start and cand_end <= e for s, e in existing_spans):
                continue

            cand_prob = lookup_span_per_prob(cand_start, cand_end, token_per_map)
            if cand_prob >= tau_ctx:
                results.append(
                    RecognizerResult(
                        entity_type="PERSON",
                        start=cand_start,
                        end=cand_end,
                        score=max(cand_prob, 0.50),
                    )
                )

    return results


def postprocess_person_results(
    results: Iterable[RecognizerResult],
    text: str,
    score_threshold: float,
    *,
    merge_adjacent: bool = True,
    filter_lexical_mentions: bool = True,
    token_per_map: Optional[list[tuple[int, int, float]]] = None,
    expand_word_boundary: bool = False,
    expand_adjacent: bool = False,
    tau_expand: float = 0.02,
    context_trigger: bool = False,
    tau_ctx: float = 0.08,
) -> list[RecognizerResult]:
    output: list[RecognizerResult] = []
    input_results = list(results)

    # Rule B: Context triggers if requested and token_per_map available
    if context_trigger and token_per_map:
        existing_spans = [
            (r.start, r.end) for r in input_results if r.entity_type == "PERSON"
        ]
        b_cands = find_context_candidates(text, existing_spans, tau_ctx, token_per_map)
        if b_cands:
            input_results.extend(b_cands)

    person_best: dict[tuple[int, int], RecognizerResult] = {}
    for result in input_results:
        if result.entity_type != "PERSON":
            output.append(result)
            continue
        if result.score < score_threshold:
            continue
        # Trim leading titles/orgs but keep standalone spans before merge so adjacent title spans can merge
        for trimmed in _trim_result(text, result, discard_standalone=False):
            if filter_lexical_mentions and _is_lexical_mention(
                text, trimmed.start, trimmed.end
            ):
                continue
            key = (trimmed.start, trimmed.end)
            current = person_best.get(key)
            if current is None or trimmed.score > current.score:
                person_best[key] = trimmed
    persons = sorted(person_best.values(), key=lambda item: (item.start, item.end))
    merged: list[RecognizerResult] = []
    for person in persons:
        if (
            merge_adjacent
            and merged
            and text[merged[-1].end : person.start] == " "
            and _clean_token(text[merged[-1].start : merged[-1].end]).lower()
            not in {"dan", "atau", "and", "or", "&"}
            and _clean_token(text[person.start : person.end]).lower()
            not in {"dan", "atau", "and", "or", "&"}
            and not re.search(r"[^\w\s]", text[merged[-1].end - 1 : person.start + 1])
        ):
            previous = merged[-1]
            merged[-1] = RecognizerResult(
                entity_type="PERSON",
                start=previous.start,
                end=person.end,
                # Both spans must independently pass the threshold.
                score=min(previous.score, person.score),
            )
        else:
            merged.append(person)

    # Rule A: Expansion to word boundaries and/or adjacent capitalized tokens
    if expand_word_boundary or (expand_adjacent and token_per_map):
        expanded: list[RecognizerResult] = []
        for m in merged:
            s, e = m.start, m.end
            if expand_word_boundary:
                s, e = expand_to_word_boundary(text, s, e)
            if expand_adjacent and token_per_map:
                s, e = expand_adjacent_capitalized(text, s, e, tau_expand, token_per_map)
            expanded.append(RecognizerResult(entity_type="PERSON", start=s, end=e, score=m.score))

        # Re-merge after expansion in case spans grew into each other
        merged_expanded: list[RecognizerResult] = []
        for p in sorted(expanded, key=lambda item: (item.start, item.end)):
            if (
                merge_adjacent
                and merged_expanded
                and text[merged_expanded[-1].end : p.start] == " "
                and _clean_token(text[merged_expanded[-1].start : merged_expanded[-1].end]).lower()
                not in {"dan", "atau", "and", "or", "&"}
                and _clean_token(text[p.start : p.end]).lower()
                not in {"dan", "atau", "and", "or", "&"}
                and not re.search(r"[^\w\s]", text[merged_expanded[-1].end - 1 : p.start + 1])
            ):
                prev = merged_expanded[-1]
                merged_expanded[-1] = RecognizerResult(
                    entity_type="PERSON",
                    start=prev.start,
                    end=p.end,
                    score=min(prev.score, p.score),
                )
            elif (
                merged_expanded
                and p.start <= merged_expanded[-1].end
            ):
                # Handle direct overlap from boundary expansion
                prev = merged_expanded[-1]
                merged_expanded[-1] = RecognizerResult(
                    entity_type="PERSON",
                    start=prev.start,
                    end=max(prev.end, p.end),
                    score=min(prev.score, p.score),
                )
            else:
                merged_expanded.append(p)
        merged = merged_expanded

    # Trim AFTER merge, and discard standalone titles/pronouns
    final_persons: list[RecognizerResult] = []
    for m in merged:
        for trimmed in _trim_result(text, m, discard_standalone=True):
            if filter_lexical_mentions and _is_lexical_mention(
                text, trimmed.start, trimmed.end
            ):
                continue
            final_persons.append(trimmed)

    output.extend(final_persons)
    output.sort(key=lambda item: (item.start, item.end, item.entity_type))
    return output
