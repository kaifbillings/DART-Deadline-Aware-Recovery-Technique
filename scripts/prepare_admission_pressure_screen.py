"""Second tuning stage: earlier shared pressure reserves, without timer changes."""
import json,random
from pathlib import Path
from dart.runtime import file_hash,write_json
from dart.settings import implementation_hash
source=Path('configs/studies/admission-v4/screen.json');old=json.loads(source.read_text())
out=Path('configs/studies/admission-v4/pressure-screen.json')
if out.exists():raise FileExistsError(out)
cases=[]
protos=[c for c in old['cases'] if c['scenario']=='healthy' and (c['variant'].endswith('-pressure') or c['policy'] in ('local','no_recovery'))]
for scenario in ('healthy','response_stall'):
 block=[]
 for proto in protos:
  for reserve in ([2,3] if proto['policy'] not in ('local','no_recovery') else [0]):
   variant=proto['policy']+f'-pressure-{reserve}' if reserve else proto['policy']
   params=dict(proto['parameters'],capacity_fallback='local',pressure_reserve_slots=reserve)
   block.append(dict(proto,name='layer2-'+scenario+'-'+variant,block='layer2-'+scenario,variant=variant,
       seed=6301,scenario=scenario,parameters=params,response_hold_ms=500 if scenario=='response_stall' else 0,
       stall_intervals_seconds=[[2,6]] if scenario=='response_stall' else []))
 random.Random(6301+len(cases)).shuffle(block);cases.extend(block)
write_json(out,dict(old,cases=cases,source_screen_sha256=file_hash(source),implementation_sha256=implementation_hash(),
 selection='Second tuning stage, two shared pressure thresholds (reserves 2/3) with unchanged timers and resource limits. DART must match local J and timely completion in both conditions. Choose eligible DART reserve by lower mean source work, and use that same reserve for every recovering policy in confirmation. Retain every result.'))
print(out)
