"""Warm single-device cost profiles, never a replacement for Orin measurements."""
import argparse
import time

import numpy as np

from .models import SPLITS, SplitResNet
from .runtime import configure, device_for, manifest, sync, write_json


def measure(fn, device, warmup, repeats):
    for _ in range(warmup):
        fn()
    sync(device)
    samples = []
    for _ in range(repeats):
        sync(device)
        start = time.perf_counter_ns()
        fn()
        sync(device)
        samples.append((time.perf_counter_ns() - start) / 1e6)
    return {"samples_ms": samples, "p50_ms": float(np.percentile(samples, 50)),
            "p95_ms": float(np.percentile(samples, 95))}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--model", choices=["resnet18", "resnet50"], default="resnet50")
    p.add_argument("--device", choices=["cpu", "cuda", "mps"], default="cpu")
    p.add_argument("--warmup", type=int, default=5)
    p.add_argument("--repeats", type=int, default=30)
    p.add_argument("--output", default="results/profile.json")
    args = p.parse_args()
    if args.warmup < 1 or args.repeats < 2:
        p.error("At least one warm-up and two repetitions required")
    configure(".cache/torch")
    device = device_for(args.device)
    model = SplitResNet(args.model, device=device)
    x = model.input(seed=0)
    report = {"kind": "single_device_synthetic_warm_profile", "environment": manifest(device),
              "identity": model.identity, "warmup": args.warmup, "repeats": args.repeats,
              "full": measure(lambda: model.full(x), device, args.warmup, args.repeats), "splits": {}}
    for split in SPLITS:
        activation = model.prefix(x, split)
        host_activation = activation.cpu()
        report["splits"][split] = {
            "activation_bytes": activation.numel() * activation.element_size(),
            "prefix": measure(lambda: model.prefix(x, split), device, args.warmup, args.repeats),
            "resident_suffix": measure(lambda: model.suffix(activation, split), device, args.warmup, args.repeats),
            "host_suffix": measure(lambda: model.suffix(host_activation, split), device, args.warmup, args.repeats),
            "copy_and_encode": measure(lambda: activation.detach().cpu().contiguous().numpy().tobytes(),
                                       device, args.warmup, args.repeats),
        }
    write_json(args.output, report)
    print(f"Profile saved: {args.output}")


if __name__ == "__main__":
    main()
