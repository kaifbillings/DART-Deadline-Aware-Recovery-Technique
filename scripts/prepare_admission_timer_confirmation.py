"""Freeze fresh-seed confirmation of the equally tuned policies."""
import json,random
from pathlib import Path
from dart.runtime import file_hash,write_json
from dart.settings import implementation_hash
root=Path('reports/admission-v4/timer-screen');source=Path('configs/studies/admission-v4/timer-screen.json')
audit=json.loads((root/'audit.json').read_text());plan=json.loads(source.read_text())
selection=json.loads((root/'selection.json').read_text())['layer2']
assert audit['complete_trials']==24 and audit['plan_sha256']==file_hash(source)
assert plan['implementation_sha256']==implementation_hash()
assert selection['deadline']['eligible_selection'] is not None,'DART failed the service-first gate'
chosen={};statuses={}
for policy in ('fixed','adaptive','deadline'):
 item=selection[policy]
 chosen[policy]=item['eligible_selection'] or min(item['candidates'],key=lambda c:(-c['mean_J'],c['mean_source_ms'],c['variant']))
 statuses[policy]='service_gate_passed' if item['eligible_selection'] else 'best_available_nonqualifying_baseline'
prototypes=[c for c in plan['cases'] if c['scenario']=='healthy' and (c['policy'] in ('local','no_recovery','immediate') or c['variant']==chosen[c['policy']]['variant'])]
assert len(prototypes)==6
out=Path('configs/studies/admission-v4/timer-confirmation.json')
if out.exists():raise FileExistsError(out)
cases=[]
for seed in range(6600,6605):
 for scenario in ('healthy','response_stall'):
  block=[]
  for proto in prototypes:
   block.append(dict(proto,name=f'layer2-{scenario}-{proto["variant"]}-{seed}',block=f'layer2-{scenario}-{seed}',
       seed=seed,scenario=scenario,duration=30,response_hold_ms=500 if scenario=='response_stall' else 0,
       stall_intervals_seconds=[[6,18]] if scenario=='response_stall' else []))
  random.Random(seed*2+(scenario=='response_stall')).shuffle(block);cases.extend(block)
write_json(out,dict(plan,cases=cases,source_timer_screen_sha256=file_hash(source),timer_screen_audit_sha256=file_hash(root/'audit.json'),
 selected_candidates=chosen,selected_candidate_status=statuses,
 selection='Fixed settings after equal-budget timer tuning. All six policies, common pressure reserve 3, five entirely new seeds per condition. Report every run; no retuning on confirmation. Nonqualifying adaptive baseline retained and explicitly labeled.'))
print(out)
