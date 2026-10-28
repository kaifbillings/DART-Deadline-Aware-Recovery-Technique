"""Audit and summarize a complete v3 tuning study; refuse partial results."""
import argparse,csv,hashlib,json
from collections import Counter,defaultdict
from pathlib import Path
import numpy as np
from dart.analysis import paired_interval

p=argparse.ArgumentParser();p.add_argument('--evidence',required=True);p.add_argument('--study',required=True);p.add_argument('--plan',required=True);p.add_argument('--output',required=True);p.add_argument('--service-first',action='store_true');args=p.parse_args()
base=Path(args.evidence);root=base/'results'/args.study
plan_path=base/args.plan
hash_file=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
plan=json.loads(plan_path.read_text());index=json.loads((root/'index.json').read_text());config=json.loads((root/'configuration.json').read_text())
assert config['plan_sha256']==hash_file(plan_path)
assert config['implementation_sha256']==plan['implementation_sha256']
allowed={r['path'] for r in json.loads(Path('configs/frozen/imagenet-partitions-v1/tuning.json').read_text())['records']}
paired=defaultdict(list);predictions=defaultdict(list);rows=[];details=[]
for i,case in enumerate(plan['cases']):
 e=index['runs'][str(i)];assert e['status']=='complete',case['name']
 f=root/e['report'];assert hash_file(f)==e['sha256'];r=json.loads(f.read_text())
 inp=f.with_name(f.stem+'-input.json');assert hash_file(inp)==r['trial_sha256'];trial=json.loads(inp.read_text())
 assert r['profile_sha256']==plan['profile_sha256'] and r['input_manifest_sha256']==plan['manifest_sha256']
 assert r['configuration']['purpose']=='tuning' and r['activation_remaining_bytes']==0
 if args.service_first:
  assert r['remote_remaining_requests']==0
  assert r['remote_peak_requests']<=r['configuration']['max_live']
  assert r['pending_peak_requests']<=r['configuration']['max_live']
  assert r['activation_peak_bytes']<=r['configuration']['activation_limit_bytes']
  if r['configuration'].get('early_admission_reserve_slots', 0):
   assert r['activation_reserved_remaining_bytes']==0
   assert r['activation_committed_peak_bytes']<=r['configuration']['activation_limit_bytes']
 ids=[v['image_id'] for v in r['records']]
 assert len(ids)==len(set(ids))==r['summary']['submitted']==len(trial['arrivals_seconds'])
 assert set(ids)<=allowed
 paired[case['block']].append((ids,trial['arrivals_seconds'],trial['stall_intervals_seconds']))
 predictions[case['block']].append((case['name'],case['policy'],{v['image_id']:v['prediction'] for v in r['records'] if v['status']=='completed'}))
 errors=[];queue_errors=[];dispatch=[];triggers=[]
 for rec in r['records']:
  if 'trigger_lateness_ms' in rec:triggers.append(rec['trigger_lateness_ms'])
  for attempt in [rec.get('prefix_attempt',{})]+[a for a in rec['attempts'] if a['path']=='local']:
   if attempt.get('error'):errors.append(attempt['error'])
   if 'dispatch_delay_ms' in attempt:dispatch.append(attempt['dispatch_delay_ms'])
  a=next((a for a in rec['attempts'] if a['path']=='local' and 'started' in a),None)
  if a and rec['queue_samples']:
   estimate=rec['queue_samples'][-1]['estimate']*1000;actual=(a['started']-a['queued_at'])*1000;queue_errors.append(actual-estimate)
   details.append(dict(case=case['name'],request=rec['request_id'],queue_estimate_ms=estimate,actual_queue_ms=actual,queue_error_ms=actual-estimate,dispatch_delay_ms=a['dispatch_delay_ms'],trigger_lateness_ms=rec['trigger_lateness_ms'],completion_lateness_ms=(a['ended']-rec['deadline'])*1000))
 assert not errors
 percentile=lambda x:float(np.percentile(x,95)) if x else None
 rows.append(dict(name=case['name'],split=case['split'],scenario=case['scenario'],variant=case['variant'],policy=case['policy'],seed=case['seed'],rate=case['rate'],deadline_ms=case['deadline_ms'],parameters=case['parameters'],pending_pressure_triggers=sum(rec.get('recovery_trigger_reason')=='pending_pressure' for rec in r['records']),remote_peak_requests=r.get('remote_peak_requests'),pending_peak_requests=r.get('pending_peak_requests'),**r['summary'],**r['work'],source_ms_per_nonrejected_submission=(r['work']['source_execution_ms']/(r['summary']['submitted']-r['summary']['rejected']) if r['summary']['submitted']>r['summary']['rejected'] else None),planned_stall_requests=sum(any(lo<=t<hi for lo,hi in trial['stall_intervals_seconds']) for t in trial['arrivals_seconds']),held_remote_attempts=sum(rec.get('injected_response_hold_ms',0)>0 and any(a['path']=='remote' for a in rec['attempts']) for rec in r['records']),prefix_attempts_executed=sum('ended' in rec.get('prefix_attempt',{}) for rec in r['records']),rejected_after_prefix=sum(rec['status']=='rejected' and 'ended' in rec.get('prefix_attempt',{}) for rec in r['records']),health_unavailable_events=sum(not v['available'] for v in r['health_events']),rejection_reasons=dict(Counter(v.get('rejection_reason','unknown') for v in r['records'] if v['status']=='rejected')),queue_error_p95_ms=percentile(queue_errors),dispatch_delay_p95_ms=percentile(dispatch),trigger_lateness_p95_ms=percentile(triggers)))
