"""Prepare the prospectively specified admission screen after calibration."""
import argparse, json, random
from pathlib import Path
from dart.runtime import file_hash, write_json
from dart.settings import implementation_hash

p = argparse.ArgumentParser()
p.add_argument('--profile', required=True)
p.add_argument('--output', default='configs/studies/admission-v4/screen.json')
a = p.parse_args()
out = Path(a.output)
if out.exists():
    raise FileExistsError(out)
profile = json.loads(Path(a.profile).read_text())
if profile['implementation_sha256'] != implementation_hash():
    raise ValueError('Calibration must match the controller implementation')
previous = json.loads(Path('configs/studies/loaded-v3/screen-poll-guard.json').read_text())
base = dict(previous['base_parameters'], capacity_fallback='local', pressure_reserve_slots=1,
            arrival_reserve_prefixes=0, overhead_ms=profile['local_dispatch']['p99_ms'],
            guard_ms=1 + profile['event_loop_lag']['p99_ms'])
variants = [('local','local',{}), ('no_recovery','no_recovery',{}),
            ('immediate','immediate-pressure',{}), ('adaptive','adaptive-pressure',{'fixed_ms':60})]
for policy in ('fixed','deadline'):
    for mode in ('legacy','fallback','pressure'):
        params = {'fixed_ms':120} if policy=='fixed' else {'arrival_reserve_prefixes':2}
        params.update(capacity_fallback='reject' if mode=='legacy' else 'local',
                      pressure_reserve_slots=1 if mode=='pressure' else 0)
        variants.append((policy, policy+'-'+mode, params))
cases=[]
for scenario in ('healthy','response_stall'):
    block=[]
    for policy,variant,params in variants:
        block.append(dict(name='layer2-'+scenario+'-'+variant, block='layer2-'+scenario,
            variant=variant,policy=policy,split='layer2',seed=6300,rate=25,deadline_ms=500,
            duration=10,response_hold_ms=500 if scenario=='response_stall' else 0,
            stall_intervals_seconds=[[2,6]] if scenario=='response_stall' else [],
            scenario=scenario,parameters=params))
    random.Random(6300 + len(cases)).shuffle(block)
    cases.extend(block)
write_json(out, dict(purpose='tuning',cases=cases,base_parameters=base,
    profile_sha256=file_hash(a.profile),manifest_sha256=previous['manifest_sha256'],
    implementation_sha256=implementation_hash(),
    selection='Service-first gate: candidate J and timely completion must each match or exceed paired local in both conditions. Among eligible candidates, source execution is secondary. No statistical equivalence claim.',
    polling_guard_contract='1 ms intentional polling plus measured excess-loop-lag p99'))
print(out)
