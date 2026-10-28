"""Summarize audited admission studies without presenting tuning as held-out evidence."""
import argparse, hashlib, json, os
from collections import defaultdict
from pathlib import Path
import numpy as np
from dart.analysis import paired_interval

p=argparse.ArgumentParser();p.add_argument('--final-stage', choices=['pressure-screen','confirmation','timer-screen','timer-confirmation'], required=True);a=p.parse_args()
root=Path('reports/admission-v4');rows=json.loads((root/a.final_stage/'rows.json').read_text())
stages=['screen','pressure-screen']
if a.final_stage in ('confirmation','timer-screen','timer-confirmation'):stages.append('confirmation')
if a.final_stage in ('timer-screen','timer-confirmation'):stages.append('timer-screen')
if a.final_stage=='timer-confirmation':stages.append('timer-confirmation')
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
pairs={}
if a.final_stage.endswith('confirmation'):
 for scenario in ('healthy','response_stall'):
  dart={r['seed']:r for r in rows if r['scenario']==scenario and r['policy']=='deadline'}
  for reference in ('local','fixed'):
   ref={r['seed']:r for r in rows if r['scenario']==scenario and r['policy']==reference}
   pairs[scenario+'/deadline-minus-'+reference]={key:paired_interval({s:r[key] for s,r in dart.items()},{s:r[key] for s,r in ref.items()}) for key in ('J','deadline_completion_rate','source_execution_ms_per_submission')}
(root/a.final_stage/'aggregate.json').write_text(json.dumps(aggregate,indent=2)+'\n')
(root/a.final_stage/'comparisons-local-and-fixed.json').write_text(json.dumps(pairs,indent=2)+'\n')
evidence=Path('results/admission-v4-evidence');hashes={}
for path in evidence.glob('*.tar.gz'):
 hashes[path.name]=dict(bytes=path.stat().st_size,sha256=hashlib.sha256(path.read_bytes()).hexdigest())
(root/'evidence-hashes.json').write_text(json.dumps(hashes,indent=2)+'\n')
telemetry={}
for path in (evidence/'results').glob('*telemetry.json'):
 samples=json.loads(path.read_text())['samples'];temps=[v for r in samples for v in r['thermal_celsius'].values()]
 telemetry[path.stem]=dict(samples=len(samples),max_observed_sensor_celsius=max(temps) if temps else None)
(root/'telemetry-summary.json').write_text(json.dumps(telemetry,indent=2)+'\n')
lines=['# Admission-aware recovery: v4 results','',
 'Scope: tuning and fresh-seed confirmation only. The 35,000-image held-out evaluation partition remains untouched. Source execution is measured host-return duration, including late/losing work; it is not an energy measurement.','',
 '## Objective and method','',
 'The user selected no planned service loss versus local-only inference. Correct-before-deadline rate (J) and timely completion are primary; source execution savings are secondary. The observed service gate requires matching or exceeding paired local-only results in both conditions. Passing is not proof of statistical equivalence.','',
 'Orin Nano Super is the source and M4 Pro MacBook the helper. Workload: ImageNet classification, ResNet-50, layer-2 split, 25 arrivals/s, 500 ms deadlines. Eight pending requests, eight outstanding remote attempts and 16 MiB retained activations remain bounded. Source uses CUDA at the existing 25 W configuration with dynamic clocks; helper uses MPS.','',
 'All recovering baselines share capacity fallback and pressure protection. Full local inference handles already-full remote capacity; cached continuation handles capacity that fills after a prefix. Outstanding remote leases remain counted until real completion. Pressure can expedite one eligible continuation while no other local full/continuation job is outstanding. Local-only and no-recovery keep their definitions.','',
 '## Progression','',
 'The first 20-trial screen used one reserved pending slot. DART reached 99.2% timely completion during stalls versus 79.2% under legacy rejection, but still rejected two requests; local and common fixed completed 100%. It failed the service-first gate. The failures were a pending-limit rejection and a post-prefix local-budget rejection.','',
 'The second 20-trial screen tested reserves of two and three with fresh seed 6301 and unchanged timers, limits, costs and faults. Each recovering policy received the same candidates. Earlier screen failures are retained. Any confirmation uses the selected common reserve for every recovering policy, with no further parameter tuning.','',
 'Where a timer screen is present, it gives fixed/adaptive/DART three candidates each under the same selected pressure rule, with fresh seed 6500. The earlier fixed and adaptive timers were selected before admission changed and are not assumed optimal for the new controller. A timer confirmation uses selected settings and fresh seeds 6600-6604; earlier confirmation seeds are not reused for selection.','',
 f'Final stage reported below: **{a.final_stage}**. Total audited trials: {sum(x["complete_trials"] for x in audits.values())}; submitted requests: {sum(x["submitted"] for x in audits.values()):,}.','',
 '| Condition | Variant | Runs | J (%) | Timely (%) | Source ms/request | Rejected | Expired |',
 '|---|---|---:|---:|---:|---:|---:|---:|']
for r in aggregate:lines.append(f'| {r["scenario"]} | {r["variant"]} | {r["runs"]} | {100*r["J"]:.3f} | {100*r["timely"]:.3f} | {r["source_ms"]:.3f} | {r["rejected"]} | {r["expired"]} |')
if pairs:
 lines+=['','## Paired source execution differences','','Negative values favor DART. Descriptive 95% bootstrap intervals resample five paired runs per condition, not individual requests. These are same-session results and do not establish general service equivalence.','', '| Condition / reference | DART minus reference (ms/request) | 95% interval |','|---|---:|---:|']
 for name,metrics in pairs.items():
  v=metrics['source_execution_ms_per_submission'];lines.append(f'| {name} | {v["mean_difference"]:.3f} | [{v["lower_95"]:.3f}, {v["upper_95"]:.3f}] |')
lines+=['','## Integrity and limits','',
 'Audits verify report and input hashes, paired arrival and image traces, tuning-partition membership, zero source execution errors, retained-activation cleanup, and pending/remote/activation bounds. Completed predictions are compared against paired local results in the detailed tables. Raw evidence archive hashes and five-second telemetry summaries accompany the reports.','',
 'The injected fault holds replies for 500 ms after helper computation. It is not a packet blackhole, GPU pause, physical disconnect or complete DDIL model. Screen holds occur at [2,6) s; confirmation holds at [6,18) s. Calibration uses only calibration images and includes mixed full/prefix/continuation and dormant phases. Timing costs are empirical envelopes, not worst-case guarantees.','',
 'The initial screen plans differ between Windows authoring and Linux execution only in CRLF/LF line endings; parsed settings are identical. Per-run audits bind exact executed bytes. Predecessor-link byte mappings are retained in plan-byte-provenance.json. Confirmation uses an archived executed predecessor and byte-preserved plan. A failed preparation/preflight launched no confirmation trials and is retained separately.','',
 'Findings apply to this FP32 PyTorch/MPS implementation and operating point. They do not establish superiority over an optimized TensorRT local deployment.','',
 'No held-out success claim follows from these results. Confirmation failures must be reported without retuning the same confirmation seeds. Further work includes separate physical-disconnection/reconnection validation, independent-session robustness, and a prospective final evaluation freeze.','',
 'Evidence: [reports/admission-v4](../reports/admission-v4/), [engineering and prospective decisions](ADMISSION_FALLBACK.md), and [plans](../configs/studies/admission-v4/).']
Path('docs/ADMISSION_V4_RESULTS.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
print(json.dumps(aggregate,indent=2))
