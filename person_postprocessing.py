from __future__ import annotations

import re
from typing import Iterable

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


def postprocess_person_results(
    results: Iterable[RecognizerResult],
    text: str,
    score_threshold: float,
    *,
    merge_adjacent: bool = True,
    filter_lexical_mentions: bool = True,
) -> list[RecognizerResult]:
    output: list[RecognizerResult] = []
    person_best: dict[tuple[int, int], RecognizerResult] = {}
    for result in results:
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
