import os
import re
import sys
import time
from pathlib import Path
from typing import List, Tuple

ROOT = Path(".").resolve()
sys.path[:0] = [str(ROOT), str(ROOT / "eval/ner_diagnosis")]
ART = ROOT / "eval/ner_diagnosis/artifacts"

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

import torch
import main as api
from person_metrics import evaluate
from test_50_long_prompts import build_50_long_prompts


def split_sentences(text: str) -> List[Tuple[int, int, str]]:
    """Split text into sentences preserving exact character offsets."""
    if not text:
        return []
    
    # Split pattern: newline or [.!?] followed by whitespace
    # Using regex finditer to track exact start and end positions
    pattern = re.compile(r'(\n+|[.!?]+\s+)')
    sentences = []
    curr_start = 0
    
    for m in pattern.finditer(text):
        end = m.end()
        s_text = text[curr_start:end]
        if s_text.strip():
            sentences.append((curr_start, end, s_text))
        curr_start = end
        
    if curr_start < len(text):
        s_text = text[curr_start:]
        if s_text.strip():
            sentences.append((curr_start, len(text), s_text))
            
    if not sentences:
        sentences.append((0, len(text), text))
    return sentences


def create_segments(text: str, max_segment_size: int = 500) -> List[Tuple[int, int, str]]:
    """Group sentences into segments <= max_segment_size characters with 1-sentence overlap."""
    sentences = split_sentences(text)
    if not sentences:
        return [(0, len(text), text)]
    
    # If text has only 1 sentence or is already <= max_segment_size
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
                
        # Segment spans from sentences[i] to sentences[j]
        seg_text = text[seg_start:seg_end]
        segments.append((seg_start, seg_end, seg_text))
        
        # Advance: 1-sentence overlap means next segment starts at j if j > i
        if j > i:
            i = j
        else:
            i = j + 1
            
    return segments


def test_segmentation():
    sample = "Halo semuanya! Nama saya Budi Santoso. Saya tinggal di Jakarta dan bekerja di Bank Mandiri.\nKemarin saya bertemu dengan Siti Rahma. Kami mendiskusikan proyek AI Prompt Security bersama."
    print("=== Testing create_segments ===")
    for S in [50, 100, 150]:
        segs = create_segments(sample, max_segment_size=S)
        print(f"\nSegments for S={S} (total {len(segs)}):")
        for idx, (s, e, t) in enumerate(segs):
            print(f"  [{idx}] ({s}, {e}, len={len(t)}): {repr(t)}")


if __name__ == "__main__":
    test_segmentation()
