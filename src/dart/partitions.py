"""Freeze class-balanced, content-addressed DART partitions without model scoring."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def partition(records, seen, seed, counts=(5, 5, 5, 35)):
    names = ('development', 'calibration', 'tuning', 'evaluation')
    if len(counts) != 4 or any(type(n) is not int or n < 1 for n in counts):
        raise ValueError('Four positive per-class counts required')
    paths = [r['path'] for r in records]
    if len(paths) != len(set(paths)) or not set(seen) <= set(paths):
        raise ValueError('Duplicate paths or unknown prior-exposure IDs')
    groups = defaultdict(list)
    for record in records:
        path = Path(record['path'])
        if path.is_absolute() or '..' in path.parts or '\\' in record['path']:
            raise ValueError('Portable relative image paths required')
        if type(record['label']) is not int or not 0 <= record['label'] < 1000:
            raise ValueError('Invalid label')
        groups[record['label']].append(record)
    output = {name: [] for name in names}
    for label, items in sorted(groups.items()):
        if len(items) != sum(counts):
            raise ValueError(f'Unexpected class size: {label}')
        rank = lambda r: hashlib.sha256(f'{seed}:{r["path"]}'.encode()).digest()
        exposed = sorted((r for r in items if r['path'] in seen), key=rank)
        if len(exposed) > counts[0]:
            raise ValueError(f'Prior exposure exceeds development allocation in class {label}')
        rest = sorted((r for r in items if r['path'] not in seen), key=rank)
        ordered = exposed + rest
        offset = 0
        for name, count in zip(names, counts):
            output[name].extend(ordered[offset:offset + count])
            offset += count
    return output


def freeze(source, root, exposure, output, seed='dart-imagenet-v1-20261028'):
    source, root, output = Path(source), Path(root).resolve(), Path(output)
    if output.exists():
        raise FileExistsError('Frozen partitions are immutable; choose a new version')
    data = json.loads(source.read_text())
    if data.get('dataset') != 'ILSVRC2012 validation' or len(data['records']) != 50000:
        raise ValueError('Official 50,000-image validation manifest required')
    if len({r['label'] for r in data['records']}) != 1000:
        raise ValueError('All 1,000 classes required')
    seen = set(json.loads(Path(exposure).read_text())['paths'])
    pieces = partition(data['records'], seen, seed)
    for name, records in pieces.items():
        for r in records:
            path = (root / r['path']).resolve()
            if not path.is_relative_to(root) or not path.is_file():
                raise ValueError('Image missing or outside dataset root')
            r['sha256'] = digest(path)
        print(f'Hashed {name}: {len(records)}', flush=True)
    output.mkdir(parents=True, exist_ok=False)
    index = {'schema': 1, 'seed': seed, 'source_manifest_sha256': digest(source),
             'prior_exposure_sha256': digest(exposure), 'prior_exposure_count': len(seen),
             'counts_per_class': dict(zip(pieces, (5, 5, 5, 35))), 'partitions': {},
             'scope': 'Held out from DART controller calibration/tuning, not from pretrained-model selection.'}
    for name, records in pieces.items():
        manifest = {'dataset': data['dataset'], 'partition': name, 'partition_schema': 1,
                    'seed': seed, 'count': len(records), 'classes': data['classes'],
                    'source_manifest_sha256': index['source_manifest_sha256'],
                    'label_convention': data['label_convention'], 'records': records}
        path = output / f'{name}.json'
        path.write_text(json.dumps(manifest, sort_keys=True, separators=(',', ':')) + '\n')
        index['partitions'][name] = {'file': path.name, 'sha256': digest(path), 'count': len(records)}
    (output / 'index.json').write_text(json.dumps(index, indent=2) + '\n')
    return index


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', required=True)
    p.add_argument('--root', required=True)
    p.add_argument('--prior-exposure', required=True)
    p.add_argument('--output', required=True)
    args = p.parse_args()
    print(json.dumps(freeze(args.source, args.root, args.prior_exposure, args.output), indent=2))


if __name__ == '__main__':
    main()
