import unittest
from presidio_analyzer import RecognizerResult
import person_postprocessing as pp

# Let's write an experimental version of postprocessing with P2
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

ORG_TOKENS = {"pt", "cv", "tbk", "inc"}

def _clean_token(token: str) -> str:
    return token.strip(".,;:!?()[]{}\"'")

def _is_standalone_title_or_pronoun(tokens: list[str]) -> bool:
    if not tokens:
        return True
    return all(
        _clean_token(t).lower() in TITLE_WORDS or _clean_token(t).lower() in PRONOUN_WORDS
        for t in tokens
    )

def _trim_span(text: str, result: RecognizerResult, discard_standalone: bool = True) -> list[RecognizerResult]:
    start = result.start
    end = result.end
    value = text[start:end]
    if not value:
        return []

    pieces = [value]
    if " - " in value:
        pieces = [piece for piece in value.split(" - ") if piece.strip()]

    output = []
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

def experimental_postprocess(
    results, text, score_threshold,
    merge_adjacent=True, filter_lexical_mentions=True
):
    output = []
    person_best = {}
    for result in results:
        if result.entity_type != "PERSON":
            output.append(result)
            continue
        if result.score < score_threshold:
            continue
        # Initial trim before merge: don't discard standalone yet so adjacent titles can merge
        for trimmed in _trim_span(text, result, discard_standalone=False):
            if filter_lexical_mentions and pp._is_lexical_mention(text, trimmed.start, trimmed.end):
                continue
            key = (trimmed.start, trimmed.end)
            current = person_best.get(key)
            if current is None or trimmed.score > current.score:
                person_best[key] = trimmed
                
    persons = sorted(person_best.values(), key=lambda item: (item.start, item.end))
    merged = []
    for person in persons:
        if (
            merge_adjacent
            and merged
            and text[merged[-1].end : person.start] == " "
            and _clean_token(text[merged[-1].start : merged[-1].end]).lower()
            not in {"dan", "atau", "and", "or", "&"}
            and _clean_token(text[person.start : person.end]).lower()
            not in {"dan", "atau", "and", "or", "&"}
            and not pp.re.search(r"[^\w\s]", text[merged[-1].end - 1 : person.start + 1])
        ):
            previous = merged[-1]
            merged[-1] = RecognizerResult(
                entity_type="PERSON",
                start=previous.start,
                end=person.end,
                score=min(previous.score, person.score),
            )
        else:
            merged.append(person)
            
    # Trim AFTER merge, and discard standalone titles/pronouns
    final_persons = []
    for m in merged:
        for trimmed in _trim_span(text, m, discard_standalone=True):
            if filter_lexical_mentions and pp._is_lexical_mention(text, trimmed.start, trimmed.end):
                continue
            final_persons.append(trimmed)
            
    output.extend(final_persons)
    output.sort(key=lambda item: (item.start, item.end, item.entity_type))
    return output

print("Experimental function defined successfully.")
