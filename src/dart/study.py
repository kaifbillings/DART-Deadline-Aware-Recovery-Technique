"""Small, resumable tuning-only screens; never a replacement for held-out evaluation."""
import argparse
import json
from pathlib import Path
import random
import subprocess
import sys
import time

from .dataset import validate_partition
from .experiment import atomic_json, validate_trial, wait_idle
from .runtime import file_hash
from .settings import implementation_hash


def plans(profile):
    screen, tuning = [], []
    for rate in (10, 25, 40):
        for deadline in (150, 500):
            block = f'screen-{rate}-{deadline}'
            routes = [('local', 'layer3')] + [('no_recovery', s) for s in ('layer1', 'layer2', 'layer3')]
            random.Random(block).shuffle(routes)
            for policy, split in routes:
                screen.append(dict(name=f'{block}-{policy}-{split}', block=block, policy=policy,
                    split=split, seed=3000, rate=rate, deadline_ms=deadline, duration=10,
                    response_hold_ms=0, stall_intervals_seconds=[], scenario='healthy', parameters={}))
    selected = min(profile['splits'], key=lambda s: profile['splits'][s]['split_end_to_end']['p95_ms'])
    candidates = [('local', 'local', {}), ('no_recovery', 'no_recovery', {}), ('immediate', 'immediate', {})]
    for value in (20, 60, 120):
        candidates += [(f'fixed-{value}', 'fixed', {'fixed_ms': value}),
                       (f'adaptive-{value}', 'adaptive', {'fixed_ms': value})]
    for value in (.18, 5, 15):
        candidates.append((f'deadline-{value}', 'deadline', {'margin_ms': value}))
    for scenario in ('healthy', 'response_stall'):
        order = list(candidates)
        random.Random(scenario).shuffle(order)
        for name, policy, params in order:
            tuning.append(dict(name=f'tune-{scenario}-{name}', block=f'tune-{scenario}',
                variant=name, policy=policy, split=selected, seed=4000, rate=10,
                deadline_ms=250, duration=6, response_hold_ms=500 if scenario != 'healthy' else 0,
                stall_intervals_seconds=[[1, 4]] if scenario != 'healthy' else [],
                scenario=scenario, parameters=params))
    return screen, tuning


def trial(case):
    phase = random.Random(case['seed']).random() / case['rate']
    offsets = [i / case['rate'] + phase for i in range(int(case['rate'] * case['duration']) + 1)
               if i / case['rate'] + phase < case['duration']]
    result = dict(paired_block=case['block'], policy=case['policy'], seed=case['seed'],
        deadline_ms=case['deadline_ms'], duration_seconds=case['duration'], arrivals_seconds=offsets,
        outage_intervals_seconds=[], stall_intervals_seconds=case['stall_intervals_seconds'],
        response_hold_ms=case['response_hold_ms'], scenario=case['scenario'])
    validate_trial(result, case['duration'])
    return result


