"""Apply a byte-verified experiment freeze; explicit tuning requires a new file."""
import json
from pathlib import Path

from .runtime import file_hash


KEYS = {'purpose', 'model', 'weights', 'device', 'split', 'max_images', 'fixed_ms',
        'margin_ms', 'overhead_ms', 'guard_ms', 'max_live', 'activation_limit_bytes',
        'transport_timeout', 'health_interval', 'health_timeout', 'trial_timeout'}


def apply_settings(args, argv):
    frozen = json.loads(Path(args.settings).read_text(encoding='utf-8'))
    if frozen.get('schema') != 1 or set(frozen['parameters']) != KEYS:
        raise ValueError('Incomplete or unsupported frozen settings')
    explicit = {v.split('=')[0] for v in argv if v.startswith('--')}
    if explicit & {'--' + key.replace('_', '-') for key in KEYS}:
        raise ValueError('Do not override frozen parameters; create a new reviewed freeze instead')
    for key in ('plan', 'profile', 'manifest'):
        if not getattr(args, key) or file_hash(getattr(args, key)) != frozen['inputs'][key + '_sha256']:
            raise ValueError(f'Frozen {key} checksum mismatch')
    for key, value in frozen['parameters'].items():
        setattr(args, key, value)
