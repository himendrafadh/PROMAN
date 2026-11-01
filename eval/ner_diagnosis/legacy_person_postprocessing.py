from __future__ import annotations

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
    """.split()
)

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

ORG_TOKENS = set(
    """
    pt cv tbk walhi kpk pki dpr mpr polri tni pssi fifa pbb who unicef imf
    bank persija persib psms giias teamster kompas detik detikcom tempo
    liputan6 blibli microsoft google twitter facebook
    """.split()
)


def _clean_token(token: str) -> str:
    return token.strip(".,;:!?()[]{}\"'")


def _trim_result(
    text: str,
    result: RecognizerResult,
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

        while len(tokens) > 1 and _clean_token(tokens[-1]).lower() in COMMON_WORDS:
            tokens = tokens[:-1]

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
) -> list[RecognizerResult]:
    output: list[RecognizerResult] = []
    person_best: dict[tuple[int, int], RecognizerResult] = {}
    for result in results:
        if result.entity_type != "PERSON":
            output.append(result)
            continue
        if result.score < score_threshold:
            continue
        for trimmed in _trim_result(text, result):
            key = (trimmed.start, trimmed.end)
            current = person_best.get(key)
            if current is None or trimmed.score > current.score:
                person_best[key] = trimmed
    output.extend(person_best.values())
    output.sort(key=lambda item: (item.start, item.end, item.entity_type))
    return output