assert all(all(x==values[0] for x in values) for values in paired.values())
by_name={r['name']:r for r in rows}
for group in predictions.values():
 local=next(p for _,policy,p in group if policy=='local')
 for name,policy,pred in group:
  shared=pred.keys() & local.keys()
  by_name[name]['prediction_comparisons_with_local']=len(shared)
  by_name[name]['prediction_disagreements_with_local']=sum(pred[i]!=local[i] for i in shared)
out=Path(args.output);out.mkdir(parents=True,exist_ok=True)
audit={'complete_trials':len(rows),'submitted':sum(r['submitted'] for r in rows),'paired_inputs_and_arrivals_match':True,'evaluation_images_used':0,'source_errors':0,'activation_cleanup_passed':True,'plan_sha256':hash_file(plan_path),'profile_sha256':plan['profile_sha256'],'implementation_sha256':plan['implementation_sha256']}
(out/'audit.json').write_text(json.dumps(audit,indent=2),encoding='utf-8')
(out/'rows.json').write_text(json.dumps(rows,indent=2),encoding='utf-8')
keys=['name','split','scenario','variant','seed','rate','deadline_ms','submitted','completed','rejected','expired','J','deadline_completion_rate','source_execution_ms_per_submission','executed_local_continuations','source_ms_per_nonrejected_submission','prefix_attempts_executed','rejected_after_prefix','planned_stall_requests','held_remote_attempts','health_unavailable_events','queue_error_p95_ms','dispatch_delay_p95_ms','trigger_lateness_p95_ms','prediction_disagreements_with_local']
with (out/'summary.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=keys,extrasaction='ignore');w.writeheader();w.writerows(rows)
if details:
 with (out/'queue-diagnostics.csv').open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(details[0]));w.writeheader();w.writerows(details)
selection={};comparisons={}
for split in sorted({r['split'] for r in rows}):
 selection[split]={}
 for policy in ('fixed','adaptive','deadline'):
  candidates=[]
  for variant in sorted({r['variant'] for r in rows if r['split']==split and r['policy']==policy}):
   group=[r for r in rows if r['split']==split and r['variant']==variant]
   candidates.append({'variant':variant,'mean_J':float(np.mean([r['J'] for r in group])),'mean_source_ms':float(np.mean([r['source_execution_ms_per_submission'] for r in group])),'parameters':group[0]['parameters']})
  if args.service_first:
   local_ref={(r['scenario'],r['seed']):r for r in rows if r['split']==split and r['policy']=='local'}
   for candidate in candidates:
    group=[r for r in rows if r['split']==split and r['variant']==candidate['variant']]
    candidate['service_gate_passed']=all(r['J']>=local_ref[r['scenario'],r['seed']]['J'] and r['deadline_completion_rate']>=local_ref[r['scenario'],r['seed']]['deadline_completion_rate'] for r in group)
   eligible=[c for c in candidates if c['service_gate_passed'] and '-pressure' in c['variant']]
   selection[split][policy]={'candidates':candidates,'eligible_selection':min(eligible,key=lambda c:(c['mean_source_ms'],c['variant'])) if eligible else None, 'interpretation':'Common pressure treatment only is eligible for main confirmation; legacy/fallback variants are ablations. Observed paired gate, not statistical equivalence'}
  else:
   selection[split][policy]=min(candidates,key=lambda c:(-c['mean_J'],c['mean_source_ms'],c['variant']))
 for scenario in ('healthy','response_stall'):
  group=[r for r in rows if r['split']==split and r['scenario']==scenario]
  ref={r['seed']:r for r in group if r['policy']=='fixed'}
  if len(ref)>=2 and len(ref)==sum(r['policy']=='fixed' for r in group):
   for policy in ('deadline','adaptive','local','no_recovery'):
    g={r['seed']:r for r in group if r['policy']==policy}
    if g.keys()==ref.keys():comparisons[f'{split}/{scenario}/{policy}-minus-fixed']={k:paired_interval({s:r[k] for s,r in g.items()},{s:r[k] for s,r in ref.items()}) for k in ('J','deadline_completion_rate','source_execution_ms_per_submission')}
(out/'selection.json').write_text(json.dumps(selection,indent=2),encoding='utf-8')
(out/'paired-comparisons.json').write_text(json.dumps(comparisons,indent=2),encoding='utf-8')
print(json.dumps(audit));print(json.dumps(selection,indent=2))
