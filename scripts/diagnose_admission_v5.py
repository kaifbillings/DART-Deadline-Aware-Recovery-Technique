"""Describe complete v5 evidence without changing selection or accepted outcomes."""
import json
from collections import Counter, defaultdict
from pathlib import Path

base = Path('results/admission-v5-evidence/results/admission-v5-confirmation')
plan = json.loads(Path('configs/studies/admission-v5/confirmation.json').read_text(encoding='utf-8'))
index = json.loads((base / 'index.json').read_text(encoding='utf-8'))
output = Path('reports/admission-v5/confirmation')
rows = json.loads((output / 'rows.json').read_text(encoding='utf-8'))
assert len(rows) == len(plan['cases']) == 60
groups = defaultdict(lambda: {'rejections': Counter(), 'cases': []})
checks = {
    'prediction_disagreements': sum(r['prediction_disagreements_with_local'] for r in rows),
    'health_unavailable_events': sum(r['health_unavailable_events'] for r in rows),
    'max_pending': 0, 'max_remote': 0, 'max_activation_bytes': 0,
}
for number, case in enumerate(plan['cases']):
    entry = index['runs'][str(number)]
    assert entry['status'] == 'complete'
    report = json.loads((base / entry['report']).read_text(encoding='utf-8'))
    for key, field in [('max_pending', 'pending_peak_requests'),
                       ('max_remote', 'remote_peak_requests'),
                       ('max_activation_bytes', 'activation_peak_bytes')]:
        checks[key] = max(checks[key], report[field])
    if case['policy'] not in ('deadline', 'fixed'):
        continue
    group = groups[case['scenario'] + '/' + case['policy']]
    rejected = [r for r in report['records'] if r['status'] == 'rejected']
    assert len(rejected) == report['summary']['rejected']
    group['rejections'].update(r['rejection_reason'] for r in rejected)
    group['cases'].append({
        'name': case['name'], 'seed': case['seed'], 'rejected': len(rejected),
        'expired': report['summary']['expired'],
        'details': [{
            'request_id': r['request_id'],
            'arrival_offset_seconds': r['arrival'] - report['source_start'],
            'reason': r['rejection_reason'],
            'pending_at_arrival': r['pending_at_arrival'],
            'remote_live_at_arrival': r['remote_live_at_arrival'],
            'activation_bytes_at_arrival': r['activation_bytes_at_arrival'],
            'capacity_budget_seconds': r.get('capacity_budget_seconds'),
        } for r in rejected],
    })
result = {
    'checks': checks, 'groups': dict(groups),
    'interpretation': 'Observed rejection reasons; causal fixes and counterfactual acceptance are not established by these logs.',
}
(output / 'failure-diagnostics.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps(checks))
for name, group in groups.items():
    print(name, dict(group['rejections']))
