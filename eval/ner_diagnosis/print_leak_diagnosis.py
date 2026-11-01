import json

data = json.load(open('eval/ner_diagnosis/artifacts/ablation_test2_data.json', encoding='utf-8'))

print(f"=== ITEMS 1-7 DARI 29 NAMA 1-TOKEN ===")
for i, d in enumerate(data['diag_1tok'][:7], 1):
    tok_details = ", ".join(f"{t['subword']} ({t['label']}, p={t['per_prob']:.4f})" for t in d['tokens'])
    print(f"{i:2d}. [{d['id']}] '{d['name']}' | Max PER: {d['max_per_score']:.4f} | Subwords: {tok_details}")
    print(f"    Text: \"{d['text']}\"")

print("\n=== 21 NAMA 3-TOKEN TERDETEKSI SEBAGIAN / BOCOR ===")
for i, d in enumerate(data['diag_3tok'], 1):
    preds_str = ", ".join(f"\"{p['value']}\" [{p['start']}:{p['end']}] (score={p['score']:.4f})" for p in d['overlapping_preds']) if d['overlapping_preds'] else "(None)"
    print(f"{i:2d}. [{d['id']}] '{d['name']}' (tokens: {d['gold_tokens']})")
    print(f"    Text: \"{d['text']}\"")
    print(f"    Leaked Tokens: {d['leaked_tokens']}")
    print(f"    Caught Preds: {preds_str}")
