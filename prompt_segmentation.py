"""Prompt segmentation module for long texts (v3 architecture).
Splits long texts on sentence/newline boundaries into overlapping segments of max size S,
preserving character offsets to map entity predictions back to the original text.
"""
from __future__ import annotations

import re
from typing import List, Tuple
from presidio_analyzer import RecognizerResult

# Sentence boundary pattern: newline or sentence-ending punctuation followed by whitespace
_SENTENCE_BOUNDARY_RE = re.compile(r"(\n+|[.!?]+\s+)")


def split_sentences_preserving_spans(text: str) -> List[Tuple[int, int, str]]:
    """Split text into sentences while preserving exact character offsets in the original text.
    
    Returns:
        List of tuples: (start_char_idx, end_char_idx, sentence_text)
    """
    if not text:
        return []

    sentences = []
    curr_start = 0

    for match in _SENTENCE_BOUNDARY_RE.finditer(text):
        end = match.end()
        s_text = text[curr_start:end]
        if s_text:
            sentences.append((curr_start, end, s_text))
        curr_start = end

    if curr_start < len(text):
        s_text = text[curr_start:]
        if s_text:
            sentences.append((curr_start, len(text), s_text))

    if not sentences:
        sentences.append((0, len(text), text))
    return sentences


def create_overlapping_segments(
    text: str, max_segment_size: int = 500
) -> List[Tuple[int, int, str]]:
    """Group sentences into segments <= max_segment_size characters with 1-sentence overlap.
    
    Returns:
        List of tuples: (start_char_idx, end_char_idx, segment_text)
    """
    sentences = split_sentences_preserving_spans(text)
    if not sentences:
        return [(0, len(text), text)]

    if len(sentences) == 1 or len(text) <= max_segment_size:
        return [(0, len(text), text)]

    segments = []
    i = 0
    n = len(sentences)

    while i < n:
        seg_start = sentences[i][0]
        seg_end = sentences[i][1]
        j = i

        while j + 1 < n:
            next_end = sentences[j + 1][1]
            if (next_end - seg_start) <= max_segment_size:
                seg_end = next_end
                j += 1
            else:
                break

        seg_text = text[seg_start:seg_end]
        segments.append((seg_start, seg_end, seg_text))

        # Reached the end of text
        if j == n - 1 or seg_end >= len(text):
            break

        # 1-sentence overlap: next segment starts at sentence j
        if j > i:
            i = j
        else:
            i = j + 1

    return segments


def deduplicate_overlapping_results(
    results: List[RecognizerResult],
) -> List[RecognizerResult]:
    """Deduplicate overlapping entity spans, keeping higher scoring or wider spans."""
    if not results:
        return []

    # Sort: start asc, length desc, score desc
    sorted_res = sorted(results, key=lambda r: (r.start, -(r.end - r.start), -r.score))
    dedup: List[RecognizerResult] = []

    for r in sorted_res:
        if not dedup:
            dedup.append(r)
            continue

        prev = dedup[-1]
        # Exact match
        if r.start == prev.start and r.end == prev.end:
            if r.entity_type == "API_KEY" and prev.entity_type != "API_KEY":
                dedup[-1] = r
            elif prev.entity_type == "API_KEY":
                pass
            elif r.score > prev.score:
                dedup[-1] = r
            continue

        # Overlapping span
        if r.start < prev.end:
            # If both are PERSON, merge or take the higher score
            if r.entity_type == "PERSON" and prev.entity_type == "PERSON":
                new_start = min(prev.start, r.start)
                new_end = max(prev.end, r.end)
                best_score = max(prev.score, r.score)
                dedup[-1] = RecognizerResult(
                    entity_type="PERSON",
                    start=new_start,
                    end=new_end,
                    score=best_score,
                )
            elif r.entity_type == "API_KEY" and prev.entity_type != "API_KEY":
                # Never allow any non-API_KEY entity (e.g. greedy ID_ADDRESS) to drop a secret
                dedup.append(r)
            elif prev.entity_type == "ID_ADDRESS" and r.entity_type != "PERSON":
                # Do not let greedy ID_ADDRESS drop structured PII/secrets overlapping it
                dedup.append(r)
            elif prev.entity_type != "PERSON":
                # Keep non-PERSON intact
                continue
            else:
                # prev was PERSON, r is non-PERSON: replace with non-PERSON
                dedup[-1] = r
        else:
            dedup.append(r)

    return dedup
