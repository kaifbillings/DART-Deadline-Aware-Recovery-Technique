"""Measure representative host-return costs and the real healthy experiment path."""
import argparse
import asyncio
from collections import defaultdict
import json
import math
from pathlib import Path
import random
import time
import uuid

import numpy as np

from .connectivity import probe
from .faults import DisconnectProxy
from .models import SplitResNet, SPLITS
from .queued import LocalQueue
from .recovery import remote_attempt
from .runtime import configure, device_for, file_hash, manifest, write_json


def stats(values):
    if not values or any(not math.isfinite(v) or v < 0 for v in values):
        raise ValueError('Finite nonnegative measurements required')
    return {'samples_ms': values, 'count': len(values), 'mean_ms': float(np.mean(values)),
            'p50_ms': float(np.percentile(values, 50)), 'p95_ms': float(np.percentile(values, 95)),
            'p99_ms': float(np.percentile(values, 99)), 'max_ms': max(values)}


def calibration_records(path, root, slot):
    data = json.loads(Path(path).read_text())
    if data.get('partition') != 'calibration' or data.get('partition_schema') != 1:
        raise ValueError('Only frozen calibration data may set timing costs')
    grouped = defaultdict(list)
    for record in data['records']:
        grouped[record['label']].append(record)
    chosen = [records[slot] for _, records in sorted(grouped.items())]
    base = Path(root).resolve()
    for record in chosen:
        image = (base / record['path']).resolve()
        if not image.is_relative_to(base) or file_hash(image) != record['sha256']:
            raise ValueError('Calibration image content/path mismatch')
    return chosen


