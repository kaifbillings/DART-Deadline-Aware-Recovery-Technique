"""Freeze the prespecified comparison using one profile for both treatments."""
import json
import random
from pathlib import Path
from dart.runtime import file_hash, write_json
from dart.settings import implementation_hash
from dart.study import trial

profile_path = Path('configs/frozen/orin-reserved-v8/profile-controller.json')
profile = json.loads(profile_path.read_text())
assert profile['implementation_sha256'] == implementation_hash()
contexts = profile['controller_overhead_calibration']['contexts']
assert len(contexts) == 16
assert {c['recovery_dispatch'] for c in contexts} == {'eager', 'reserved'}
old = json.loads(Path('configs/studies/admission-v7/screen.json').read_text())
base = dict(old['base_parameters'], recovery_dispatch='eager',
    overhead_ms=profile['controller_overhead_ms'], guard_ms=1+profile['event_loop_lag']['p99_ms'])
prototypes = [c for c in old['cases'] if c['seed'] == 7200 and c['scenario'] == 'healthy']
cases = []
for seed in (7400, 7401):
    for scenario in ('healthy', 'response_stall'):
        block = []
        for prototype in prototypes:
            modes = ('eager', 'reserved') if prototype['policy'] not in ('local', 'no_recovery') else ('eager',)
            for mode in modes:
                variant = prototype['variant'] + ('-'+mode if len(modes) == 2 else '')
                block.append(dict(name=f'layer2-{scenario}-{variant}-{seed}',
                    block=f'layer2-{scenario}-{seed}', policy=prototype['policy'], variant=variant,
                    parameters=dict(prototype['parameters'], recovery_dispatch=mode), split='layer2', seed=seed,
                    rate=25, deadline_ms=500, duration=60, scenario=scenario,
                    response_hold_ms=500 if scenario == 'response_stall' else 0,
                    stall_intervals_seconds=[[12, 36]] if scenario == 'response_stall' else []))
        random.Random(seed*2+(scenario == 'response_stall')).shuffle(block)
        cases.extend(block)
assert len(cases) == 40 and sum(len(trial(c)['arrivals_seconds']) for c in cases) == 60000
for block in {c['block'] for c in cases}:
    group = [trial(c) for c in cases if c['block'] == block]
    assert len(group) == 10 and all(t['arrivals_seconds'] == group[0]['arrivals_seconds'] for t in group)
plan = dict(purpose='tuning', base_parameters=base, cases=cases,
    profile_sha256=file_hash(profile_path), implementation_sha256=implementation_hash(),
    manifest_sha256=old['manifest_sha256'],
    method='Prespecified eager versus reserved dispatch with shared calibration and unchanged caps. Every reserved/eager policy must match local-only J and timely completion in every condition/seed to qualify. Report all outcomes and source work versus both eager and local; no automatic confirmation or held-out use.',
    stall_semantics=old['stall_semantics'])
out = Path('configs/studies/admission-v8/screen.json')
if out.exists():
    raise FileExistsError(out)
write_json(out, plan)
print(file_hash(out))
