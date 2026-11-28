"""Derive a reproducible experiment freeze using calibration data only."""
import argparse
import json
import math
from pathlib import Path

from .planning import make_plan
from .settings import implementation_hash
from .runtime import file_hash, write_json


def derive(report):
    if report.get('kind') != 'representative_calibration' or report['full']['count'] < 1000:
        raise ValueError('A completed representative calibration with >=1000 images is required')
    if (report['environment'].get('device') != 'cuda' or report['identity'].get('model') != 'resnet50'
            or len(set(report['image_ids'])) != report['full']['count']):
        raise ValueError('Unique calibration images on the intended CUDA ResNet-50 deployment required')
    for split in report['splits'].values():
        if any(split[k]['count'] != report['full']['count'] for k in
               ('prefix', 'host_suffix', 'remote_roundtrip', 'helper_execution', 'split_end_to_end')):
            raise ValueError('Incomplete calibration cannot be frozen')
    chosen = min(report['splits'], key=lambda s: report['splits'][s]['split_end_to_end']['p95_ms'])
    samples = report['splits'][chosen]
    ceil_ms = lambda v: math.ceil(v * 100) / 100
    # Suffix p95 is already included by load_costs; reserve only the p99 excess.
    params = dict(purpose='evaluation', model='resnet50', weights='pretrained', device='cuda',
        split=chosen, max_images=math.ceil(.9 * 1000 / report['full']['p95_ms'] * 30) + 1,
        fixed_ms=ceil_ms(samples['remote_roundtrip']['p95_ms']),
        margin_ms=ceil_ms(max(0, samples['host_suffix']['p99_ms'] - samples['host_suffix']['p95_ms'])),
        overhead_ms=ceil_ms(report['local_dispatch']['p99_ms']),
        guard_ms=ceil_ms(report['event_loop_lag']['p99_ms']), max_live=8,
        activation_limit_bytes=16 * 1024 * 1024,
        transport_timeout=max(2., ceil_ms(samples['remote_roundtrip']['max_ms'] * 2) / 1000),
        health_interval=max(.05, ceil_ms(report['health_probe']['p99_ms'] * 5) / 1000),
        health_timeout=max(.5, ceil_ms(report['health_probe']['max_ms'] * 2) / 1000),
        trial_timeout=180, capacity_fallback="reject", arrival_reserve_prefixes=0, pressure_reserve_slots=0, early_admission_reserve_slots=0, admission_resume_pending=1, admission_scheduling="aggregate", recovery_dispatch="eager")
    return params


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--calibration', required=True)
    p.add_argument('--partitions', required=True)
    p.add_argument('--output-dir', required=True)
    args = p.parse_args()
    report = json.loads(Path(args.calibration).read_text())
    partitions = Path(args.partitions)
    index = json.loads((partitions / 'index.json').read_text())
    if report['input_manifest_sha256'] != index['partitions']['calibration']['sha256']:
        raise ValueError('Calibration partition checksum mismatch')
    for part in index['partitions'].values():
        if file_hash(partitions / part['file']) != part['sha256']:
            raise ValueError('Partition index checksum mismatch')
    params = derive(report)
    out = Path(args.output_dir)
    out.mkdir(parents=True, exist_ok=False)
    # Raw measurements remain in the evidence archive; this portable profile
    # carries their hash and summaries, without device addresses or data paths.
    compact = lambda v: {k: x for k, x in v.items() if k != 'samples_ms'}
    profile = {k: report[k] for k in ('kind', 'cost_contract', 'identity', 'environment', 'input_manifest_sha256')}
    profile.update(full=compact(report['full']),
        splits={s: {k: compact(v) if isinstance(v, dict) else v for k, v in data.items()}
                for s, data in report['splits'].items()},
        calibration_sha256=file_hash(args.calibration), elapsed_seconds=report['elapsed_seconds'],
        health_probe=compact(report['health_probe']), event_loop_lag=compact(report['event_loop_lag']),
        local_dispatch=compact(report['local_dispatch']))
    write_json(out / 'profile.json', profile)
    for purpose, seed_start in (('tuning', 1000), ('evaluation', 10000)):
        plan = make_plan(1000 / report['full']['p95_ms'], report['full']['p95_ms'],
                         seed_start=seed_start, purpose=purpose, jitter=True)
        plan['reference_rate_definition'] = '1000 / calibrated local p95 milliseconds; conservative reference, not measured saturation capacity'
        write_json(out / (purpose + '-plan.json'), plan)
        write_json(out / (purpose + '-settings.json'), {'schema': 1, 'implementation_sha256': implementation_hash(),
            'parameters': dict(params, purpose=purpose),
            'inputs': {'plan_sha256': file_hash(out / (purpose + '-plan.json')),
                       'profile_sha256': file_hash(out / 'profile.json'),
                       'manifest_sha256': index['partitions'][purpose]['sha256']},
            'calibration_sha256': file_hash(args.calibration),
            'selection_rule': 'Lowest healthy split end-to-end p95; fixed timeout remote p95; local suffix p99 excess, dispatch p99, event-loop p99 separately budgeted.',
            'adaptive_constants': {'alpha': .2, 'multiplier': 4, 'initial_mean': 'fixed_ms', 'initial_deviation': 0},
            'network_scope': 'Natural direct Wi-Fi; source TCP disconnect proxy. No controlled bandwidth, delay, packet loss or netem.',
            'baseline_tuning': 'Calibration-derived preregistration; no J-based parameter search. Adaptive constants remain pre-existing defaults.',
            'conditions': 'Same devices, software, 25 W Orin mode, Wi-Fi power save off, no competing jobs; recheck after network or power changes.',
            'healthy_split_beats_local_p95': report['splits'][params['split']]['split_end_to_end']['p95_ms'] < report['full']['p95_ms']})
    print(json.dumps(params, indent=2))


if __name__ == '__main__':
    main()
