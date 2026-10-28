import json,hashlib,csv
from pathlib import Path
from collections import defaultdict

def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()
base=Path('results/feasibility-v2-evidence')
allowed={r['path'] for r in json.loads(Path('configs/frozen/imagenet-partitions-v1/tuning.json').read_text())['records']}
all_rows=[]; audits=[]
for name,plan_name in [('feasibility-v2-screen-r2','feasibility'),('feasibility-v2-stalls','timeout-stalls'),('feasibility-v2-confirmation','confirmation')]:
 root=base/'results'/name
 if not root.exists():continue
 index=json.loads((root/'index.json').read_text());config=json.loads((root/'configuration.json').read_text()); plan_path=base/'configs/studies/feasibility-v2'/(plan_name+'.json');plan=json.loads(plan_path.read_text())
 assert config['plan_sha256']==digest(plan_path)
 paired=defaultdict(list);rows=[];failures=[];total=0
 for i,case in enumerate(plan['cases']):
  entry=index['runs'].get(str(i),{})
  if entry.get('status')!='complete':failures.append({'case':case['name'],'status':entry.get('status')});continue
  p=root/entry['report'];assert digest(p)==entry['sha256'];r=json.loads(p.read_text());spec=p.with_name(p.stem+'-input.json');assert digest(spec)==r['trial_sha256'];assert r['activation_remaining_bytes']==0
  assert r['input_manifest_sha256']==plan['manifest_sha256'];assert r['profile_sha256']==plan['profile_sha256'];assert r['configuration']['purpose']=='tuning'
  ids=[v['image_id'] for v in r['records']];assert len(ids)==len(set(ids));assert set(ids)<=allowed
  assert len(ids)==r['summary']['submitted']==len(json.loads(spec.read_text())['arrivals_seconds'])
  paired[case['block']].append(ids);total+=len(ids)
  local_errors=[a for rec in r['records'] for a in [rec.get('prefix_attempt',{})]+rec['attempts'] if a.get('error') and a.get('path')!='remote']
  row=dict(study=plan_name,name=case['name'],variant=case.get('variant',case['policy']+'-'+case['split']),rate=case['rate'],deadline_ms=case['deadline_ms'],scenario=case['scenario'],policy=case['policy'],split=case['split'],seed=case['seed'],**r['summary'],**r['work'],health_unavailable_events=sum(not e['available'] for e in r['health_events']),source_errors=len(local_errors),held_remote_attempts=sum(rec.get('injected_response_hold_ms',0)>0 and any(a['path']=='remote' for a in rec['attempts']) for rec in r['records']),adaptive_success_observations=r['adaptive_success_observations'])
  assert row['source_errors']==0
  rows.append(row)
 assert not failures, 'Do not summarize incomplete study cases'
 assert all(all(ids==group[0] for ids in group) for group in paired.values())
 audits.append(dict(study=plan_name,complete_trials=len(rows),submitted=total,invalid_or_missing=failures,paired_inputs_match=True,distinct_images_per_trial=True,activation_cleanup_passed=True,evaluation_images_used=0))
 all_rows+=rows
out=Path('results/feasibility-v2-analysis');out.mkdir(exist_ok=True)
(out/'audit.json').write_text(json.dumps(audits,indent=2))
(out/'rows.json').write_text(json.dumps(all_rows,indent=2))
keys=['study','name','seed','variant','rate','deadline_ms','scenario','submitted','J','deadline_completion_rate','rejected','source_execution_ms_per_submission','executed_local_continuations','nonwinning_continuation_ms','continuations_with_observed_timely_remote_result','unknown_helper_attempts','health_unavailable_events']
with (out/'summary.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=keys,extrasaction='ignore');w.writeheader();w.writerows(all_rows)
print(json.dumps(audits,indent=2))
for r in all_rows: print(r['study'],r['variant'],r['rate'],r['deadline_ms'],r['scenario'],'J',round(r['J'],3),'timely',round(r['deadline_completion_rate'],3),'work',round(r['source_execution_ms_per_submission'],2),'rec',r['executed_local_continuations'],'health_down',r['health_unavailable_events'])