def summary(out, plan, index):
    rows = []
    for i, case in enumerate(plan['cases']):
        entry = index['runs'].get(str(i), {})
        row = dict(case, status=entry.get('status', 'not_run'))
        if row['status'] == 'complete':
            report = json.loads((out / entry['report']).read_text())
            row.update(summary=report['summary'], work=report['work'])
        rows.append(row)
    return {'kind': 'exploratory_tuning_screen', 'rows': rows,
            'limitation': 'One seed per condition; no confidence intervals, significance claims, or evaluation data. Tuning scores require fresh-seed confirmation.'}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('command', choices=['prepare', 'run'])
    p.add_argument('--profile', required=True)
    p.add_argument('--manifest', required=True)
    p.add_argument('--output-dir', required=True)
    p.add_argument('--plan')
    p.add_argument('--base-settings', default='configs/frozen/orin-mac-wifi-v1/tuning-settings.json')
    p.add_argument('--host')
    p.add_argument('--port', type=int, default=50051)
    p.add_argument('--dataset-root', default='data/imagenet')
    p.add_argument('--resume', action='store_true')
    args = p.parse_args()
    validate_partition(args.manifest, 'tuning')
    profile = json.loads(Path(args.profile).read_text())
    out = Path(args.output_dir)
    if args.command == 'prepare':
        out.mkdir(parents=True, exist_ok=False)
        for name, cases in zip(('feasibility', 'timeout-stalls'), plans(profile)):
            atomic_json(out / (name + '.json'), {'purpose': 'tuning', 'cases': cases,
                'profile_sha256': file_hash(args.profile), 'manifest_sha256': file_hash(args.manifest),
                'implementation_sha256': implementation_hash(),
                'base_parameters': json.loads(Path(args.base_settings).read_text())['parameters'],
                'stall_semantics': 'Requests selected by shared arrival offset; helper holds reply after computing, without closing socket or delaying health probes. Not a GPU pause or packet blackhole.'})
        return
    if not args.plan or not args.host:
        p.error('run requires --plan and --host')
    plan = json.loads(Path(args.plan).read_text())
    if (plan['purpose'] != 'tuning' or plan['implementation_sha256'] != implementation_hash()
            or plan['profile_sha256'] != file_hash(args.profile)
            or plan['manifest_sha256'] != file_hash(args.manifest)):
        raise ValueError('Study source or input checksum mismatch')
    config = {k: v for k, v in vars(args).items() if k != 'resume'}
    config.update(plan_sha256=file_hash(args.plan), implementation_sha256=implementation_hash())
    if args.resume:
        if json.loads((out / 'configuration.json').read_text()) != config:
            raise ValueError('Resume configuration changed')
        index = json.loads((out / 'index.json').read_text())
    else:
        out.mkdir(parents=True, exist_ok=False)
        atomic_json(out / 'configuration.json', config)
        index = {'runs': {}}
    for i, case in enumerate(plan['cases']):
        previous = index['runs'].get(str(i), {})
        if previous.get('status') == 'complete':
            if file_hash(out / previous['report']) != previous['sha256']:
                raise ValueError('Completed report changed')
            continue
        attempt = previous.get('attempt', 0) + 1
        stem = f'{i:03d}-{case["name"]}-attempt{attempt}'
        spec = trial(case)
        atomic_json(out / (stem + '-input.json'), spec)
        report_path = out / (stem + '.json')
        params = dict(plan['base_parameters'], **case['parameters'])
        params.update(policy=case['policy'], split=case['split'], purpose='tuning')
        params.pop('trial_timeout')
        command = [sys.executable, '-m', 'dart.queued', '--trial', str(out / (stem + '-input.json')),
            '--profile', args.profile, '--manifest', args.manifest, '--dataset-root', args.dataset_root,
            '--host', args.host, '--port', str(args.port), '--output', str(report_path)]
        for key, value in params.items():
            command += ['--' + key.replace('_', '-'), str(value)]
        entry = dict(status='running', attempt=attempt, report=report_path.name)
        index['runs'][str(i)] = entry
        atomic_json(out / 'index.json', index)
        started = time.monotonic()
        try:
            wait_idle(args.host, args.port, profile['identity'], probe_timeout=params['health_timeout'])
            with (out / (stem + '.log')).open('w') as log:
                completed = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, timeout=180)
            if completed.returncode:
                raise ValueError(f'Child exit {completed.returncode}; see log')
            report = json.loads(report_path.read_text())
            if (report['summary']['submitted'] != len(spec['arrivals_seconds'])
                    or report['activation_remaining_bytes'] != 0
                    or report['profile_sha256'] != plan['profile_sha256']
                    or report['input_manifest_sha256'] != plan['manifest_sha256']
                    or report['trial_sha256'] != file_hash(out / (stem + '-input.json'))):
                raise ValueError('Study accounting or provenance mismatch')
            entry.update(status='complete', sha256=file_hash(report_path))
        except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
            entry.update(status='invalid', error=str(exc))
        entry['elapsed_seconds'] = time.monotonic() - started
        atomic_json(out / 'index.json', index)
        atomic_json(out / 'summary.json', summary(out, plan, index))
        print(f'{i+1}/{len(plan["cases"])} {case["name"]}: {entry["status"]}', flush=True)
        if entry['status'] != 'complete':
            raise SystemExit(1)


if __name__ == '__main__':
    main()
