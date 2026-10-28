"""Report corrected-lifetime v5 evidence separately from v4 diagnostics."""
import argparse,hashlib,json
from collections import defaultdict
from pathlib import Path
import numpy as np
from dart.analysis import paired_interval
p=argparse.ArgumentParser();p.add_argument('--stage',choices=['screen','confirmation'],required=True);a=p.parse_args()
root=Path('reports/admission-v5');rows=json.loads((root/a.stage/'rows.json').read_text())
stages=['screen']+(['confirmation'] if a.stage=='confirmation' else [])
audits={s:json.loads((root/s/'audit.json').read_text()) for s in stages}
groups=defaultdict(list)
for r in rows:groups[r['scenario'],r['variant']].append(r)
aggregate=[]
for (scenario,variant),group in sorted(groups.items()):
 aggregate.append(dict(scenario=scenario,variant=variant,policy=group[0]['policy'],runs=len(group),
   submitted=sum(r['submitted'] for r in group),rejected=sum(r['rejected'] for r in group),expired=sum(r['expired'] for r in group),
   J=float(np.mean([r['J'] for r in group])),timely=float(np.mean([r['deadline_completion_rate'] for r in group])),
   source_ms=float(np.mean([r['source_execution_ms_per_submission'] for r in group])),
   capacity_full=sum(r['capacity_full_executions'] for r in group),capacity_suffix=sum(r['capacity_suffix_executions'] for r in group),
   pressure_triggers=sum(r['pending_pressure_triggers'] for r in group)))
pairs={};service=None
if a.stage=='confirmation':
 local={(r['scenario'],r['seed']):r for r in rows if r['policy']=='local'}
 service=all(r['J']>=local[r['scenario'],r['seed']]['J'] and r['deadline_completion_rate']>=local[r['scenario'],r['seed']]['deadline_completion_rate'] for r in rows if r['policy']=='deadline')
 for scenario in ('healthy','response_stall'):
  dart={r['seed']:r for r in rows if r['scenario']==scenario and r['policy']=='deadline'}
  for reference in ('local','fixed'):
   ref={r['seed']:r for r in rows if r['scenario']==scenario and r['policy']==reference}
   pairs[scenario+'/deadline-minus-'+reference]={key:paired_interval({s:r[key] for s,r in dart.items()},{s:r[key] for s,r in ref.items()}) for key in ('J','deadline_completion_rate','source_execution_ms_per_submission')}
(root/a.stage/'aggregate.json').write_text(json.dumps(aggregate,indent=2)+'\n',encoding='utf-8')
(root/a.stage/'comparisons-local-and-fixed.json').write_text(json.dumps(pairs,indent=2)+'\n',encoding='utf-8')
evidence=Path('results/admission-v5-evidence');hashes={}
for path in evidence.glob('*.tar.gz'):
 hashes[path.name]=dict(bytes=path.stat().st_size,sha256=hashlib.sha256(path.read_bytes()).hexdigest())
(root/'evidence-hashes.json').write_text(json.dumps(hashes,indent=2)+'\n',encoding='utf-8')
telemetry={}
for path in (evidence/'results').glob('*telemetry.json'):
 samples=json.loads(path.read_text())['samples'];temps=[v for r in samples for v in r['thermal_celsius'].values()]
 telemetry[path.stem]=dict(samples=len(samples),max_observed_sensor_celsius=max(temps) if temps else None)
