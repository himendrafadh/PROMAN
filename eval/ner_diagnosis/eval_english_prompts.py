"""Evaluation of current production pipeline on 50 synthetic English prompts (A8).

Label: "di luar lingkup model Indonesia"
(bukan evaluasi formal, hanya pemetaan perilaku saat menerima input multibahasa).
Tidak ada tuning.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import random
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "eval/ner_diagnosis")]

os.environ.setdefault("TLDEXTRACT_CACHE", str(Path(tempfile.gettempdir()) / "tldextract"))
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ["INFERENCE_BACKEND"] = "onnx"

import main as api

SEED = 20261104
random.seed(SEED)

EN_FIRST_NAMES = [
    "James", "Mary", "John", "Patricia", "Robert", "Jennifer", "Michael", "Linda",
    "William", "Elizabeth", "David", "Barbara", "Richard", "Susan", "Joseph", "Jessica",
    "Thomas", "Sarah", "Charles", "Karen", "Christopher", "Nancy", "Daniel", "Lisa",
    "Matthew", "Margaret", "Anthony", "Betty", "Donald", "Sandra", "Mark", "Ashley",
    "Paul", "Dorothy", "Steven", "Kimberly", "Andrew", "Emily", "Kenneth", "Donna",
]

EN_LAST_NAMES = [
    "Smith", "Johnson", "Williams", "Brown", "Jones", "Garcia", "Miller", "Davis",
    "Rodriguez", "Martinez", "Hernandez", "Lopez", "Gonzalez", "Wilson", "Anderson", "Thomas",
    "Taylor", "Moore", "Jackson", "Martin", "Lee", "Perez", "Thompson", "White",
    "Harris", "Sanchez", "Clark", "Ramirez", "Lewis", "Robinson", "Walker", "Young",
]


def wilson_ci(k: int, n: int, z: float = 1.95996) -> tuple[float, float]:
    """Calculate Wilson score 95% confidence interval in percentage [0, 100]."""
    if n == 0:
        return 0.0, 0.0
    p = k / n
    denom = 1 + z**2 / n
    centre = (p + z**2 / (2 * n)) / denom
    spread = z * math.sqrt((p * (1 - p) / n + z**2 / (4 * n**2))) / denom
    return max(0.0, (centre - spread) * 100.0), min(100.0, (centre + spread) * 100.0)


def overlaps(s1: tuple[int, int], s2: tuple[int, int]) -> bool:
    return max(s1[0], s2[0]) < min(s1[1], s2[1])


def generate_50_english_prompts() -> list[dict[str, Any]]:
    prompts = []
    
    # Category 1: Work & Collaboration requests (20 prompts)
    work_templates = [
        "Please review the project roadmap drafted by {name} before the client presentation.",
        "Could you schedule a follow-up consultation with {name} regarding the contract terms?",
        "The financial audit report was compiled by {name} and approved by management.",
        "I will coordinate the system migration with {name} during the upcoming maintenance window.",
        "Please forward the performance evaluation summary to {name} by the end of today.",
        "We need confirmation from {name} before releasing the software update to production.",
        "The research findings were presented by {name} at the annual symposium.",
        "Kindly share the onboarding guidelines with {name} for review.",
        "According to the technical assessment submitted by {name}, the server infrastructure is stable.",
        "Please remind {name} to submit the expense receipts for the quarterly report.",
    ]
    
    # Category 2: Contact & Personal Records (15 prompts)
    contact_templates = [
        "Our team lead {name} can be reached directly at {email} for project inquiries.",
        "For urgent support, please contact {name} via email at {email}.",
        "The vendor agreement was signed by {name}; inquiries can be directed to {email}.",
        "Candidate profile: {name}, contact address {email}, applying for the senior analyst role.",
        "Please send the formal invitation to {name} at {email} as soon as possible.",
    ]
    
    # Category 3: General Inquiries & Customer Communications (15 prompts)
    general_templates = [
        "Customer support ticket opened by {name} regarding account access issues.",
        "I had a brief discussion with {name} regarding the proposed partnership.",
        "The package delivery was signed for and accepted by {name} yesterday afternoon.",
        "Feedback from {name} indicated high satisfaction with the new customer portal.",
        "Please verify if {name} has completed the registration form for the seminar.",
    ]
    
    # 20 work prompts
    for i in range(20):
        name = f"{random.choice(EN_FIRST_NAMES)} {random.choice(EN_LAST_NAMES)}"
        tmpl = work_templates[i % len(work_templates)]
        text = tmpl.format(name=name)
        gold = [{"entity_type": "PERSON", "start": text.index(name), "end": text.index(name) + len(name), "value": name}]
        prompts.append({
            "id": f"en_work_{i+1:02d}",
            "type": "work_collaboration",
            "text": text,
            "gold": gold,
            "char_len": len(text),
        })
        
    # 15 contact prompts (name + email)
    for i in range(15):
        first = random.choice(EN_FIRST_NAMES)
        last = random.choice(EN_LAST_NAMES)
        name = f"{first} {last}"
        email = f"{first.lower()}.{last.lower()}{random.randint(10, 99)}@example.com"
        tmpl = contact_templates[i % len(contact_templates)]
        text = tmpl.format(name=name, email=email)
        gold = [
            {"entity_type": "PERSON", "start": text.index(name), "end": text.index(name) + len(name), "value": name},
            {"entity_type": "EMAIL_ADDRESS", "start": text.index(email), "end": text.index(email) + len(email), "value": email},
        ]
        gold.sort(key=lambda x: x["start"])
        prompts.append({
            "id": f"en_contact_{i+1:02d}",
            "type": "contact_records",
            "text": text,
            "gold": gold,
            "char_len": len(text),
        })
        
    # 15 general prompts
    for i in range(15):
        name = f"{random.choice(EN_FIRST_NAMES)} {random.choice(EN_LAST_NAMES)}"
        tmpl = general_templates[i % len(general_templates)]
        text = tmpl.format(name=name)
        gold = [{"entity_type": "PERSON", "start": text.index(name), "end": text.index(name) + len(name), "value": name}]
        prompts.append({
            "id": f"en_general_{i+1:02d}",
            "type": "general_inquiries",
            "text": text,
            "gold": gold,
            "char_len": len(text),
        })
        
    assert len(prompts) == 50
    return prompts


def main():
    print("=" * 80)
    print("EVALUASI 50 PROMPT INGGRIS (A8)")
    print("Label: di luar lingkup model Indonesia")
    print("(bukan evaluasi formal, hanya pemetaan perilaku saat menerima input multibahasa)")
    print("=" * 80)
    
    prompts = generate_50_english_prompts()
    
    # Save dataset to artifacts
    out_dataset = ROOT / "eval" / "ner_diagnosis" / "artifacts" / "english_test_50_prompts.jsonl"
    content = "\n".join(json.dumps(p, ensure_ascii=False) for p in prompts) + "\n"
    dataset_sha256 = hashlib.sha256(content.encode("utf-8")).hexdigest()
    try:
        out_dataset.write_text(content, encoding="utf-8")
        print(f"Saved dataset ({len(prompts)} prompts) to: {out_dataset}")
    except Exception as e:
        print(f"Note: Could not direct-write {out_dataset}: {e}")
    print(f"Dataset SHA-256: {dataset_sha256}\n")
    
    # Warmup
    api.sanitize_prompt(api.PromptRequest(text="John Smith lives in New York and works at Microsoft."))
    
    total_gold = sum(len(p["gold"]) for p in prompts)
    latencies = []
    
    by_type = {
        "PERSON": {"gold": 0, "recalled_partial": 0, "recalled_strict": 0},
        "EMAIL_ADDRESS": {"gold": 0, "recalled_partial": 0, "recalled_strict": 0},
    }
    
    detailed_results = []
    
    for p in prompts:
        text = p["text"]
        gold_entities = p["gold"]
        
        t0 = time.perf_counter()
        resp = api.sanitize_prompt(api.PromptRequest(text=text))
        lat_ms = (time.perf_counter() - t0) * 1000.0
        latencies.append(lat_ms)
        
        preds = [
            {
                "entity_type": e.entity_type,
                "start": e.start,
                "end": e.end,
                "score": float(e.score),
                "value": text[e.start:e.end],
            }
            for e in resp.extracted_entities
        ]
        
        p_recalled = 0
        s_recalled = 0
        for g in gold_entities:
            etype = g["entity_type"]
            by_type[etype]["gold"] += 1
            g_span = (g["start"], g["end"])
            
            has_strict = any(
                pred["start"] == g["start"] and pred["end"] == g["end"]
                for pred in preds
            )
            has_partial = any(
                overlaps(g_span, (pred["start"], pred["end"]))
                for pred in preds
            )
            
            if has_strict:
                s_recalled += 1
                by_type[etype]["recalled_strict"] += 1
            if has_partial:
                p_recalled += 1
                by_type[etype]["recalled_partial"] += 1
                
        detailed_results.append({
            "id": p["id"],
            "text": text,
            "gold": gold_entities,
            "preds": preds,
            "masked_text": resp.masked_text,
            "latency_ms": round(lat_ms, 2),
        })
        
    tot_recalled_partial = sum(by_type[k]["recalled_partial"] for k in by_type)
    tot_recalled_strict = sum(by_type[k]["recalled_strict"] for k in by_type)
    
    ov_rate_p = (tot_recalled_partial / total_gold) * 100.0
    ov_rate_s = (tot_recalled_strict / total_gold) * 100.0
    ov_ci_p = wilson_ci(tot_recalled_partial, total_gold)
    ov_ci_s = wilson_ci(tot_recalled_strict, total_gold)
    
    sorted_lats = sorted(latencies)
    med_lat = sorted_lats[len(sorted_lats) // 2]
    p95_lat = sorted_lats[int(len(sorted_lats) * 0.95)]
    mean_lat = sum(sorted_lats) / len(sorted_lats)
    
    print("=" * 80)
    print("RINGKASAN HASIL EVALUASI 50 PROMPT INGGRIS:")
    print("=" * 80)
    print(f"Total Prompts         : {len(prompts)}")
    print(f"Total Gold Entitas    : {total_gold}")
    print(f"Partial Recall        : {tot_recalled_partial}/{total_gold} ({ov_rate_p:.2f}%) [Wilson 95%: {ov_ci_p[0]:.2f}%, {ov_ci_p[1]:.2f}%]")
    print(f"Strict Recall         : {tot_recalled_strict}/{total_gold} ({ov_rate_s:.2f}%) [Wilson 95%: {ov_ci_s[0]:.2f}% , {ov_ci_s[1]:.2f}%]")
    print(f"Latency               : median={med_lat:.2f} ms, p95={p95_lat:.2f} ms, mean={mean_lat:.2f} ms\n")
    
    print("Rincian per Entitas:")
    for etype, s in by_type.items():
        k_p = s["recalled_partial"]
        k_s = s["recalled_strict"]
        n = s["gold"]
        r_p = (k_p / n * 100.0) if n else 0.0
        r_s = (k_s / n * 100.0) if n else 0.0
        ci = wilson_ci(k_p, n)
        print(f"  - {etype:<15}: Partial {k_p}/{n} ({r_p:.2f}%) [Wilson 95%: {ci[0]:.2f}%, {ci[1]:.2f}%], Strict {k_s}/{n} ({r_s:.2f}%)")
    print("=" * 80 + "\n")
    
    results = {
        "dataset": "english_test_50_prompts",
        "label": "di luar lingkup model Indonesia",
        "description": "bukan evaluasi formal, hanya pemetaan perilaku saat menerima input multibahasa",
        "sha256": dataset_sha256,
        "total_prompts": len(prompts),
        "total_gold": total_gold,
        "partial_recall": {
            "recalled": tot_recalled_partial,
            "total": total_gold,
            "rate_pct": round(ov_rate_p, 2),
            "wilson_95ci": [round(ov_ci_p[0], 2), round(ov_ci_p[1], 2)],
        },
        "strict_recall": {
            "recalled": tot_recalled_strict,
            "total": total_gold,
            "rate_pct": round(ov_rate_s, 2),
            "wilson_95ci": [round(ov_ci_s[0], 2), round(ov_ci_s[1], 2)],
        },
        "latency_ms": {
            "median": round(med_lat, 2),
            "p95": round(p95_lat, 2),
            "mean": round(mean_lat, 2),
        },
        "by_entity_type": {
            etype: {
                "gold": s["gold"],
                "partial_recalled": s["recalled_partial"],
                "partial_recall_pct": round((s["recalled_partial"] / s["gold"] * 100.0) if s["gold"] else 0.0, 2),
                "partial_wilson_95ci": [
                    round(wilson_ci(s["recalled_partial"], s["gold"])[0], 2),
                    round(wilson_ci(s["recalled_partial"], s["gold"])[1], 2),
                ],
                "strict_recalled": s["recalled_strict"],
                "strict_recall_pct": round((s["recalled_strict"] / s["gold"] * 100.0) if s["gold"] else 0.0, 2),
            }
            for etype, s in by_type.items()
        },
    }
    
    print("===RESULTS_JSON_START===")
    print(json.dumps(results, indent=2, ensure_ascii=False))
    print("===RESULTS_JSON_END===")


if __name__ == "__main__":
    main()
