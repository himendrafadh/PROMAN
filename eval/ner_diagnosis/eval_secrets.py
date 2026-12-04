import os
import sys
import json
import time
import math
import tempfile
from pathlib import Path

# Ensure TLDEXTRACT cache is safe
os.environ.setdefault("TLDEXTRACT_CACHE", str(Path(tempfile.gettempdir()) / "tldextract"))
os.environ.setdefault("TLDEXTRACT_PUBLIC_SUFFIX_LIST_URLS", "")

# Add root directory to sys.path
ROOT_DIR = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT_DIR))

from main import sanitize_prompt, PromptRequest


def wilson_score_interval(successes: int, total: int, confidence: float = 0.95):
    if total == 0:
        return 0.0, 0.0
    z = 1.959963984540054  # 95%
    p = successes / total
    denominator = 1 + z**2 / total
    centre_adjusted_probability = p + z**2 / (2 * total)
    adjusted_standard_deviation = math.sqrt((p * (1 - p) + z**2 / (4 * total)) / total)
    lower = (centre_adjusted_probability - z * adjusted_standard_deviation) / denominator
    upper = (centre_adjusted_probability + z * adjusted_standard_deviation) / denominator
    return max(0.0, lower), min(1.0, upper)


def run_secrets_eval():
    dataset_path = ROOT_DIR / "eval" / "ner_diagnosis" / "artifacts" / "secrets_test_prompts.jsonl"
    with open(dataset_path, "r", encoding="utf-8") as f:
        prompts = [json.loads(line) for line in f if line.strip()]

    print(f"Loaded {len(prompts)} prompts from {dataset_path}")

    results_by_cat = {
        "credit_card_valid": {"total": 0, "detected": 0, "masked": 0},
        "credit_card_invalid_luhn": {"total": 0, "correctly_rejected": 0, "false_positives": 0},
        "api_key_valid": {"total": 0, "detected": 0, "blocked": 0},
        "api_key_control": {"total": 0, "intact": 0, "false_positives": 0},
    }

    detailed_records = []
    latencies = []

    for item in prompts:
        pid = item["id"]
        cat = item["category"]
        text = item["text"]

        t0 = time.perf_counter()
        req = PromptRequest(text=text, conversation_id="eval_secrets")
        res = sanitize_prompt(req)
        lat = (time.perf_counter() - t0) * 1000.0
        latencies.append(lat)

        detected_card = any(e.entity_type == "CREDIT_CARD" for e in res.extracted_entities)
        detected_apikey = any(e.entity_type == "API_KEY" for e in res.extracted_entities)
        is_blocked = res.blocked and res.block_reason == "SECRET_BLOCKED"

        if cat == "credit_card_valid":
            results_by_cat[cat]["total"] += 1
            if detected_card:
                results_by_cat[cat]["detected"] += 1
            if "{{CARD_" in res.masked_text:
                results_by_cat[cat]["masked"] += 1

        elif cat == "credit_card_invalid_luhn":
            results_by_cat[cat]["total"] += 1
            if not detected_card:
                results_by_cat[cat]["correctly_rejected"] += 1
            else:
                results_by_cat[cat]["false_positives"] += 1

        elif cat == "api_key_valid":
            results_by_cat[cat]["total"] += 1
            if detected_apikey:
                results_by_cat[cat]["detected"] += 1
            if is_blocked:
                results_by_cat[cat]["blocked"] += 1

        elif cat == "api_key_control":
            results_by_cat[cat]["total"] += 1
            if not detected_card and not detected_apikey and not is_blocked:
                results_by_cat[cat]["intact"] += 1
            else:
                results_by_cat[cat]["false_positives"] += 1

        detailed_records.append({
            "id": pid,
            "category": cat,
            "latency_ms": round(lat, 2),
            "detected_card": detected_card,
            "detected_apikey": detected_apikey,
            "blocked": is_blocked,
            "masked_text": res.masked_text,
            "policy_actions": [pa.model_dump() for pa in res.policy_actions],
        })

    # Summary metrics
    cc_valid_tot = results_by_cat["credit_card_valid"]["total"]
    cc_valid_rec = results_by_cat["credit_card_valid"]["detected"]
    cc_luhn_rej_tot = results_by_cat["credit_card_invalid_luhn"]["total"]
    cc_luhn_rej_ok = results_by_cat["credit_card_invalid_luhn"]["correctly_rejected"]

    key_valid_tot = results_by_cat["api_key_valid"]["total"]
    key_valid_rec = results_by_cat["api_key_valid"]["detected"]
    key_valid_blk = results_by_cat["api_key_valid"]["blocked"]

    ctrl_tot = results_by_cat["api_key_control"]["total"]
    ctrl_ok = results_by_cat["api_key_control"]["intact"]

    cc_recall = cc_valid_rec / cc_valid_tot if cc_valid_tot else 0.0
    cc_recall_ci = wilson_score_interval(cc_valid_rec, cc_valid_tot)

    key_recall = key_valid_rec / key_valid_tot if key_valid_tot else 0.0
    key_recall_ci = wilson_score_interval(key_valid_rec, key_valid_tot)

    key_block_rate = key_valid_blk / key_valid_tot if key_valid_tot else 0.0
    key_block_ci = wilson_score_interval(key_valid_blk, key_valid_tot)

    luhn_filter_rate = cc_luhn_rej_ok / cc_luhn_rej_tot if cc_luhn_rej_tot else 0.0
    luhn_filter_ci = wilson_score_interval(cc_luhn_rej_ok, cc_luhn_rej_tot)

    control_pass_rate = ctrl_ok / ctrl_tot if ctrl_tot else 0.0
    control_pass_ci = wilson_score_interval(ctrl_ok, ctrl_tot)

    sorted_lats = sorted(latencies)
    med_lat = sorted_lats[len(sorted_lats) // 2]
    p95_lat = sorted_lats[int(len(sorted_lats) * 0.95)]

    summary = {
        "dataset": "eval/ner_diagnosis/artifacts/secrets_test_prompts.jsonl",
        "total_prompts": len(prompts),
        "credit_card": {
            "valid_prompts": cc_valid_tot,
            "detected": cc_valid_rec,
            "recall": round(cc_recall * 100, 2),
            "recall_wilson_95ci": [round(cc_recall_ci[0] * 100, 2), round(cc_recall_ci[1] * 100, 2)],
            "invalid_luhn_prompts": cc_luhn_rej_tot,
            "correctly_rejected": cc_luhn_rej_ok,
            "rejection_rate": round(luhn_filter_rate * 100, 2),
            "rejection_wilson_95ci": [round(luhn_filter_ci[0] * 100, 2), round(luhn_filter_ci[1] * 100, 2)],
        },
        "api_key": {
            "valid_prompts": key_valid_tot,
            "detected": key_valid_rec,
            "recall": round(key_recall * 100, 2),
            "recall_wilson_95ci": [round(key_recall_ci[0] * 100, 2), round(key_recall_ci[1] * 100, 2)],
            "blocked": key_valid_blk,
            "block_rate": round(key_block_rate * 100, 2),
            "block_wilson_95ci": [round(key_block_ci[0] * 100, 2), round(key_block_ci[1] * 100, 2)],
        },
        "control": {
            "total_prompts": ctrl_tot,
            "passed_clean": ctrl_ok,
            "pass_rate": round(control_pass_rate * 100, 2),
            "pass_wilson_95ci": [round(control_pass_ci[0] * 100, 2), round(control_pass_ci[1] * 100, 2)],
        },
        "latency_ms": {
            "median": round(med_lat, 2),
            "p95": round(p95_lat, 2),
        },
        "by_category": results_by_cat,
    }

    out_json = ROOT_DIR / "reports" / "secrets_evaluation_results.json"
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
    print(f"Summary saved to {out_json}")

    return summary


if __name__ == "__main__":
    s = run_secrets_eval()
    print(json.dumps(s, indent=2))
