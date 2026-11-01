import json

data = json.load(open('eval/ner_diagnosis/artifacts/ablation_test2_data.json', encoding='utf-8'))
ab = data['ablation']

print("=== ABLATION METRICS ===")
for k, v in ab.items():
    name = v['name']
    print(f"\n==========================================")
    print(f"CONFIGURATION: {name}")
    print(f"==========================================")
    for m in ['strict', 'partial', 'token', 'token_entity']:
        met = v['metrics'][m]
        p = met['precision'] * 100
        r = met['recall'] * 100
        f1 = met['f1'] * 100
        ci_f1 = met['bootstrap_95']['f1']
        ci_p = met['bootstrap_95']['precision']
        ci_r = met['bootstrap_95']['recall']
        p_low, p_high = ci_p['low'] * 100, ci_p['high'] * 100
        r_low, r_high = ci_r['low'] * 100, ci_r['high'] * 100
        f1_low, f1_high = ci_f1['low'] * 100, ci_f1['high'] * 100
        print(f"  [{m:12s}] TP={met['tp']:3d}, FP={met['fp']:3d}, FN={met['fn']:3d}")
        print(f"    Precision: {p:6.2f}% [{p_low:6.2f}%, {p_high:6.2f}%]")
        print(f"    Recall:    {r:6.2f}% [{r_low:6.2f}%, {r_high:6.2f}%]")
        print(f"    F1 Score:  {f1:6.2f}% [{f1_low:6.2f}%, {f1_high:6.2f}%]")
    
    print("\n  Fragment Leakage by Name Length:")
    for lk in ['1', '2', '3', 'total']:
        lv = v['breakdowns']['leak_by_len'][lk]
        rate = lv['rate'] * 100
        ci_low = lv['ci95'][0] * 100
        ci_high = lv['ci95'][1] * 100
        print(f"    Length {lk:5s}: {lv['leaked']:3d} / {lv['gold']:3d} ({rate:6.2f}%) [Wilson 95%: {ci_low:5.2f}%, {ci_high:5.2f}%] | classes: {lv['classes']}")
    
    print("\n  K4 by Subtype:")
    for sk in ['safe_generic', 'non_person_entity', 'common_word', 'total']:
        sv = v['breakdowns']['k4'][sk]
        rate = sv['rate'] * 100
        ci_low = sv['ci95'][0] * 100
        ci_high = sv['ci95'][1] * 100
        print(f"    Subtype {sk:17s}: {sv['fp']:2d} / {sv['total']:3d} ({rate:6.2f}%) [Wilson 95%: {ci_low:5.2f}%, {ci_high:5.2f}%]")

print("\n=== LATENCY BENCHMARKS ===")
for k, v in data['latency_benchmarks'].items():
    print(f"  {k} ({v['char_length']} chars, n={v['n_samples']}): median={v['median_ms']:.2f} ms, p95={v['p95_ms']:.2f} ms, mean={v['mean_ms']:.2f} ms, std={v['std_ms']:.2f} ms, min={v['min_ms']:.2f} ms, max={v['max_ms']:.2f} ms")

print("\n=== TEST-2 OVERALL OPERATIONAL TIMING (n=500) ===")
t2 = data['test2_timing_stats']
print(f"  median={t2['median_ms']:.2f} ms, p95={t2['p95_ms']:.2f} ms, mean={t2['mean_ms']:.2f} ms, std={t2['std_ms']:.2f} ms, min={t2['min_ms']:.2f} ms, max={t2['max_ms']:.2f} ms")

print("\n=== DIAGNOSIS SUMMARY ===")
print(f"Total 1-token missed: {len(data['diag_1tok'])}")
labels_1tok = [d['labels'] for d in data['diag_1tok']]
flat_labels = [l for sub in labels_1tok for l in sub]
from collections import Counter
print("1-token label distribution:", Counter(flat_labels))
max_scores = [d['max_per_score'] for d in data['diag_1tok']]
print(f"1-token max PER score: min={min(max_scores):.4f}, median={float(np.median(max_scores)):.4f}, max={max(max_scores):.4f}")

print(f"Total 3-token leaked: {len(data['diag_3tok'])}")
overlap_cnt = sum(1 for d in data['diag_3tok'] if d['has_overlap'])
print(f"3-token leaked with partial overlap: {overlap_cnt} / {len(data['diag_3tok'])} ({overlap_cnt/len(data['diag_3tok'])*100:.1f}%)")
