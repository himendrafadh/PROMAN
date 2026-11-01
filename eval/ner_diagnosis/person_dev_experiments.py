"""DEV-only ablations. No held-out inference; final evaluation has a separate entrypoint."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]
ART = ROOT / 'eval/ner_diagnosis/artifacts'
OUT = ART / 'person_revision'
# Force offline, including main's model initialization; no silent network downloads.
os.environ['HF_HUB_OFFLINE'] = '1'
os.environ['TRANSFORMERS_OFFLINE'] = '1'
import torch
torch.set_num_threads(2)
from presidio_analyzer import RecognizerResult
from person_metrics import evaluate, match_entities
import legacy_person_postprocessing as legacy
import person_postprocessing as revised


def read_jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line]


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def selected_indonlu_dev():
    """Read only selected source blocks into records; never parse TEST annotations.

    The historical file name contains 'test', but the saved split assigns source
    IDs to experimental DEV/TEST. We do not load or evaluate TEST IDs.
    """
    ids = set(json.loads((ART / 'split_dev_test.json').read_text())['dev_ids'])
    cache = {r['id']: r for r in read_jsonl(ART / 'dev_predictions_cahya_bert_simple.jsonl')}
    assert ids == set(cache)
    records, block, source_id = [], [], 0
    def append_selected():
        if source_id not in ids:
            return
        tokens = [line.split('\t')[0] for line in block]
        text = ' '.join(tokens)
        offsets, cursor = [], 0
        for token in tokens:
            offsets.append((cursor, cursor + len(token)))
            cursor += len(token) + 1
        row = dict(cache[source_id], text=text, offsets=offsets, control=False)
        for g in row['gold_person']:
            assert text[g['start']:g['end']] == g['value']
        records.append(row)
    with (ROOT / 'eval/ner_diagnosis/data/nerp_test_preprocess.txt').open(encoding='utf-8') as f:
        for line in f:
            if line.strip():
                block.append(line.rstrip('\n'))
            elif block:
                append_selected()
                source_id += 1
                block = []
        if block:
            append_selected()
    assert {r['id'] for r in records} == ids
    return records


def to_results(spans):
    return [RecognizerResult(entity_type=s['entity_type'], start=s['start'], end=s['end'], score=s['score']) for s in spans]


def serialize(results, text):
    return [dict(entity_type=r.entity_type, start=r.start, end=r.end, score=float(r.score), value=text[r.start:r.end]) for r in results]


def post(records, config, api):
    output = []
    for row in records:
        raw = row.get('raw_all', row.get('pred_all', []))
        # Historical synthetic raw_all contains non-target NLP labels; API masks
        # only ENTITY_TYPES. IndoNLU guard measures PERSON only.
        raw = [p for p in raw if p['entity_type'] in api.ENTITY_TYPES]
        started = time.perf_counter()
        if config['legacy']:
            results = legacy.postprocess_person_results(to_results(raw), row['text'], config['threshold'])
        else:
            results = revised.postprocess_person_results(
                to_results(raw), row['text'], config['threshold'],
                merge_adjacent=config['merge_adjacent'],
                filter_lexical_mentions=config['filter_lexical_mentions'],
            )
        results = api._clean_analysis_results(results, row['text'])
        elapsed = (time.perf_counter() - started) * 1000
        output.append(dict(row, pred_all=serialize(results, row['text']), postprocess_ms=elapsed))
    return output


def acceptable(metrics, reference):
    return (metrics['strict']['f1'] >= reference['strict']['f1'] - .0100000001
            and metrics['partial']['f1'] >= reference['partial']['f1'] - .0050000001)


def split_count(records, key='pred_all'):
    count = 0
    for r in records:
        persons = [s for s in r.get(key, []) if s['entity_type'] == 'PERSON']
        for g in r['gold_person']:
            spans = [p for p in persons if max(g['start'],p['start']) < min(g['end'],p['end'])]
            if any(p['start'] <= g['start'] and p['end'] >= g['end'] for p in spans):
                continue
            if any(a['end'] <= b['start'] for a in spans for b in spans if a is not b):
                count += 1
    return count


def infer(records, strategy, api, name):
    cache = OUT / f'raw_{name}_{strategy}.jsonl'
    input_hash = hashlib.sha256(json.dumps([(r['id'],r['text']) for r in records],ensure_ascii=False).encode()).hexdigest()
    meta = cache.with_suffix('.meta.json')
    if cache.exists():
        assert json.loads(meta.read_text())['input_sha256'] == input_hash
        return read_jsonl(cache)
    pipe = api.nlp_engine.nlp['id'].get_pipe('hf_token_pipe').hf_pipeline
    from transformers.pipelines.token_classification import AggregationStrategy
    pipe._postprocess_params['aggregation_strategy'] = AggregationStrategy[strategy.upper()]
    api.analyzer.analyze(text='Andi bertemu Siti.', language='id', entities=api.ENTITY_TYPES, score_threshold=0.0)
    output = []
    with cache.open('x', encoding='utf-8') as handle:
        for i,r in enumerate(records):
            started = time.perf_counter()
            raw = api.analyzer.analyze(text=r['text'], language='id', entities=api.ENTITY_TYPES, score_threshold=0.0)
            row = dict(r, raw_all=serialize(raw, r['text']), inference_ms=(time.perf_counter()-started)*1000)
            output.append(row)
            handle.write(json.dumps(row,ensure_ascii=False)+'\n')
            if (i+1)%100 == 0:
                print(f'{name}/{strategy}: {i+1}/{len(records)}',flush=True)
    write_json(meta, dict(input_sha256=input_hash, count=len(output), strategy=strategy, model=api.PERSON_ENGINE))
    return output


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--cached-only', action='store_true', help='Ablations only; no final config freeze')
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True)
    if (OUT/'synth_test_run_started.json').exists() or (OUT/'final_config.json').exists() and 'source_hashes' in json.loads((OUT/'final_config.json').read_text(encoding='utf-8')):
        raise RuntimeError('Final configuration frozen; further DEV tuning is prohibited')
    import main as api
    assert api.PERSON_ENGINE == api.PERSON_MODEL, 'Fallback prohibited for evaluation'
    synth = read_jsonl(ART/'synthetic_person_predictions.jsonl')
    assert len(synth) == 500
    indo = selected_indonlu_dev()
    config = dict(legacy=True, threshold=.64, merge_adjacent=False, filter_lexical_mentions=False, aggregation_strategy='simple')
    baseline_s = evaluate(post(synth, config, api))
    baseline_i = evaluate(post(indo, config, api))
    # Recorded API predictions have rounded scores; use them for the old-result comparison.
    historical_s = evaluate(synth)
    table = []
    def measure(label, candidate, sraw=synth, iraw=indo, force=False):
        nonlocal config
        sp = post(sraw, candidate, api)
        ip = post(iraw, candidate, api)
        sm, im = evaluate(sp), evaluate(ip)
        previous = table[-1]['accepted_indonlu'] if table else baseline_i
        accepted = acceptable(im, baseline_i) and acceptable(im, previous)
        row = dict(step=label, config=candidate.copy(), synthetic=sm, indonlu=im,
                   raw_split_names=split_count(sraw, 'raw_all' if 'raw_all' in sraw[0] else 'pred_all'),
                   post_split_names=split_count(sp), accepted=accepted,
                   accepted_indonlu=im if accepted else previous)
        table.append(row)
        if accepted:
            config = candidate.copy()
        print(json.dumps(dict(step=label,accepted=accepted,synth_strict=sm['strict']['f1'],synth_partial=sm['partial']['f1'],K4=sm['k4'],indo_strict=im['strict']['f1'],indo_partial=im['partial']['f1'])),flush=True)
        return row
    measure('baseline', config)
    measure('a_remove_trailing_common_limit_org',dict(config,legacy=False))
    measure('b_merge_single_space',dict(config,merge_adjacent=True))
    structural = config.copy()
    strategy_rows = [dict(strategy='simple', synthetic=table[-1]['synthetic'], indonlu=table[-1]['indonlu'],
                          raw_split_names=table[-1]['raw_split_names'],post_split_names=table[-1]['post_split_names'],eligible=True)]
    raw_by_strategy = {'simple': (synth,indo)}
    if not args.cached_only:
        for strategy in ('first','average','max'):
            ss = infer(synth,strategy,api,'synth_dev')
            ii = infer(indo,strategy,api,'indonlu_dev')
            raw_by_strategy[strategy] = (ss,ii)
            sm = evaluate(post(ss,structural,api)); im = evaluate(post(ii,structural,api))
            row = dict(strategy=strategy, synthetic=sm,indonlu=im,
                       raw_split_names=split_count(ss,'raw_all'),post_split_names=split_count(post(ss,structural,api)),
                       eligible=acceptable(im,baseline_i) and acceptable(im,table[-1]['accepted_indonlu']))
            strategy_rows.append(row)
            print('AGGREGATION',strategy,sm['strict']['f1'],sm['partial']['f1'],row['eligible'],flush=True)
        eligible = [r for r in strategy_rows if r['eligible']]
        # Fixed DEV selection criterion, no TEST input: partial F1, strict F1, simplicity.
        best = max(eligible,key=lambda r:(r['synthetic']['partial']['f1'],r['synthetic']['strict']['f1'],r['strategy']=='simple'))
        config = dict(structural,aggregation_strategy=best['strategy'])
        chosen_s, chosen_i = raw_by_strategy[best['strategy']]
        measure('c_aggregation_'+best['strategy'],config,chosen_s,chosen_i)
    else:
        chosen_s, chosen_i = synth,indo
    measure('e_lexical_context',dict(config,filter_lexical_mentions=True),chosen_s,chosen_i)
    sweep = []
    guard_before_sweep = table[-1]['accepted_indonlu']
    for k in range(40,86,5):
        candidate = dict(config,threshold=k/100)
        sm = evaluate(post(chosen_s,candidate,api)); im = evaluate(post(chosen_i,candidate,api))
        sweep.append(dict(threshold=k/100,synthetic=sm,indonlu=im,eligible=acceptable(im,baseline_i) and acceptable(im,guard_before_sweep)))
    eligible = [r for r in sweep if r['eligible']]
    # Require guard and prefer meeting both project targets; if none, maximize partial F1 honestly.
    targets = [r for r in eligible if r['synthetic']['partial']['recall'] >= .85 and r['synthetic']['k4']['total_rate'] <= .05]
    best = max(targets or eligible,key=lambda r:(r['synthetic']['partial']['f1'],r['synthetic']['strict']['f1'],-abs(r['threshold']-.64)))
    measure('f_threshold_sweep',dict(config,threshold=best['threshold']),chosen_s,chosen_i)
    final_s, final_i = post(chosen_s,config,api), post(chosen_i,config,api)
    cases = {case:evaluate([r for r in final_s if r['case']==case and not r['control']]) for case in ('normal','lower')}
    paired = None
    if not args.cached_only:
        # Case-only intervention on every originally normal DEV prompt; ASCII Faker
        # names preserve character length and gold offsets. No gold-dependent rescue.
        originals = [r for r in chosen_s if r['case']=='normal' and not r['control']]
        lower = []
        for r in originals:
            text = r['text'].lower()
            assert len(text)==len(r['text'])
            gold = [dict(g,value=text[g['start']:g['end']]) for g in r['gold_person']]
            lower.append(dict(r,text=text,gold_person=gold))
        lower_raw = infer(lower,config['aggregation_strategy'],api,'synth_dev_paired_lower')
        paired = dict(normal=evaluate(post(originals,config,api)),lowercase=evaluate(post(lower_raw,config,api)))
    # Production timing measured end-to-end separately; old cached timing is not
    # silently compared to replay-only postprocessing latency.
    payload = dict(baseline_historical=historical_s,baseline_indonlu=baseline_i,steps=table,
                   aggregation=strategy_rows,sweep=sweep,final_config=config,
                   final_synthetic=evaluate(final_s),final_indonlu=evaluate(final_i),by_case=cases,paired_case=paired,
                   hashes={'synth_dev':sha(ART/'synthetic_person_prompts.jsonl'),'indonlu_split':sha(ART/'split_dev_test.json')})
    write_json(OUT/'dev_experiments.json',payload)
    for name,records in [('synth_dev_final',final_s),('indonlu_dev_final',final_i)]:
        (OUT/f'{name}.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in records),encoding='utf-8')
    if not args.cached_only:
        frozen = dict(config=config,selection='DEV only: guard cumulative+incremental; prefer partial R>=.85 and K4 total<=.05; maximize partial F1, strict F1',
                      synth_test_sha256=json.loads((ART/'synth_test_manifest.json').read_text(encoding='utf-8')).get('sha256'),
                      dev_results_sha256=sha(OUT/'dev_experiments.json'))
        write_json(OUT/'final_config.json',frozen)
    print('DEV results written; held-out not opened or inferred.',flush=True)


if __name__ == '__main__':
    main()
