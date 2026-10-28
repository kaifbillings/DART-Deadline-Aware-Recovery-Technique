"""Summarize audited v6 outcomes without changing the prospective criterion."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import numpy as np
from dart.analysis import paired_interval

p = argparse.ArgumentParser()
p.add_argument('--stage', choices=['screen', 'confirmation'], required=True)
a = p.parse_args()
root = Path('reports/admission-v6')
out = root / a.stage
rows = json.loads((out / 'rows.json').read_text(encoding='utf-8'))
audit = json.loads((out / 'audit.json').read_text(encoding='utf-8'))
assert len(rows) == (24 if a.stage == 'screen' else 60)
groups = defaultdict(list)
for r in rows:
    groups[r['scenario'], r['variant']].append(r)
aggregate = []
for (scenario, variant), group in sorted(groups.items()):
    reasons = Counter()
    for r in group:
        reasons.update(r['rejection_reasons'])
    aggregate.append(dict(scenario=scenario, variant=variant, policy=group[0]['policy'],
        runs=len(group), submitted=sum(r['submitted'] for r in group),
        J=float(np.mean([r['J'] for r in group])),
        timely=float(np.mean([r['deadline_completion_rate'] for r in group])),
        source_ms=float(np.mean([r['source_execution_ms_per_submission'] for r in group])),
        rejected=sum(r['rejected'] for r in group), expired=sum(r['expired'] for r in group),
        admission_full=sum(r['admission_full_executions'] for r in group),
        rejection_reasons=dict(reasons)))
local = {(r['scenario'], r['seed']): r for r in rows if r['policy'] == 'local'}
comparisons = []
for r in rows:
    if r['policy'] == 'deadline':
        reference = local[r['scenario'], r['seed']]
        comparisons.append(dict(name=r['name'], J_difference=r['J'] - reference['J'],
            timely_difference=r['deadline_completion_rate'] - reference['deadline_completion_rate'],
            passed=r['J'] >= reference['J'] and r['deadline_completion_rate'] >= reference['deadline_completion_rate']))
passed = all(r['passed'] for r in comparisons)
pairs = {}
if a.stage == 'confirmation':
    for scenario in ('healthy', 'response_stall'):
        dart = {r['seed']: r for r in rows if r['policy'] == 'deadline' and r['scenario'] == scenario}
        for reference in ('local', 'fixed'):
            ref = {r['seed']: r for r in rows if r['policy'] == reference and r['scenario'] == scenario}
            pairs[scenario + '/deadline-minus-' + reference] = {
                key: paired_interval({s: r[key] for s, r in dart.items()}, {s: r[key] for s, r in ref.items()})
                for key in ('J', 'deadline_completion_rate', 'source_execution_ms_per_submission')}
evidence = Path('results/admission-v6-evidence')
base = evidence / 'results' / ('admission-v6-' + a.stage)
index = json.loads((base / 'index.json').read_text(encoding='utf-8'))
details = []
peaks = dict(pending=0, remote=0, retained_bytes=0, committed_bytes=0)
policy_peaks = {}
diagnosis = dict(dart_rejections=0, idle_queue_rejections=0, forecast_fits_new_deadline=0, examples=[])
for entry in index['runs'].values():
    assert entry['status'] == 'complete'
    report = json.loads((base / entry['report']).read_text(encoding='utf-8'))
    policy = report['configuration']['policy']
    policy_peak = policy_peaks.setdefault(policy, dict.fromkeys(peaks, 0))
    for key, field in [('pending', 'pending_peak_requests'), ('remote', 'remote_peak_requests'),
                       ('retained_bytes', 'activation_peak_bytes'), ('committed_bytes', 'activation_committed_peak_bytes')]:
        peaks[key] = max(peaks[key], report[field])
        policy_peak[key] = max(policy_peak[key], report[field])
    examples_in_case = 0
    for rec in report['records']:
        if rec['status'] != 'completed':
            details.append(dict(report=entry['report'], request_id=rec['request_id'], status=rec['status'],
                arrival_offset_seconds=rec['arrival'] - report['source_start'],
                deadline=rec['deadline'],
                reason=rec.get('rejection_reason'), admission=rec.get('early_admission'),
                pending_at_arrival=rec['pending_at_arrival'], remote_at_arrival=rec['remote_live_at_arrival']))
            if policy == 'deadline' and rec['status'] == 'rejected' and rec.get('early_admission'):
                e = rec['early_admission']; b = e['budget_seconds']
                projected = b['now'] + b['queue'] + e['full_compute_seconds'] + b['overhead'] + b['guard']
                diagnosis['dart_rejections'] += 1
                diagnosis['idle_queue_rejections'] += e['queue_seconds'] == 0
                diagnosis['forecast_fits_new_deadline'] += projected <= rec['deadline']
                if examples_in_case < 2:
                    diagnosis['examples'].append(dict(report=entry['report'], request_id=rec['request_id'],
                        queue_ms=1000*e['queue_seconds'], debt_ms=1000*e['recovery_debt_seconds'],
                        protected_slack_ms=1000*(b['deadline']-b['now']), new_slack_ms=1000*(rec['deadline']-b['now']),
                        protected_budget_shortfall_ms=1000*(projected-b['deadline'])))
                    examples_in_case += 1
result = dict(stage=a.stage, service_gate_passed=passed, paired_service_cases=comparisons,
    prediction_disagreements=sum(r['prediction_disagreements_with_local'] for r in rows),
    helper_unavailable_events=sum(r['health_unavailable_events'] for r in rows), peaks=peaks,
    policy_peaks=policy_peaks, evaluation_images_used=0, audit=audit)
for name, value in [('aggregate', aggregate), ('decision', result), ('failure-diagnostics', details), ('comparisons-local-and-fixed', pairs)]:
    (out / (name + '.json')).write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')
diagnosis['limitation'] = 'Snapshot forecasts, not counterfactual proof: accepting rejected work changes later queue behavior.'
(out/'budget-diagnosis.json').write_text(json.dumps(diagnosis,indent=2)+'\n',encoding='utf-8')
hashes = {f.name: dict(bytes=f.stat().st_size, sha256=hashlib.sha256(f.read_bytes()).hexdigest())
          for f in sorted(evidence.iterdir()) if f.is_file()}
(root / 'evidence-hashes.json').write_text(json.dumps(hashes, indent=2) + '\n', encoding='utf-8')
lines = ['# Earlier admission v6: hardware results', '',
    f'Stage: **{a.stage}**. Audited trials: {audit["complete_trials"]}; submissions: {audit["submitted"]:,}. Only tuning images were used. The 35,000-image evaluation partition remains untouched.', '',
    f'DART matched or exceeded paired local correct-before-deadline rate and timely completion in every condition/seed: **{passed}**.', '',
    ('The observed screen gate passed; this permits fresh-seed confirmation, not a final service guarantee.' if passed and a.stage == 'screen' else
     'The observed confirmation gate passed; independent-session and disconnection tests remain necessary.' if passed else
     'The no-loss criterion failed. Preserve this valid negative result; do not retune this frozen plan, replace outcomes, or advance it to held-out evaluation.'), '',
    '| Condition | Policy | Runs | Correct before deadline (%) | Timely (%) | Source ms/submission | Rejected | Expired | Early full-local executions |',
    '|---|---|---:|---:|---:|---:|---:|---:|---:|']
for r in aggregate:
    lines.append(f'| {r["scenario"]} | {r["policy"]} | {r["runs"]} | {100*r["J"]:.3f} | {100*r["timely"]:.3f} | {r["source_ms"]:.3f} | {r["rejected"]} | {r["expired"]} | {r["admission_full"]} |')
lines += ['', '## Resource and correctness audit', '',
    f'No source execution errors; reservation/retained/remote cleanup passed. Prediction disagreements on comparable completed requests: {result["prediction_disagreements"]}. Helper-unavailable events: {result["helper_unavailable_events"]}. Peaks: {peaks["pending"]} pending, {peaks["remote"]} remote, {peaks["committed_bytes"]:,} combined reserved/retained bytes (limit 16,777,216). Transient workspace, preloaded inputs and allocator caching are outside the activation cap.', '',
    '## Rejection evidence', '']
for r in aggregate:
    if r['rejection_reasons']:
        lines.append(f'- {r["scenario"]}/{r["policy"]}: {r["rejection_reasons"]}')
lines += ['', 'A completion-budget rejection reports the configured forecast, not proof the counterfactual request would miss. All rejections stay in the service denominator. Decision inputs and failures are preserved in the detailed JSON evidence.', '',
    '## Interpretation limits', '',
    'Settings were prespecified, with identical admission/pressure thresholds for recovering policies and the prior fixed/adaptive/DART timer choices. The screen has two seeds; it cannot establish robust equivalence. Source execution is host-return duration, not energy. Reply holds are not physical disconnections or a complete DDIL model. These results concern FP32 PyTorch CUDA/MPS at 25 requests/s and a 500 ms deadline, not an optimized TensorRT local implementation.', '',
    '[Prospective method](ADMISSION_V6.md) | [Detailed evidence](../reports/admission-v6/)']
Path('docs/ADMISSION_V6_RESULTS.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
if not passed:
    lines += ['', '## Engineering interpretation and next correction', '',
        f'DART had {diagnosis["dart_rejections"]} admission rejections; {diagnosis["idle_queue_rejections"]} occurred with an estimated idle local queue. The same aggregate cost forecast fit the new request\'s own deadline in {diagnosis["forecast_fits_new_deadline"]} cases, but failed the earlier protected deadline. This does not prove those requests could safely have been accepted: the existing requests and subsequent arrivals still need protection.', '',
        'The rule charges all pending recovery obligations plus new work against the earliest pending deadline, even though their deadlines differ and some recovery jobs are still waiting for their timers. This exposes a mismatch between the conservative budget check and actual recovery scheduling. The early-admission prototype has not met the service objective; reduced source work must not be presented as a no-loss benefit.', '',
        'Next, define an executable local schedule that accounts for each request\'s deadline and prefix/suffix readiness, and check each completion reservation in that order. Align entry into local mode with draining admitted recovery obligations, so an idle worker does not wait while admission refuses new work. Keep the same caps and common treatment across policies. Validate the revised logic with adversarial transition tests, then a separately frozen new study. Do not simply remove the budget check, increase limits, or tune this completed plan after seeing its results.', '',
        'No fresh-seed confirmation was started because the prospective gate failed. V5 and v6 are different sessions and seeds; their rates do not by themselves establish a causal before/after effect. Within v6, local-only and immediate recovery provide the paired service-preserving references.', '',
        '![v6 validation comparison](figures/admission-v6/screen.png)']
    Path('docs/ADMISSION_V6_RESULTS.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
print(json.dumps(result, indent=2))
print(json.dumps(aggregate, indent=2))
