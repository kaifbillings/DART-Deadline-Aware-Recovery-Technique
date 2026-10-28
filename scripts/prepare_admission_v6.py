"""Freeze prospective v6 validation, with no tuning on confirmation outcomes."""
import argparse
import json
import random
from pathlib import Path
from dart.runtime import file_hash, write_json
from dart.settings import implementation_hash

p = argparse.ArgumentParser()
p.add_argument('stage', choices=['screen', 'confirmation'])
args = p.parse_args()
profile_path = Path('configs/frozen/orin-loaded-v6/profile.json')
profile = json.loads(profile_path.read_text(encoding='utf-8'))
assert profile['implementation_sha256'] == implementation_hash()
output = Path('configs/studies/admission-v6') / (args.stage + '.json')
if output.exists():
    raise FileExistsError(output)
if args.stage == 'screen':
    old = json.loads(Path('configs/studies/admission-v5/confirmation.json').read_text(encoding='utf-8'))
    base = dict(old['base_parameters'], split='layer2', early_admission_reserve_slots=3,
                admission_resume_pending=1, capacity_fallback='local', pressure_reserve_slots=3,
                overhead_ms=profile['local_dispatch']['p99_ms'],
                guard_ms=1 + profile['event_loop_lag']['p99_ms'])
    prototypes = []
    for policy, variant, parameters in [
        ('local', 'local', {}), ('no_recovery', 'no_recovery', {}),
        ('immediate', 'immediate-pressure-3-early-3', {}),
        ('fixed', 'fixed-pressure-3-early-3-timeout-240', {'fixed_ms': 240}),
        ('adaptive', 'adaptive-pressure-3-early-3-timeout-120', {'fixed_ms': 120}),
        ('deadline', 'deadline-pressure-3-early-3-reserve-2', {'arrival_reserve_prefixes': 2}),
    ]:
        prototypes.append(dict(policy=policy, variant=variant, parameters=parameters))
    plan = dict(purpose='tuning', base_parameters=base,
                profile_sha256=file_hash(profile_path), implementation_sha256=implementation_hash(),
                manifest_sha256=old['manifest_sha256'],
                method='Fixed common early reserve 3/resume 1; prior policy timer selections retained. No v6 parameter search. All outcomes retained; DART must match paired local J and timely completion in every condition/seed before confirmation.')
    seeds = range(6700, 6702)
else:
    source = Path('configs/studies/admission-v6/screen.json')
    plan = json.loads(source.read_text(encoding='utf-8'))
    audit_path = Path('reports/admission-v6/screen/audit.json')
    audit = json.loads(audit_path.read_text(encoding='utf-8'))
    assert audit['complete_trials'] == 24 and audit['plan_sha256'] == file_hash(source)
    rows = json.loads(Path('reports/admission-v6/screen/rows.json').read_text(encoding='utf-8'))
    local = {(r['scenario'], r['seed']): r for r in rows if r['policy'] == 'local'}
    dart = [r for r in rows if r['policy'] == 'deadline']
    assert len(dart) == 4
    assert all(r['J'] >= local[r['scenario'], r['seed']]['J'] and
               r['deadline_completion_rate'] >= local[r['scenario'], r['seed']]['deadline_completion_rate'] for r in dart), 'DART failed the service gate; do not confirm'
    prototypes = [c for c in plan['cases'] if c['seed'] == 6700 and c['scenario'] == 'healthy']
    assert len(prototypes) == 6
    plan.update(source_screen_sha256=file_hash(source), screen_audit_sha256=file_hash(audit_path))
    seeds = range(6800, 6805)
cases = []
for seed in seeds:
    for scenario in ('healthy', 'response_stall'):
        block = [dict(c, name=f'layer2-{scenario}-{c["variant"]}-{seed}',
                      block=f'layer2-{scenario}-{seed}', split='layer2', seed=seed,
                      rate=25, deadline_ms=500, duration=30, scenario=scenario,
                      response_hold_ms=500 if scenario == 'response_stall' else 0,
                      stall_intervals_seconds=[[6, 18]] if scenario == 'response_stall' else [])
                 for c in prototypes]
        random.Random(seed * 2 + (scenario == 'response_stall')).shuffle(block)
        cases.extend(block)
plan['cases'] = cases
write_json(output, plan)
print(output)
