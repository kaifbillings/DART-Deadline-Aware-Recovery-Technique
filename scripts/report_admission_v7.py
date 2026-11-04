"""Additional exact-configuration and per-request audit for the frozen v7 screen."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

from dart.analysis import score
from dart.runtime import file_hash, write_json

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--evidence', required=True)
p.add_argument('--output', required=True)
a = p.parse_args()
evidence, out = Path(a.evidence), Path(a.output)
plan_path = evidence/'configs/studies/admission-v7/screen.json'
plan = json.loads(plan_path.read_text())
root = evidence/'results/admission-v7-screen'
index = json.loads((root/'index.json').read_text())
rows = json.loads((out/'rows.json').read_text())
assert len(rows) == len(plan['cases']) == len(index['runs']) == 24
assert sum(r['submitted'] for r in rows) == 36000
local = {(r['scenario'], r['seed']): r for r in rows if r['policy'] == 'local'}
pairs = []
for r in rows:
    if r['policy'] == 'deadline':
        reference = local[r['scenario'], r['seed']]
        pairs.append(dict(name=r['name'], J_difference=r['J']-reference['J'],
            timely_difference=r['deadline_completion_rate']-reference['deadline_completion_rate'],
            source_ms_difference=r['source_execution_ms_per_submission']-reference['source_execution_ms_per_submission'],
            passed=r['J'] >= reference['J'] and r['deadline_completion_rate'] >= reference['deadline_completion_rate']))
assert len(pairs) == 4
diagnostics, peaks, trigger_counts = [], Counter(), defaultdict(Counter)
remote_errors = Counter()
for i, case in enumerate(plan['cases']):
    entry = index['runs'][str(i)]
    assert entry['status'] == 'complete'
    path = root/entry['report']
    assert file_hash(path) == entry['sha256']
    report = json.loads(path.read_text())
    expected = dict(plan['base_parameters'], **case['parameters'], policy=case['policy'], split=case['split'], purpose='tuning')
    expected.pop('trial_timeout')
    assert all(report['configuration'][key] == value for key, value in expected.items()), case['name']
    assert report['summary'] == score(report['records'])
    assert report['summary']['failed'] == 0
    for key in ('activation_remaining_bytes', 'activation_reserved_remaining_bytes', 'remote_remaining_requests'):
        assert report[key] == 0
    for key, limit in [('pending_peak_requests', 8), ('remote_peak_requests', 8), ('activation_committed_peak_bytes', 16777216)]:
        assert report[key] <= limit
        peaks[key] = max(peaks[key], report[key])
    for record in report['records']:
        trigger_counts[case['policy']][record.get('recovery_trigger_reason', 'no_local_recovery')] += 1
        for attempt in record['attempts']:
            if attempt['path'] == 'remote' and attempt.get('error'):
                remote_errors[attempt['error']] += 1
        admission = record.get('early_admission')
        if admission:
            assert admission['scheduling'] == 'per_request'
            assert admission['aggregate_budget_diagnostic_only'] is True
            for name in ('split_schedule', 'full_schedule'):
                s = admission[name]
                assert s['feasible'] == all(v['slack'] is None or v['slack'] >= 0 for v in s['steps'])
        if record['status'] != 'completed':
            diagnostics.append(dict(case=case['name'], policy=case['policy'], request_id=record['request_id'],
                status=record['status'], reason=record.get('rejection_reason'),
                full_first_violation=admission['full_schedule']['first_violation'] if admission else None,
                pending_at_arrival=record['pending_at_arrival'], remote_at_arrival=record['remote_live_at_arrival']))
aggregate = []
groups = defaultdict(list)
for row in rows:
    groups[row['scenario'], row['policy']].append(row)
for (scenario, policy), group in sorted(groups.items()):
    assert len(group) == 2
    aggregate.append(dict(scenario=scenario, policy=policy, variant=policy, submitted=sum(r['submitted'] for r in group),
        J=sum(r['J'] for r in group)/2, timely=sum(r['deadline_completion_rate'] for r in group)/2,
        source_ms=sum(r['source_execution_ms_per_submission'] for r in group)/2,
        rejected=sum(r['rejected'] for r in group), expired=sum(r['expired'] for r in group)))
decision = dict(service_gate_passed=all(p['passed'] for p in pairs), paired_service_cases=pairs,
    profile_sha256=plan['profile_sha256'], plan_sha256=file_hash(plan_path), implementation_sha256=plan['implementation_sha256'],
    complete_trials=24, submissions=36000, prediction_disagreements=sum(r['prediction_disagreements_with_local'] for r in rows),
    helper_unavailable_events=sum(r['health_unavailable_events'] for r in rows), remote_errors=dict(remote_errors),
    peaks=dict(peaks), recovery_trigger_counts={k:dict(v) for k,v in trigger_counts.items()},
    confirmation_started=False, held_out_images_used=0,
    limitation='Two-seed tuning screen; not a guarantee, independent-session confirmation, or held-out evaluation.')
write_json(out/'decision.json', decision)
write_json(out/'aggregate.json', aggregate)
write_json(out/'failure-diagnostics.json', diagnostics)
print(json.dumps(decision, indent=2))
