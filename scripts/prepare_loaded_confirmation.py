"""Prespecify longer fresh-seed checks from a fully audited tuning screen."""
import argparse,json,random
from pathlib import Path
from dart.runtime import file_hash
from dart.settings import implementation_hash
p=argparse.ArgumentParser();p.add_argument('--analysis',required=True);p.add_argument('--output',required=True);a=p.parse_args()
root=Path(a.analysis);audit=json.loads((root/'audit.json').read_text());selection=json.loads((root/'selection.json').read_text())
assert audit['complete_trials']==48 and audit['evaluation_images_used']==0
source=Path('configs/studies/loaded-v3/screen-poll-guard.json');plan=json.loads(source.read_text())
assert file_hash(source)==audit['plan_sha256'] and plan['implementation_sha256']==implementation_hash()
cases=[]
for split,rate,deadline in [('layer3',10,250),('layer2',25,500)]:
 variants=[('local','local',{}),('no_recovery','no_recovery',{})]
 for policy in ('fixed','adaptive','deadline'):
  chosen=selection[split][policy];variants.append((chosen['variant'],policy,chosen['parameters']))
 for seed in range(6200,6205):
  for scenario in ('healthy','response_stall'):
   block=f'confirm-{split}-{scenario}-{seed}';order=list(variants);random.Random(block).shuffle(order)
   for name,policy,params in order:
    cases.append(dict(name=f'{block}-{name}',block=block,variant=name,policy=policy,split=split,seed=seed,rate=rate,deadline_ms=deadline,duration=30,response_hold_ms=500 if scenario!='healthy' else 0,stall_intervals_seconds=[[6,18]] if scenario!='healthy' else [],scenario=scenario,parameters=params))
plan['cases']=cases;plan['selection_evidence_sha256']=file_hash(root/'selection.json');plan['stage']='Fresh-seed tuning confirmation, five paired seeds, not held-out evaluation'
out=Path(a.output)
if out.exists():raise FileExistsError(out)
out.write_text(json.dumps(plan,indent=2)+'\n',encoding='utf-8',newline='\n')
print('Prepared',len(cases),'confirmation trials')
