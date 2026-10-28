"""Short synthetic controller check; never used to select performance settings."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

p = argparse.ArgumentParser()
p.add_argument('--plan', required=True)
p.add_argument('--profile', required=True)
p.add_argument('--host', required=True)
p.add_argument('--output', required=True)
a = p.parse_args()
if Path(a.output).exists():
    raise FileExistsError(a.output)
plan = json.loads(Path(a.plan).read_text())
case = next(c for c in plan['cases'] if c['policy'] == 'deadline')
params = dict(plan['base_parameters'], **case['parameters'])
params.update(policy='deadline', split='layer2', purpose='development')
params.pop('trial_timeout')
command = [sys.executable, '-m', 'dart.queued', '--profile', a.profile, '--host', a.host,
           '--output', a.output, '--rate', '25', '--duration', '2', '--deadline-ms', '500', '--seed', '6900']
for key, value in params.items():
    command += ['--' + key.replace('_', '-'), str(value)]
subprocess.run(command, check=True)
report = json.loads(Path(a.output).read_text())
assert report['activation_reserved_remaining_bytes'] == report['activation_remaining_bytes'] == report['remote_remaining_requests'] == 0
assert report['activation_committed_peak_bytes'] <= params['activation_limit_bytes']
assert report['pending_peak_requests'] <= params['max_live'] and report['remote_peak_requests'] <= params['max_live']
assert report['summary']['failed'] == 0
for rec in report['records']:
    assert not rec.get('prefix_attempt', {}).get('error')
    assert not any(attempt.get('error') for attempt in rec['attempts'] if attempt['path'] == 'local')
print('Synthetic controller functional checks passed; outcomes do not select settings.')
