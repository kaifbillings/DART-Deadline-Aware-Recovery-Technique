"""Balanced timer re-tuning under the shared admission rule, on new tuning images."""
import json,random
from pathlib import Path
from dart.runtime import file_hash,write_json
from dart.settings import implementation_hash
root=Path('reports/admission-v4/confirmation')
audit=json.loads((root/'audit.json').read_text());rows=json.loads((root/'rows.json').read_text())
assert audit['complete_trials']==60
local={(r['scenario'],r['seed']):r for r in rows if r['policy']=='local'}
assert all(r['J']>=local[r['scenario'],r['seed']]['J'] and r['deadline_completion_rate']>=local[r['scenario'],r['seed']]['deadline_completion_rate'] for r in rows if r['policy']=='deadline'), 'First confirmation did not meet the service criterion'
source=Path('configs/studies/admission-v4/confirmation.json');plan=json.loads(source.read_text())
assert file_hash(source)==audit['plan_sha256']
out=Path('configs/studies/admission-v4/timer-screen.json')
if out.exists():raise FileExistsError(out)
variants=[('local','local',{}),('no_recovery','no_recovery',{}),('immediate','immediate-pressure-3',{})]
for policy in ('fixed','adaptive'):
 for ms in (60,120,240):variants.append((policy,f'{policy}-pressure-3-timeout-{ms}',{'fixed_ms':ms}))
for n in (0,1,2):variants.append(('deadline',f'deadline-pressure-3-reserve-{n}',{'arrival_reserve_prefixes':n}))
cases=[]
for scenario in ('healthy','response_stall'):
 block=[]
 for policy,variant,parameters in variants:
  parameters=dict(parameters,capacity_fallback='local',pressure_reserve_slots=3)
  block.append(dict(name='layer2-'+scenario+'-'+variant,block='layer2-'+scenario,variant=variant,policy=policy,
   split='layer2',seed=6500,rate=25,deadline_ms=500,duration=10,response_hold_ms=500 if scenario=='response_stall' else 0,
   stall_intervals_seconds=[[2,6]] if scenario=='response_stall' else [],scenario=scenario,parameters=parameters))
 random.Random(6500+len(cases)).shuffle(block);cases.extend(block)
write_json(out,dict(plan,cases=cases,source_confirmation_sha256=file_hash(source),implementation_sha256=implementation_hash(),
 selection='Equal three-candidate timer search per fixed/adaptive/DART policy under common reserve 3. Each selected candidate must match paired local J and timely completion in both conditions, then minimize mean source work. No use of earlier confirmation seeds for selection.'))
print(out)
