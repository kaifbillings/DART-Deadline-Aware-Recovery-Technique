"""Freeze a fresh-seed admission confirmation only after the paired screen gate."""
import argparse, json, random
from pathlib import Path
from dart.runtime import file_hash, write_json
from dart.settings import implementation_hash

p=argparse.ArgumentParser()
p.add_argument('--analysis', default='reports/admission-v4/pressure-screen')
p.add_argument('--screen', default='results/admission-v4-evidence/configs/studies/admission-v4/pressure-screen.json')
p.add_argument('--output', default='configs/studies/admission-v4/confirmation.json')
a=p.parse_args()
root=Path(a.analysis);screen=Path(a.screen);out=Path(a.output)
if out.exists():raise FileExistsError(out)
plan=json.loads(screen.read_text());audit=json.loads((root/'audit.json').read_text())
selection=json.loads((root/'selection.json').read_text())
assert audit['complete_trials']==20 and audit['plan_sha256']==file_hash(screen)
assert plan['implementation_sha256']==implementation_hash()
selected=selection['layer2']['deadline']['eligible_selection']
assert selected is not None, 'DART did not pass the service-first screen'
reserve=selected['parameters']['pressure_reserve_slots']
prototypes=[c for c in plan['cases'] if c['scenario']=='healthy' and (c['parameters'].get('pressure_reserve_slots')==reserve or c['policy'] in ('local','no_recovery'))]
assert len(prototypes)==6
cases=[]
for seed in range(6400,6405):
    for scenario in ('healthy','response_stall'):
        block=[]
        for proto in prototypes:
            case=dict(proto, name=f'layer2-{scenario}-{proto["variant"]}-{seed}',block=f'layer2-{scenario}-{seed}',
                seed=seed,scenario=scenario,duration=30,response_hold_ms=500 if scenario=='response_stall' else 0,
                stall_intervals_seconds=[[6,18]] if scenario=='response_stall' else [])
            block.append(case)
        random.Random(seed*2 + (scenario=='response_stall')).shuffle(block)
        cases.extend(block)
confirmation=dict(plan,cases=cases,selected_common_pressure_reserve=reserve,source_screen_sha256=file_hash(screen),
    screen_audit_sha256=file_hash(root/'audit.json'),selection='No further tuning. All six policies; identical pressure/fallback for recovering policies. Report every run. No planned service loss relative to local; source execution secondary. Five fresh seeds per condition; tuning partition only.')
write_json(out,confirmation);print(out)
