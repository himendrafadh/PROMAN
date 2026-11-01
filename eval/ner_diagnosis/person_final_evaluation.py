"""Freeze production hashes, measure DEV latency, then run SYNTH-TEST or SYNTH-TEST-2 once.

Never calls the DEV tuner and has no IndoNLU TEST mode. A persistent exclusive
marker is created BEFORE any held-out prompt is opened or inference is run.
Failed/interrupted runs cannot be silently retried. Metrics/report generation
can be repeated on saved predictions without another model invocation.
"""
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
os.environ['HF_HUB_OFFLINE'] = '1'
os.environ['TRANSFORMERS_OFFLINE'] = '1'
from person_metrics import evaluate


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path: Path):
    return json.loads(path.read_text(encoding='utf-8'))


def write_json(path: Path, value, exclusive: bool = False):
    with path.open('x' if exclusive else 'w', encoding='utf-8') as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2)


def source_hashes():
    paths = [
        'main.py',
        'person_postprocessing.py',
        'eval/ner_diagnosis/person_metrics.py',
        'eval/ner_diagnosis/person_final_evaluation.py',
    ]
    return {p: sha(ROOT / p) for p in paths}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['freeze', 'freeze2', 'latency-dev', 'test', 'test2'])
    args = parser.parse_args()

    if args.mode == 'freeze2':
        frozen_test2_path = OUT / 'final_config_test2.json'
        marker2 = OUT / 'synth_test2_run_started.json'
        if marker2.exists() or frozen_test2_path.exists():
            raise RuntimeError('TEST-2 configuration already frozen or TEST-2 run started')
        
        # Verify lock
        lock_path = ART / 'synth_test2_lock.json'
        assert lock_path.exists(), 'synth_test2_lock.json missing'
        lock = read_json(lock_path)
        manifest2 = read_json(ART / 'synth_test2_manifest.json')
        assert sha(ART / 'synth_test2_frozen.jsonl') == manifest2['sha256'] == lock['frozen_sha256']

        import main as api
        cfg = {
            'legacy': False,
            'threshold': api.PERSON_SCORE_THRESHOLD,
            'merge_adjacent': api.PERSON_MERGE_ADJACENT,
            'filter_lexical_mentions': api.PERSON_FILTER_LEXICAL_MENTIONS,
            'aggregation_strategy': api.PERSON_AGGREGATION_STRATEGY,
            'recovery_threshold': api.PERSON_RECOVERY_THRESHOLD,
        }
        
        frozen_data = {
            'config': cfg,
            'selection': 'P2 (closed-class honorifics boundary cleanliness + trim after merge + standalone discard) and P3 (token-level PER probability recovery at threshold=0.14). All gates passed on DEV.',
            'synth_test2_sha256': manifest2['sha256'],
            'test2_manifest_sha256': sha(ART / 'synth_test2_manifest.json'),
            'test2_lock_sha256': sha(lock_path),
            'source_hashes': source_hashes(),
            'environment': {'torch_threads': 2, 'offline': True},
            'frozen_unix': time.time(),
        }
        write_json(frozen_test2_path, frozen_data, exclusive=True)
        print('Production configuration and source hashes for TEST-2 frozen. TEST-2 not opened.')
        print(json.dumps(frozen_data, ensure_ascii=False, indent=2))
        return

    if args.mode == 'test2':
        frozen_test2_path = OUT / 'final_config_test2.json'
        assert frozen_test2_path.exists(), 'TEST-2 configuration not frozen yet. Run freeze2 first.'
        frozen = read_json(frozen_test2_path)
        
        # Verify code integrity
        current_hashes = source_hashes()
        for p, h in frozen['source_hashes'].items():
            assert current_hashes[p] == h, f'Frozen code changed for {p}: {current_hashes[p]} != {h}'
            
        manifest2 = read_json(ART / 'synth_test2_manifest.json')
        assert frozen['test2_manifest_sha256'] == sha(ART / 'synth_test2_manifest.json')
        assert frozen['synth_test2_sha256'] == manifest2['sha256']
        source = ART / 'synth_test2_frozen.jsonl'
        assert sha(source) == frozen['synth_test2_sha256']
        
        marker2 = OUT / 'synth_test2_run_started.json'
        write_json(
            marker2,
            dict(
                status='started',
                final_config_sha256=sha(frozen_test2_path),
                test2_sha256=frozen['synth_test2_sha256'],
                started_unix=time.time(),
            ),
            exclusive=True,
        )

        import torch
        torch.set_num_threads(frozen['environment']['torch_threads'])
        import main as api
        c = frozen['config']
        assert not c['legacy']
        assert api.PERSON_ENGINE == api.PERSON_MODEL, 'Fallback prohibited'
        assert api.PERSON_AGGREGATION_STRATEGY == c['aggregation_strategy']
        assert api.PERSON_SCORE_THRESHOLD == c['threshold']
        assert api.PERSON_MERGE_ADJACENT == c['merge_adjacent']
        assert api.PERSON_FILTER_LEXICAL_MENTIONS == c['filter_lexical_mentions']
        assert api.PERSON_RECOVERY_THRESHOLD == c['recovery_threshold']
        
        # Warmup
        api.sanitize_prompt(api.PromptRequest(text='Andi bertemu Siti.'))
        
        prediction_path = OUT / 'synth_test2_predictions.jsonl'
        records = []
        with prediction_path.open('x', encoding='utf-8') as handle, source.open(encoding='utf-8') as inputs:
            for i, line in enumerate(inputs):
                prompt = json.loads(line)
                start = time.perf_counter()
                response = api.sanitize_prompt(api.PromptRequest(text=prompt['text']))
                latency = (time.perf_counter() - start) * 1000
                preds = [
                    dict(
                        entity_type=e.entity_type,
                        start=e.start,
                        end=e.end,
                        score=e.score,
                        value=prompt['text'][e.start:e.end],
                    )
                    for e in response.extracted_entities
                ]
                record = dict(prompt, pred_all=preds, latency_ms=latency, masked_text=response.masked_text)
                assert (record['masked_text'] != record['text']) == bool(preds)
                records.append(record)
                handle.write(json.dumps(record, ensure_ascii=False) + '\n')
                handle.flush()
                if len(records) % 100 == 0:
                    print(f'synth_test2: {len(records)}/500', flush=True)

        assert len(records) == 500
        summary = evaluate(records)
        summary['audit'] = {
            'prediction_sha256': sha(prediction_path),
            'final_config_sha256': sha(frozen_test2_path),
            'input_sha256': sha(source),
            'inference_passes': 1,
            'warmup_included': False,
            'timing_scope': 'sanitize_prompt: model + all recognizers + postprocess + anonymizer + response',
            'environment': dict(
                torch_version=torch.__version__,
                threads=torch.get_num_threads(),
                device='cpu',
            ),
        }
        write_json(OUT / 'synth_test2_metrics.json', summary, exclusive=True)
        write_json(
            OUT / 'synth_test2_run_completed.json',
            dict(
                status='completed',
                count=500,
                prediction_sha256=sha(prediction_path),
                metrics_sha256=sha(OUT / 'synth_test2_metrics.json'),
                final_config_sha256=sha(frozen_test2_path),
                completed_unix=time.time(),
            ),
            exclusive=True,
        )
        print('SYNTH-TEST-2 run completed successfully!')
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return

    # Legacy modes (for TEST-1 and DEV)
    frozen_path = OUT / 'final_config.json'
    frozen = read_json(frozen_path)
    marker = OUT / 'synth_test_run_started.json'
    if args.mode == 'freeze':
        if marker.exists() or 'source_hashes' in frozen:
            raise RuntimeError('Already frozen or TEST started; refusing to overwrite')
        frozen['source_hashes'] = source_hashes()
        frozen['test_manifest_sha256'] = sha(ART / 'synth_test_manifest.json')
        frozen['environment'] = {'torch_threads': 2, 'offline': True}
        write_json(frozen_path, frozen)
        print('Production configuration and source hashes frozen. TEST not opened.')
        return

    assert frozen['source_hashes'] == source_hashes(), 'Frozen code changed'
    assert frozen['test_manifest_sha256'] == sha(ART / 'synth_test_manifest.json')
    assert frozen['synth_test_sha256'] == read_json(ART / 'synth_test_manifest.json')['sha256']
    assert sha(OUT / 'dev_experiments.json') == frozen['dev_results_sha256']
    import torch
    torch.set_num_threads(frozen['environment']['torch_threads'])
    import main as api
    c = frozen['config']
    assert not c['legacy']
    assert api.PERSON_ENGINE == api.PERSON_MODEL, 'Fallback prohibited'
    assert api.PERSON_AGGREGATION_STRATEGY == c['aggregation_strategy']
    assert api.PERSON_SCORE_THRESHOLD == c['threshold']
    assert api.PERSON_MERGE_ADJACENT == c['merge_adjacent']
    assert api.PERSON_FILTER_LEXICAL_MENTIONS == c['filter_lexical_mentions']
    api.sanitize_prompt(api.PromptRequest(text='Andi bertemu Siti.'))
    if args.mode == 'test':
        write_json(
            marker,
            dict(
                status='started',
                final_config_sha256=sha(frozen_path),
                test_sha256=frozen['synth_test_sha256'],
                started_unix=time.time(),
            ),
            exclusive=True,
        )
        source = ART / 'synth_test_frozen.jsonl'
        assert sha(source) == frozen['synth_test_sha256']
        name = 'synth_test'
    else:
        if marker.exists():
            raise RuntimeError('DEV rerun forbidden after TEST started')
        source = ART / 'synthetic_person_prompts.jsonl'
        name = 'synth_dev_live'
    prediction_path = OUT / f'{name}_predictions.jsonl'
    records = []
    with prediction_path.open('x', encoding='utf-8') as handle, source.open(encoding='utf-8') as inputs:
        for line in inputs:
            prompt = json.loads(line)
            start = time.perf_counter()
            response = api.sanitize_prompt(api.PromptRequest(text=prompt['text']))
            latency = (time.perf_counter() - start) * 1000
            preds = [
                dict(
                    entity_type=e.entity_type,
                    start=e.start,
                    end=e.end,
                    score=e.score,
                    value=prompt['text'][e.start:e.end],
                )
                for e in response.extracted_entities
            ]
            record = dict(prompt, pred_all=preds, latency_ms=latency, masked_text=response.masked_text)
            assert (record['masked_text'] != record['text']) == bool(preds)
            records.append(record)
            handle.write(json.dumps(record, ensure_ascii=False) + '\n')
            handle.flush()
            if len(records) % 100 == 0:
                print(f'{name}: {len(records)}/500', flush=True)
    assert len(records) == 500
    summary = evaluate(records)
    summary['audit'] = {
        'prediction_sha256': sha(prediction_path),
        'final_config_sha256': sha(frozen_path),
        'input_sha256': sha(source),
        'inference_passes': 1,
        'warmup_included': False,
        'timing_scope': 'sanitize_prompt: model + all recognizers + postprocess + anonymizer + response',
        'environment': dict(
            torch_version=torch.__version__,
            threads=torch.get_num_threads(),
            device='cpu',
        ),
    }
    write_json(OUT / f'{name}_metrics.json', summary, exclusive=True)
    if args.mode == 'test':
        write_json(
            OUT / 'synth_test_run_completed.json',
            dict(
                status='completed',
                count=500,
                prediction_sha256=sha(prediction_path),
                metrics_sha256=sha(OUT / 'synth_test_metrics.json'),
                final_config_sha256=sha(frozen_path),
                completed_unix=time.time(),
            ),
            exclusive=True,
        )
    print(json.dumps(summary, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
