"""Prepare v5 calibration-bound balanced tuning or fresh-seed confirmation."""
import argparse,json,random
from pathlib import Path
from dart.runtime import file_hash,write_json
from dart.settings import implementation_hash
p=argparse.ArgumentParser();p.add_argument('stage',choices=['screen','confirmation']);a=p.parse_args()
profile_path=Path('configs/frozen/orin-loaded-v5/profile.json')
profile=json.loads(profile_path.read_text())
assert profile['implementation_sha256']==implementation_hash()
out=Path('configs/studies/admission-v5')/(a.stage+'.json')
if out.exists():raise FileExistsError(out)
if a.stage=='screen':
 old=json.loads(Path('configs/studies/admission-v4/screen.json').read_text())
 base=dict(old['base_parameters'],capacity_fallback='local',pressure_reserve_slots=3,arrival_reserve_prefixes=0,
           overhead_ms=profile['local_dispatch']['p99_ms'],guard_ms=1+profile['event_loop_lag']['p99_ms'])
 variants=[('local','local',{}),('no_recovery','no_recovery',{}),('immediate','immediate-pressure-3',{})]
 for policy in ('fixed','adaptive'):
  for ms in (60,120,240):variants.append((policy,f'{policy}-pressure-3-timeout-{ms}',{'fixed_ms':ms}))
 for n in (0,1,2):variants.append(('deadline',f'deadline-pressure-3-reserve-{n}',{'arrival_reserve_prefixes':n}))
 cases=[]
 for scenario in ('healthy','response_stall'):
  block=[]
  for policy,variant,parameters in variants:
   block.append(dict(name='layer2-'+scenario+'-'+variant,block='layer2-'+scenario,variant=variant,policy=policy,
      split='layer2',seed=6500,rate=25,deadline_ms=500,duration=10,response_hold_ms=500 if scenario=='response_stall' else 0,
      stall_intervals_seconds=[[2,6]] if scenario=='response_stall' else [],scenario=scenario,parameters=parameters))
  random.Random(6500+len(cases)).shuffle(block);cases.extend(block)
 plan=dict(purpose='tuning',cases=cases,base_parameters=base,profile_sha256=file_hash(profile_path),
   manifest_sha256=old['manifest_sha256'],implementation_sha256=implementation_hash(),
   selection='Equal three-candidate timer search under common pressure reserve 3. Match paired local J and timely completion in both conditions, then minimize mean source work. No held-out use.')
else:
 source=Path('configs/studies/admission-v5/screen.json');plan=json.loads(source.read_text())
 root=Path('reports/admission-v5/screen');audit=json.loads((root/'audit.json').read_text())
 assert audit['complete_trials']==24 and audit['plan_sha256']==file_hash(source)
 selection=json.loads((root/'selection.json').read_text())['layer2']
 assert selection['deadline']['eligible_selection'] is not None,'DART failed the service-first gate'
 chosen={};statuses={}
 for policy in ('fixed','adaptive','deadline'):
  item=selection[policy];chosen[policy]=item['eligible_selection'] or min(item['candidates'],key=lambda c:(-c['mean_J'],c['mean_source_ms'],c['variant']))
  statuses[policy]='service_gate_passed' if item['eligible_selection'] else 'best_available_nonqualifying_baseline'
 prototypes=[c for c in plan['cases'] if c['scenario']=='healthy' and (c['policy'] in ('local','no_recovery','immediate') or c['variant']==chosen[c['policy']]['variant'])]
 assert len(prototypes)==6
 cases=[]
 for seed in range(6600,6605):
  for scenario in ('healthy','response_stall'):
   block=[dict(c,name=f'layer2-{scenario}-{c["variant"]}-{seed}',block=f'layer2-{scenario}-{seed}',seed=seed,
       scenario=scenario,duration=30,response_hold_ms=500 if scenario=='response_stall' else 0,
       stall_intervals_seconds=[[6,18]] if scenario=='response_stall' else []) for c in prototypes]
   random.Random(seed*2+(scenario=='response_stall')).shuffle(block);cases.extend(block)
 plan=dict(plan,cases=cases,source_screen_sha256=file_hash(source),screen_audit_sha256=file_hash(root/'audit.json'),
   selected_candidates=chosen,selected_candidate_status=statuses,
   selection='Fixed settings after equal-budget tuning. Six policies, common pressure reserve 3, five fresh seeds per condition. Report every outcome; no retuning on confirmation.')
write_json(out,plan);print(out)
