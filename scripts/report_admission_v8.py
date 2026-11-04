"""Audit and compare all v8 treatments; keep per-pair service failures visible."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
from dart.analysis import score
from dart.runtime import file_hash, write_json
from dart.work_metrics import summarize as work_summary

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--evidence', required=True)
p.add_argument('--output', required=True)
a = p.parse_args()
base, out = Path(a.evidence), Path(a.output)
plan_path = base/'configs/studies/admission-v8/screen.json'
plan = json.loads(plan_path.read_text(encoding='utf-8'))
root = base/'results/admission-v8-screen'
index = json.loads((root/'index.json').read_text(encoding='utf-8'))
rows = json.loads((out/'rows.json').read_text(encoding='utf-8'))
assert len(rows) == len(plan['cases']) == len(index['runs']) == 40
assert sum(r['submitted'] for r in rows) == 60000
lookup = {r['name']: r for r in rows}
peaks, remote_errors = Counter(), Counter()
triggers, diagnostics = defaultdict(Counter), []
for i, case in enumerate(plan['cases']):
    entry = index['runs'][str(i)]
    assert entry['status'] == 'complete'
    path = root/entry['report']
    assert file_hash(path) == entry['sha256']
    report = json.loads(path.read_text(encoding='utf-8'))
    expected = dict(plan['base_parameters'], **case['parameters'], policy=case['policy'], split=case['split'], purpose='tuning')
    expected.pop('trial_timeout')
    expected.update({key: case[key] for key in ('duration', 'deadline_ms', 'seed', 'response_hold_ms')})
    assert all(report['configuration'][key] == value for key, value in expected.items())
    assert report['summary'] == score(report['records']) and report['summary']['failed'] == 0
    assert report['work'] == work_summary(report['records'], case['policy'], expected['duration'])
    trial = json.loads(path.with_name(path.stem+'-input.json').read_text(encoding='utf-8'))
    offsets = trial['arrivals_seconds']
    assert len(offsets) == case['rate'] * case['duration']
    assert 0 <= offsets[0] < 1/case['rate'] and offsets[-1] < case['duration']
    assert all(abs(b-a-1/case['rate']) < 1e-10 for a,b in zip(offsets, offsets[1:]))
    assert trial['stall_intervals_seconds'] == case['stall_intervals_seconds']
    for key in ('activation_remaining_bytes', 'activation_reserved_remaining_bytes', 'remote_remaining_requests'):
        assert report[key] == 0
    for key, cap in [('pending_peak_requests', 8), ('remote_peak_requests', 8), ('activation_committed_peak_bytes', 16777216)]:
        assert report[key] <= cap
        peaks[key] = max(peaks[key], report[key])
    mode = case['parameters']['recovery_dispatch']
    treatment = case['policy'] + ('/'+mode if case['policy'] not in ('local', 'no_recovery') else '')
    lookup[case['name']]['treatment'] = treatment
    for rec in report['records']:
        reason = rec.get('recovery_trigger_reason', 'no_local_recovery')
        triggers[treatment][reason] += 1
        if mode == 'reserved':
            assert reason not in ('scheduled_drain', 'pending_pressure')
        for attempt in rec['attempts']:
            if attempt['path'] == 'remote' and attempt.get('error'):
                remote_errors[attempt['error']] += 1
        admission = rec.get('early_admission')
        if admission:
            assert admission['scheduling'] == 'per_request' and admission['aggregate_budget_diagnostic_only']
            for key in ('split_schedule', 'full_schedule'):
                s = admission[key]
                assert s['feasible'] == all(v['slack'] is None or v['slack'] >= 0 for v in s['steps'])
        if rec['status'] != 'completed':
            diagnostics.append(dict(case=case['name'], treatment=treatment, request_id=rec['request_id'],
                status=rec['status'], reason=rec.get('rejection_reason'),
                first_violation=admission['full_schedule']['first_violation'] if admission else None))
local = {(r['scenario'], r['seed']): r for r in rows if r['policy'] == 'local'}
groups = defaultdict(list)
for r in rows:
    groups[r['treatment']].append(r)
gates, paired = {}, []
for treatment, group in sorted(groups.items()):
    assert len(group) == 4
    cases = []
    for r in group:
        ref = local[r['scenario'], r['seed']]
        cases.append(dict(name=r['name'], J_difference=r['J']-ref['J'],
            timely_difference=r['deadline_completion_rate']-ref['deadline_completion_rate'],
            source_ms_difference=r['source_execution_ms_per_submission']-ref['source_execution_ms_per_submission'],
            passed=r['J'] >= ref['J'] and r['deadline_completion_rate'] >= ref['deadline_completion_rate']))
    gates[treatment] = dict(passed=all(c['passed'] for c in cases), pairs=cases)
for policy in ('fixed', 'adaptive', 'immediate', 'deadline'):
    eager = {(r['scenario'], r['seed']): r for r in groups[policy+'/eager']}
    for r in groups[policy+'/reserved']:
        ref = eager[r['scenario'], r['seed']]
        paired.append(dict(policy=policy, scenario=r['scenario'], seed=r['seed'],
            J_difference=r['J']-ref['J'], timely_difference=r['deadline_completion_rate']-ref['deadline_completion_rate'],
            source_ms_difference=r['source_execution_ms_per_submission']-ref['source_execution_ms_per_submission'],
            continuation_difference=r['executed_local_continuations']-ref['executed_local_continuations']))
aggregate = []
for treatment, group in sorted(groups.items()):
    for scenario in ('healthy', 'response_stall'):
        selected = [r for r in group if r['scenario'] == scenario]
        assert len(selected) == 2
        aggregate.append(dict(variant=treatment, scenario=scenario,
            J=sum(r['J'] for r in selected)/2, timely=sum(r['deadline_completion_rate'] for r in selected)/2,
            source_ms=sum(r['source_execution_ms_per_submission'] for r in selected)/2,
            submitted=sum(r['submitted'] for r in selected), rejected=sum(r['rejected'] for r in selected),
            expired=sum(r['expired'] for r in selected)))
decision = dict(complete_trials=40, submissions=60000, treatment_service_gates=gates,
    reserved_minus_eager=paired, peaks=dict(peaks), recovery_trigger_counts={k:dict(v) for k,v in triggers.items()},
    prediction_disagreements=sum(r['prediction_disagreements_with_local'] for r in rows),
    helper_unavailable_events=sum(r['health_unavailable_events'] for r in rows), remote_errors=dict(remote_errors),
    plan_sha256=file_hash(plan_path), profile_sha256=plan['profile_sha256'], implementation_sha256=plan['implementation_sha256'],
    confirmation_started=False, held_out_images_used=0)
write_json(out/'decision.json', decision)
write_json(out/'paired-comparisons.json', dict(
    scope='Descriptive reserved-minus-eager differences in four matched condition/seed pairs per policy; no equivalence inference',
    comparisons=paired))
write_json(out/'aggregate.json', aggregate)
write_json(out/'failure-diagnostics.json', diagnostics)
write_json(out/'rows.json', rows)
write_json(out/'selection.json', dict(
    scope='V8 reserved-versus-eager tuning screen; no automatic confirmation selection',
    service_eligible_treatments=[k for k,v in gates.items() if v['passed']],
    confirmation_started=False,
    interpretation='Observed every-pair service gate only; execution savings versus local-only and independent confirmation remain separate requirements.'))
print(json.dumps({k:v['passed'] for k,v in gates.items()}, indent=2))
