"""Save a compact, source-bound loaded profile without changing its budgets."""
import argparse
import json
from pathlib import Path
from dart.runtime import file_hash, write_json
from dart.settings import implementation_hash

p = argparse.ArgumentParser()
p.add_argument('--calibration', required=True)
p.add_argument('--output', required=True)
a = p.parse_args()
source, output = Path(a.calibration), Path(a.output)
if output.exists():
    raise FileExistsError(output)
report = json.loads(source.read_text(encoding='utf-8'))
assert report['kind'] == 'loaded_calibration_v4'
assert report['implementation_sha256'] == implementation_hash()
manifest = Path('configs/frozen/imagenet-partitions-v1/calibration.json')
assert report['input_manifest_sha256'] == file_hash(manifest)
allowed = {r['path'] for r in json.loads(manifest.read_text(encoding='utf-8'))['records']}
assert len(report['image_ids']) == len(set(report['image_ids'])) == 200
assert set(report['image_ids']) <= allowed
assert len(report['phases']) == 16
assert all(report['splits'][s][key]['budget_ms'] > 0
           for s in ('layer2', 'layer3') for key in ('prefix', 'host_suffix'))

def compact(value):
    if isinstance(value, dict):
        return {key: compact(item) for key, item in value.items() if key != 'samples_ms'}
    if isinstance(value, list):
        return [compact(item) for item in value]
    return value

profile = compact(report)
profile['calibration_sha256'] = file_hash(source)
write_json(output, profile)
print(json.dumps(dict(profile_sha256=file_hash(output), full_ms=profile['full']['budget_ms'],
                     splits=profile['splits'], guard_ms=1 + profile['event_loop_lag']['p99_ms'])))
