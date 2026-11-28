"""Read-only check of legally obtained ImageNet files against frozen manifests."""
import argparse
from pathlib import Path
from reproduce import ROOT, read, sha, require

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--dataset-root',type=Path,required=True);p.add_argument('--stage',choices=['boundary','timer','initial'],default='boundary');a=p.parse_args()
    manifests=[ROOT/'configs/frozen/imagenet-partitions-v1/evaluation.json'] if a.stage=='initial' else sorted((ROOT/f'configs/studies/{a.stage}-confirm-v1').glob('[0-9]*.json'))
    seen=set()
    for m in manifests:
        for r in read(m)['records']:
            if r['path'] in seen:continue
            path=(a.dataset_root/r['path']).resolve();require(path.is_relative_to(a.dataset_root.resolve()),'Unsafe manifest path')
            require(path.is_file() and sha(path)==r['sha256'],f'Missing or changed image: {r["path"]}');seen.add(r['path'])
    print(f'Checked {len(seen)} image files. No files were modified.')