(root/'telemetry-summary.json').write_text(json.dumps(telemetry,indent=2)+'\n',encoding='utf-8')
lines=['# Corrected admission and recovery: v5 results','',
 f'Stage: **{a.stage}**. Audited v5 trials: {sum(x["complete_trials"] for x in audits.values())}; requests: {sum(x["submitted"] for x in audits.values()):,}. All images came from the tuning partition. The 35,000-image held-out evaluation remains untouched.','',
 '## Engineering result','',
 'Capacity fallback and pending-pressure protection are shared by all recovering policies. Already-full remote capacity routes a feasible new request to full local inference. Capacity that fills after prefix computation can instead use the retained activation for local continuation. Pressure reserve three expedites an eligible continuation when pending reaches five of eight, without adding another pressure-driven continuation while a local full/continuation job remains outstanding.','',
 'Completed jobs now release function/finalizer closures, consumed result tensors and loop references. This fixes a real reference-retention defect found during v4 confirmation: bookkeeping leases had ended but objects could remain reachable. Object-lifetime regressions check completed, canceled and failed jobs and a live runner with actual outstanding remote references. A clean full local run passed 63 tests; one earlier timing-sensitive legacy CPU test failed once, passed in isolation, then passed in the clean full run.','',
 'The v4 confirmation was stopped after 46 indexed complete trials and one interrupted entry, for the implementation defect rather than observed performance. All v4 artifacts are retained as diagnostic evidence and excluded from the corrected validation. Historical v3 results are unchanged; their bookkeeping checks alone do not establish actual object-lifetime bounds.','',
 '## Prospective comparison','',
 'Hardware: Orin Nano Super source, M4 Pro MacBook helper; ResNet-50 ImageNet classification; layer-2 split; CUDA/MPS FP32; existing 25 W source configuration with dynamic clocks. Operating point: 25 arrivals/s, 500 ms deadlines, eight pending requests, eight outstanding remote attempts, and 16 MiB retained activations. The byte cap excludes transient model workspace, preloaded inputs and allocator caching; it is not a total-process RAM limit.','',
 'Fresh calibration uses only calibration images and the maximum context p99 for full/prefix/suffix execution, including mixed and dormant paths. The guard adds the deliberate 1 ms polling interval to measured excess event-loop lag. These are empirical budgets, not hard worst-case guarantees.','',
 'The 24-trial screen gives fixed and adaptive three timer candidates each (60/120/240 ms) and DART three prefix reserves (0/1/2), all with identical capacity fallback and pressure reserve three. Local, no-recovery and immediate controls are included. Fresh seed 6500 is paired across 10-second conditions. Eligible candidates must match local J and timely completion in both conditions, then minimize mean source work. An adaptive baseline that fails the gate is retained and labeled rather than omitted.','',
 'Any confirmation uses fixed selected settings, six policies, two conditions, five fresh seeds 6600-6604 and 30-second trials. No retuning or selective replacement on confirmation outcomes is allowed. The injected fault holds responses for 500 ms after computation: arrival intervals [2,6) s for screening and [6,18) s for confirmation.','',
 '| Condition | Variant | Runs | J (%) | Timely (%) | Source ms/request | Rejected | Expired |',
 '|---|---|---:|---:|---:|---:|---:|---:|']
for r in aggregate:lines.append(f'| {r["scenario"]} | {r["variant"]} | {r["runs"]} | {100*r["J"]:.3f} | {100*r["timely"]:.3f} | {r["source_ms"]:.3f} | {r["rejected"]} | {r["expired"]} |')
if service is not None:
 lines+=['','## Service criterion','',f'DART matched or exceeded paired local J and timely completion in every confirmation condition/seed: **{service}**. This is the prespecified observed no-loss gate, not proof of statistical equivalence or a hard deadline guarantee.']
if pairs:
 lines+=['','## Paired source execution differences','',
 'Negative differences favor DART. Intervals are descriptive 95% bootstraps of five paired runs per condition, not resampled individual requests. Same-session runs and overlapping tuning-image subsets limit generalization.','',
 '| Condition / reference | DART minus reference (ms/request) | 95% interval |','|---|---:|---:|']
 for name,metrics in pairs.items():
  v=metrics['source_execution_ms_per_submission'];lines.append(f'| {name} | {v["mean_difference"]:.3f} | [{v["lower_95"]:.3f}, {v["upper_95"]:.3f}] |')
lines+=['','## Evidence and limits','',
 'Audits check hashes, paired inputs/arrival traces, tuning membership, source execution errors, retained-activation cleanup, and pending/remote/activation bounds. Detailed rows include prediction comparisons, all late/losing work, full fallback counts, continuation counts and pressure triggers. Object-lifetime tests complement bookkeeping checks. Raw archives have recorded hashes; telemetry consists of five-second read-only samples and cannot exclude every transient event.','',
 'Source execution is host-return duration, not energy or pure GPU busy time. Results apply to this FP32 PyTorch/MPS prototype and operating point, not an optimized TensorRT local deployment. Reply holds are not physical disconnection, packet loss, a GPU pause, or a complete DDIL model. Independent-session robustness and actual disconnection/reconnection validation remain separate work before the final held-out freeze.','',
 'See [prospective method](ADMISSION_V5.md), [audited evidence](../reports/admission-v5/), [plans](../configs/studies/admission-v5/), and [v4 invalidation](../reports/admission-v4/confirmation-invalidation.json).']
Path('docs/ADMISSION_V5_RESULTS.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
print(json.dumps({'service_gate_passed':service,'aggregate':aggregate},indent=2))
