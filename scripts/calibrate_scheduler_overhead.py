"""Add an empirical controller allowance without altering model timing samples.

Rule: loaded executor dispatch p99 + maximum context admission p99 + maximum
context final scheduling-decision-to-dispatch p99. This is a conservative sum
of observed components, not a complete instrumentation of the event loop or a
worst-case guarantee. Short synthetic contexts require subsequent validation.
"""
import argparse
import json
from pathlib import Path
from dart.calibrate import stats
from dart.runtime import file_hash, write_json
from dart.settings import implementation_hash

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--profile', required=True)
p.add_argument('--validation', required=True, nargs='+')
p.add_argument('--output', required=True)
a = p.parse_args()
if Path(a.output).exists():
    raise FileExistsError(a.output)
profile = json.loads(Path(a.profile).read_text())
assert profile['implementation_sha256'] == implementation_hash()
contexts = []
for path in sorted(p for directory in a.validation for p in Path(directory).glob('*.json')):
    report = json.loads(path.read_text())
    if 'records' not in report or not report.get('dispatch_schedule'):
        continue
    assert report['configuration']['admission_scheduling'] == 'per_request'
    dispatches, admissions = {}, []
    for record in report['records']:
        if 'early_admission' in record:
            admissions.append(1000*(record['actual_submission']-record['early_admission']['time']))
        prefix = record.get('prefix_attempt', {})
        if 'dispatched' in prefix:
            dispatches[record['request_id'], 'prefix'] = prefix['dispatched']
        for attempt in record['attempts']:
            if attempt['path'] == 'local' and 'dispatched' in attempt:
                stage = 'full' if attempt['execution_kind'].startswith('full') else 'suffix'
                dispatches[record['request_id'], stage] = attempt['dispatched']
    scheduling = [1000*(dispatches[s['request_id'], s['stage']]-s['decision_time'])
                  for s in report['dispatch_schedule']]
    contexts.append(dict(name=path.parent.name+'/'+path.stem, recovery_dispatch=report['configuration'].get('recovery_dispatch', 'eager'), evidence_sha256=file_hash(path),
        admission=stats(admissions), scheduling=stats(scheduling)))
assert len(contexts) == 8*len(a.validation), 'Expected four recovering policies in two conditions per validation directory'
profile['controller_overhead_ms'] = (profile['local_dispatch']['p99_ms']
    + max(c['admission']['p99_ms'] for c in contexts)
    + max(c['scheduling']['p99_ms'] for c in contexts))
profile['controller_overhead_calibration'] = dict(base_profile_sha256=file_hash(a.profile),
    rule=__doc__, contexts=contexts, service_gate_passed=None)
write_json(a.output, profile)
print(profile['controller_overhead_ms'])
