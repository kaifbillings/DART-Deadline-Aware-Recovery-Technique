"""Calibration-partition network checks and synthetic controller diagnostics.

Not a service-preservation study or held-out evaluation. Never selects timers.
Run after loaded calibration finishes, with an idle matching Mac helper.
"""
import argparse
import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
import time
import uuid

from dart import queued
from dart.calibrate import stats
from dart.connectivity import probe
from dart.dataset import load_records, validate_partition
from dart.models import SplitResNet
from dart.profile import load_costs
from dart.recovery import remote_attempt
from dart.runtime import configure, device_for, file_hash, write_json
from dart.settings import implementation_hash

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--host', required=True)
p.add_argument('--profile', required=True)
p.add_argument('--output', required=True)
p.add_argument('--recovery-dispatch', choices=['eager', 'reserved'], default='eager')
p.add_argument('--controller-only', action='store_true', help='Reuse prior network validation; run only controller diagnostics')
a = p.parse_args()
out = Path(a.output)
if out.exists():
    raise FileExistsError(out)
out.mkdir(parents=True)
manifest = 'configs/frozen/imagenet-partitions-v1/calibration.json'
validate_partition(manifest, 'calibration')
profile = json.loads(Path(a.profile).read_text())
assert profile['implementation_sha256'] == implementation_hash()
configure('.cache/torch')
model = SplitResNet('resnet50', 'pretrained', device_for('cuda'))
records = [] if a.controller_only else load_records(manifest, 'data/imagenet', 200, 6000)
network = []
run_id = str(uuid.uuid4())
for split in (() if a.controller_only else ('layer2', 'layer3')):
    samples, computes, probes, disagreements = [], [], [], 0
    for i, (path, label, image_id) in enumerate(records):
        x = model.input(path, 6000)
        expected = int(model.full(x).cpu().argmax())
        start = time.perf_counter()
        activation = model.prefix(x, split).cpu()
        result = remote_attempt(a.host, 50051, 10, dict(type='infer', identity=model.identity,
            run_id=run_id, request_id=f'{split}-{i}', split=split), activation)
        samples.append((time.perf_counter()-start)*1000)
        if result['error']:
            write_json(out/'network-failure.json', dict(split=split, image_id=image_id, result=result))
            raise RuntimeError(result['error'])
        disagreements += result['prediction'] != expected
        computes.append(result['compute_ms'])
        if i % 20 == 0:
            start = time.perf_counter()
            probe(a.host, 50051, 10, model.identity, True)
            probes.append((time.perf_counter()-start)*1000)
    network.append(dict(split=split, count=len(samples), prediction_disagreements=disagreements,
        split_roundtrip=stats(samples), helper_compute=stats(computes), health_probe=stats(probes)))
    write_json(out/'network.json', dict(kind='sequential_calibration_only', measurements=network,
        implementation_sha256=implementation_hash(), manifest_sha256=file_hash(manifest),
        image_ids=[r[2] for r in records], profile_sha256=file_hash(a.profile)))
    assert disagreements == 0
    print(f'Network {split}: {len(samples)} predictions agree', flush=True)

base = json.loads(Path('configs/studies/admission-v6/screen.json').read_text())['base_parameters']
base.update(admission_scheduling='per_request', recovery_dispatch=a.recovery_dispatch, purpose='development', host=a.host, port=50051,
    overhead_ms=profile.get('controller_overhead_ms', profile['local_dispatch']['p99_ms']), guard_ms=1+profile['event_loop_lag']['p99_ms'],
    rate=25, duration=2, deadline_ms=500, seed=7100, arrivals='fixed', image=None, label=None)
costs = load_costs(a.profile, model, 'layer2')
x = model.input(seed=7100)
expected = int(model.full(x).cpu().argmax())
activation = model.prefix(x, 'layer2').cpu()
costs['activation_bytes'] = activation.numel()*activation.element_size()
del activation
rows = []
for stalled in (False, True):
    for policy in ('local', 'no_recovery', 'immediate', 'fixed', 'adaptive', 'deadline'):
        args = SimpleNamespace(**dict(base, policy=policy, fixed_ms=120 if policy == 'adaptive' else 240,
            arrival_reserve_prefixes=2 if policy == 'deadline' else 0,
            stall_intervals=[[.4, 1.2]] if stalled else [], response_hold_ms=500 if stalled else 0))
        report = asyncio.run(queued.execute(args, model, costs, [x]))
        name = f'{policy}-{"stall" if stalled else "healthy"}'
        write_json(out/f'{name}.json', report)
        errors = [v for r in report['records'] for v in [r.get('prefix_attempt', {}), *r['attempts']] if v.get('error')]
        predictions = [v['prediction'] for r in report['records'] for v in r['attempts'] if v.get('prediction') is not None]
        assert not errors and all(v == expected for v in predictions)
        assert report['activation_remaining_bytes'] == report['activation_reserved_remaining_bytes'] == report['remote_remaining_requests'] == 0
        assert report['pending_peak_requests'] <= 8 and report['remote_peak_requests'] <= 8
        assert report['activation_committed_peak_bytes'] <= 16777216
        decisions = [(r['actual_submission']-r['early_admission']['time'])*1000 for r in report['records'] if 'early_admission' in r]
        rows.append(dict(name=name, summary=report['summary'], pending_peak=report['pending_peak_requests'],
            remote_peak=report['remote_peak_requests'], activation_peak=report['activation_committed_peak_bytes'],
            admission_duration=stats(decisions) if decisions else None))
        write_json(out/'controller-summary.json', dict(kind='synthetic_functional_not_service_gate',
            rows=rows, implementation_sha256=implementation_hash(), held_out_images_used=0))
        print(f'Controller {name}: bounds, predictions and cleanup passed', flush=True)
