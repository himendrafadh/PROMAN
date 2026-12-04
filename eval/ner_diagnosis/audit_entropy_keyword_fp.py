"""Audit False Positives of detect-secrets HexHighEntropyString, Base64HighEntropyString,
and KeywordDetector across:
1. 100 control prompts from SYNTH-DEV
2. 105 negative control prompts from fresh_secrets_frozen_dataset.jsonl
3. 1,200 consumption prompts (SYNTH-TEST-2, SYNTH-TEST-3, LONG-TEST, LONG-TEST-2)

Measures BOTH:
- Mode A (Standard Static Code Mode): Requires assignment quotes around strings
- Mode B (Unquoted Prompt Scan Mode): Uses enable_eager_search=True with Shannon entropy limit
Outputs reports/entropy_keyword_fp_audit.json.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Set

from detect_secrets.plugins.high_entropy_strings import Base64HighEntropyString, HexHighEntropyString
from detect_secrets.plugins.keyword import KeywordDetector
from detect_secrets.core.scan import _scan_line, get_code_snippet

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "eval/ner_diagnosis/artifacts"

def run_plugin_scan(plugin: Any, text: str, eager: bool = False) -> List[Dict[str, Any]]:
    findings = []
    lines = text.splitlines() or [text]
    for idx, line in enumerate(lines, 1):
        if not line.strip():
            continue
        ctx = get_code_snippet(lines=[line], line_number=1)
        secrets = _scan_line(
            plugin=plugin,
            filename="prompt",
            line=line,
            line_number=idx,
            enable_eager_search=eager,
            context=ctx,
        )
        for s in secrets:
            # When eager=True, detect-secrets doesn't filter by entropy limit in analyze_line
            # so we must filter by entropy limit here
            if hasattr(plugin, "calculate_shannon_entropy") and hasattr(plugin, "entropy_limit"):
                ent = plugin.calculate_shannon_entropy(str(s.secret_value))
                if ent <= plugin.entropy_limit:
                    continue
            findings.append({
                "secret_type": s.type,
                "secret_value": str(s.secret_value),
                "line": idx,
            })
    return findings

def audit_dataset(name: str, prompts: List[Dict[str, Any]], b64: Any, hex_det: Any, kw: Any, eager: bool) -> Dict[str, Any]:
    b64_triggered = []
    hex_triggered = []
    kw_triggered = []
    any_triggered = []
    
    for item in prompts:
        pid = item.get("id", "unknown")
        text = item["text"]
        
        f_b64 = run_plugin_scan(b64, text, eager=eager)
        f_hex = run_plugin_scan(hex_det, text, eager=eager)
        f_kw = run_plugin_scan(kw, text, eager=eager)
        
        has_b64 = len(f_b64) > 0
        has_hex = len(f_hex) > 0
        has_kw = len(f_kw) > 0
        has_any = has_b64 or has_hex or has_kw
        
        if has_b64:
            b64_triggered.append({"id": pid, "findings": f_b64})
        if has_hex:
            hex_triggered.append({"id": pid, "findings": f_hex})
        if has_kw:
            kw_triggered.append({"id": pid, "findings": f_kw})
        if has_any:
            any_triggered.append({
                "id": pid,
                "b64_count": len(f_b64),
                "hex_count": len(f_hex),
                "kw_count": len(f_kw),
                "samples": (f_b64 + f_hex + f_kw)[:3]
            })

    total = len(prompts)
    return {
        "total_prompts": total,
        "base64_high_entropy": {
            "triggered_prompts": len(b64_triggered),
            "fp_rate_pct": round(len(b64_triggered) / total * 100.0, 2) if total else 0.0,
            "sample_detections": [x["findings"][0] for x in b64_triggered[:5]],
        },
        "hex_high_entropy": {
            "triggered_prompts": len(hex_triggered),
            "fp_rate_pct": round(len(hex_triggered) / total * 100.0, 2) if total else 0.0,
            "sample_detections": [x["findings"][0] for x in hex_triggered[:5]],
        },
        "keyword_detector": {
            "triggered_prompts": len(kw_triggered),
            "fp_rate_pct": round(len(kw_triggered) / total * 100.0, 2) if total else 0.0,
            "sample_detections": [x["findings"][0] for x in kw_triggered[:5]],
        },
        "combined_any_plugin": {
            "triggered_prompts": len(any_triggered),
            "fp_rate_pct": round(len(any_triggered) / total * 100.0, 2) if total else 0.0,
        }
    }

def main():
    print("=" * 80)
    print("AUDITING FALSE POSITIVES OF ENTROPY & KEYWORD DETECTOR PLUGINS")
    print("=" * 80)
    
    b64 = Base64HighEntropyString()
    hex_det = HexHighEntropyString()
    kw = KeywordDetector()
    
    # 1. 100 control prompts from SYNTH-DEV
    dev_path = ART / "synthetic_person_prompts.jsonl"
    with open(dev_path, "r", encoding="utf-8") as f:
        dev_all = [json.loads(l) for l in f if l.strip()]
    dev_controls = [x for x in dev_all if x.get("control") is True]
    
    # 2. 105 negative control prompts from fresh_secrets_frozen_dataset.jsonl
    sec_path = ART / "fresh_secrets_frozen_dataset.jsonl"
    with open(sec_path, "r", encoding="utf-8") as f:
        sec_all = [json.loads(l) for l in f if l.strip()]
    sec_negatives = [x for x in sec_all if x.get("category") == "negative_controls"]
    
    # 3. 1,200 consumption prompts
    consumption_files = [
        ("SYNTH-TEST-2", ART / "synth_test2_frozen.jsonl", 500),
        ("SYNTH-TEST-3", ART / "synth_test3_500_prompts.jsonl", 500),
        ("LONG-TEST", ART / "long_test_100_prompts.jsonl", 100),
        ("LONG-TEST-2", ART / "long_test2_100_prompts.jsonl", 100),
    ]
    all_consumption_prompts = []
    for cname, cpath, expected_len in consumption_files:
        with open(cpath, "r", encoding="utf-8") as f:
            c_records = [json.loads(l) for l in f if l.strip()]
        all_consumption_prompts.extend(c_records)

    datasets = [
        ("100 DEV Controls", dev_controls),
        ("105 Fresh Secrets Negatives", sec_negatives),
        ("1,200 Consumption Prompts", all_consumption_prompts),
    ]

    results = {
        "description": "False Positive evaluation of detect-secrets HexHighEntropyString, Base64HighEntropyString, and KeywordDetector.",
        "modes": {
            "standard_static_mode_quotes_required": {},
            "unquoted_prompt_scan_mode": {}
        }
    }

    print("\n--- [MODE 1: STANDARD STATIC CODE SCAN (Quotes Required)] ---")
    for dname, dlist in datasets:
        res = audit_dataset(dname, dlist, b64, hex_det, kw, eager=False)
        results["modes"]["standard_static_mode_quotes_required"][dname] = res
        print(f"{dname:<30} | Base64: {res['base64_high_entropy']['triggered_prompts']} | Hex: {res['hex_high_entropy']['triggered_prompts']} | Keyword: {res['keyword_detector']['triggered_prompts']} | Combined: {res['combined_any_plugin']['triggered_prompts']}")

    print("\n--- [MODE 2: UNQUOTED PROMPT SCAN MODE (eager=True, Shannon Entropy Filtered)] ---")
    for dname, dlist in datasets:
        res = audit_dataset(dname, dlist, b64, hex_det, kw, eager=True)
        results["modes"]["unquoted_prompt_scan_mode"][dname] = res
        print(f"{dname:<30} | Base64: {res['base64_high_entropy']['triggered_prompts']} | Hex: {res['hex_high_entropy']['triggered_prompts']} | Keyword: {res['keyword_detector']['triggered_prompts']} | Combined: {res['combined_any_plugin']['triggered_prompts']}")

    out_file = ROOT / "reports" / "entropy_keyword_fp_audit.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    print(f"\nSaved report to: {out_file}")

if __name__ == "__main__":
    main()
