"""Apply a byte-verified experiment freeze; explicit tuning requires a new file."""
import hashlib
import json
from pathlib import Path

from .runtime import file_hash


KEYS = {'purpose', 'model', 'weights', 'device', 'split', 'max_images', 'fixed_ms',
        'margin_ms', 'overhead_ms', 'guard_ms', 'capacity_fallback', 'arrival_reserve_prefixes', 'pressure_reserve_slots', 'early_admission_reserve_slots', 'admission_resume_pending', 'admission_scheduling', 'recovery_dispatch', 'max_live', 'activation_limit_bytes',
        'transport_timeout', 'health_interval', 'health_timeout', 'trial_timeout'}


def implementation_hash():
    digest = hashlib.sha256()
    for path in sorted(Path(__file__).parent.glob('*.py')):
        digest.update(path.name.encode())
        digest.update(path.read_bytes().replace(b'\r\n', b'\n'))
    return digest.hexdigest()


def apply_settings(args, argv):
    frozen = json.loads(Path(args.settings).read_text(encoding='utf-8'))
    if frozen.get('schema') != 1 or set(frozen['parameters']) != KEYS:
        raise ValueError('Incomplete or unsupported frozen settings')
    if frozen.get('implementation_sha256') != implementation_hash():
        raise ValueError('Controller implementation differs from the frozen version')
    explicit = {v.split('=')[0] for v in argv if v.startswith('--')}
    if explicit & {'--' + key.replace('_', '-') for key in KEYS}:
        raise ValueError('Do not override frozen parameters; create a new reviewed freeze instead')
    for key in ('plan', 'profile', 'manifest'):
        if not getattr(args, key) or file_hash(getattr(args, key)) != frozen['inputs'][key + '_sha256']:
            raise ValueError(f'Frozen {key} checksum mismatch')
    for key, value in frozen['parameters'].items():
        setattr(args, key, value)
