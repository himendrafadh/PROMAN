import sys
from pathlib import Path
ROOT = Path('.').resolve()
sys.path.insert(0, str(ROOT))
import main as api
import torch

pipe, per_indices, org_loc_indices = api._get_hf_pipe_components()

def recover_from_tokens(token_map, text, threshold):
    if not token_map:
        return []
    # Sort by start offset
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
    for s, e, p in spans:
        if p >= threshold:
            recovered.append(api.RecognizerResult(
                entity_type="PERSON",
                start=s,
                end=e,
                score=max(p, api.PERSON_SCORE_THRESHOLD)
            ))
    return recovered

# Test on text with > 512 tokens
text = ("Budi Santoso pergi ke Jakarta dan bertemu Joko Widodo di Istana Merdeka. " * 60)
# Fallback calculation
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
        out = pipe.model(input_ids=inputs["input_ids"][k:k+1], attention_mask=inputs["attention_mask"][k:k+1])
        logits = out.logits[0]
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

recovered = recover_from_tokens(token_map, text, 0.14)
print(f"Fallback recovered count: {len(recovered)}")
for r in recovered[:5]:
    print(f"  [{r.start}:{r.end}] '{text[r.start:r.end]}' score={r.score:.4f}")