async def run(args, model, images, records):
    proxy = DisconnectProxy(args.host, args.port, [], args.timeout)
    port = await proxy.start()
    queue = LocalQueue()
    worker = asyncio.create_task(queue.worker())
    dispatch, lag, health, local_samples = [], [], [], []
    split_samples = {s: defaultdict(list) for s in SPLITS}
    origin = time.perf_counter()
    timer_running = True

    async def timer():
        while timer_running:
            due = time.perf_counter() + .001
            await asyncio.sleep(.001)
            lag.append(max(0., (time.perf_counter() - due) * 1000))

    async def local(fn):
        start = time.perf_counter()
        result = await queue.submit(fn, 0).future
        if 'error' in result:
            raise RuntimeError(result['error'])
        dispatch.append((result['started'] - start) * 1000)
        return result['value'], (result['ended'] - result['started']) * 1000

    tick = asyncio.create_task(timer())
    run_id = str(uuid.uuid4())
    instance = None
    try:
        instance = await asyncio.to_thread(probe, '127.0.0.1', port, args.timeout, model.identity, True)
        # Warm all source and remote paths before sampling, then sustain local load.
        for split in SPLITS:
            for j in range(5):
                act, _ = await local(lambda: model.prefix(images[0], split).cpu())
                await local(lambda: model.suffix(act, split).cpu())
                response = await asyncio.to_thread(remote_attempt, '127.0.0.1', port, args.timeout,
                    {'type': 'infer', 'run_id': run_id, 'request_id': f'warm-{split}-{j}',
                     'identity': model.identity, 'split': split}, act)
                if response['error']:
                    raise ValueError(response['error'])
        end_warm = time.perf_counter() + args.warm_seconds
        j = 0
        while time.perf_counter() < end_warm:
            x = images[j % len(images)]
            await local(lambda: model.full(x).cpu())
            j += 1
        dispatch.clear()
        lag.clear()
        order = list(range(len(images)))
        random.Random(20261028 + args.slot).shuffle(order)
        for i in order:
            x = images[i]
            reference, elapsed = await local(lambda: model.full(x).cpu())
            local_samples.append(elapsed)
            expected = int(reference.argmax())
            split_order = list(SPLITS)
            random.Random(i + args.slot).shuffle(split_order)
            for split in split_order:
                start = time.perf_counter()
                act, prefix_ms = await local(lambda: model.prefix(x, split).cpu())
                remote = await asyncio.to_thread(remote_attempt, '127.0.0.1', port, args.timeout,
                    {'type': 'infer', 'run_id': run_id, 'request_id': f'{i}-{split}',
                     'identity': model.identity, 'split': split}, act)
                end_to_end_ms = (time.perf_counter() - start) * 1000
                if remote['error'] or remote['prediction'] != expected:
                    raise ValueError(f'Remote calibration failed: {remote}')
                logits, suffix_ms = await local(lambda: model.suffix(act, split).cpu())
                if int(logits.argmax()) != expected:
                    raise ValueError('Local continuation mismatch')
                samples = split_samples[split]
                for name, value in [('prefix', prefix_ms), ('host_suffix', suffix_ms),
                                    ('remote_roundtrip', (remote['ended'] - remote['started']) * 1000),
                                    ('helper_execution', remote['compute_ms']), ('split_end_to_end', end_to_end_ms)]:
                    samples[name].append(value)
            t = time.perf_counter()
            current = await asyncio.to_thread(probe, '127.0.0.1', port, args.timeout, model.identity)
            health.append((time.perf_counter() - t) * 1000)
            if current != instance:
                raise ValueError('Helper restarted during calibration')
            if len(local_samples) % 100 == 0:
                print(f'Calibrated {len(local_samples)}/{len(images)} images', flush=True)
        splits = {split: {**{name: stats(v) for name, v in samples.items()},
                         'activation_bytes': math.prod(model.shape(split)) * 4}
                  for split, samples in split_samples.items()}
        return {'kind': 'representative_calibration', 'cost_contract': 'host_return_v1',
                'identity': model.identity, 'environment': manifest(model.device),
                'input_manifest_sha256': file_hash(args.manifest), 'slot': args.slot,
                'image_ids': [records[i]['path'] for i in order],
                'configuration': vars(args), 'full': stats(local_samples), 'splits': splits,
                'health_probe': stats(health), 'event_loop_lag': stats(lag),
                'local_dispatch': stats(dispatch), 'helper_instance': instance,
                'elapsed_seconds': time.perf_counter() - origin,
                'transport': 'direct device Wi-Fi TCP, via source loopback proxy identical to runner',
                'limitations': 'Sequential healthy path, not loaded capacity or a deadline guarantee; no evaluation images used.'}
    except Exception as exc:
        write_json(args.output + ".failed.json", {"kind": "invalid_calibration", "error": str(exc),
            "completed_images": len(local_samples), "full_samples_ms": local_samples,
            "split_samples": split_samples, "health_samples_ms": health,
            "environment": manifest(model.device), "configuration": vars(args)})
        raise
    finally:
        timer_running = False
        await tick
        await queue.queue.join()
        queue.queue.put_nowait(None)
        await worker
        queue.executor.shutdown()
        await proxy.close()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--manifest', required=True)
    p.add_argument('--dataset-root', required=True)
    p.add_argument('--host', required=True)
    p.add_argument('--port', type=int, default=50051)
    p.add_argument('--slot', type=int, choices=range(5), default=0)
    p.add_argument('--warm-seconds', type=float, default=60)
    p.add_argument('--timeout', type=float, default=30)
    p.add_argument('--device', choices=['cuda', 'cpu'], default='cuda')
    p.add_argument('--output', required=True)
    args = p.parse_args()
    if Path(args.output).exists():
        raise FileExistsError('Calibration outputs must be new')
    if not all(math.isfinite(v) and v > 0 for v in (args.timeout, args.warm_seconds)):
        raise ValueError('Positive timeout and warm-up required')
    configure('.cache/torch')
    records = calibration_records(args.manifest, args.dataset_root, args.slot)
    model = SplitResNet('resnet50', 'pretrained', device_for(args.device))
    images = [model.input(str(Path(args.dataset_root) / r['path'])) for r in records]
    report = asyncio.run(run(args, model, images, records))
    write_json(args.output, report)
    print(f'Calibration saved: {args.output}', flush=True)


if __name__ == '__main__':
    main()
