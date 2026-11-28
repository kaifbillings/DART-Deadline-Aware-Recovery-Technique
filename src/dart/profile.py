"""Warm single-device cost profiles, never a replacement for Orin measurements."""
import argparse
import time
import json
import math
from pathlib import Path

import numpy as np

from .models import SPLITS, SplitResNet
from .runtime import configure, device_for, manifest, sync, write_json


def load_costs(path, model, split):
    report = json.loads(Path(path).read_text(encoding="utf-8"))
    if report.get("cost_contract") != "host_return_v1" or report.get("identity") != model.identity:
        raise ValueError("Frozen profile must match weights and host-return cost contract")
    current = manifest(model.device)
    for key in ("device", "machine", "hostname", "platform", "torch", "torchvision", "threads", "precision"):
        if report["environment"].get(key) != current.get(key):
            raise ValueError(f"Profile environment mismatch: {key}")
    def budget(stat):
        return stat["budget_ms"] if "budget_ms" in stat else stat["p95_ms"]
    costs = {"full": budget(report["full"]) / 1000,
             "prefix": budget(report["splits"][split]["prefix"]) / 1000,
             "suffix": budget(report["splits"][split]["host_suffix"]) / 1000}
    if any(not math.isfinite(v) or v <= 0 for v in costs.values()):
        raise ValueError("Profile costs must be finite and positive")
    return costs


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
    p.add_argument("--weights", choices=["pretrained", "random"], default="pretrained")
    p.add_argument("--warmup", type=int, default=5)
    p.add_argument("--repeats", type=int, default=30)
    p.add_argument("--output", default="results/profile.json")
    args = p.parse_args()
    if args.warmup < 1 or args.repeats < 2:
        p.error("At least one warm-up and two repetitions required")
    configure(".cache/torch")
    device = device_for(args.device)
    model = SplitResNet(args.model, args.weights, device=device)
    x = model.input(seed=0)
    report = {"kind": "single_device_synthetic_warm_profile", "cost_contract": "host_return_v1", "environment": manifest(device),
              "identity": model.identity, "warmup": args.warmup, "repeats": args.repeats,
              "full": measure(lambda: model.full(x).cpu(), device, args.warmup, args.repeats), "splits": {}}
    for split in SPLITS:
        activation = model.prefix(x, split)
        host_activation = activation.cpu()
        report["splits"][split] = {
            "activation_bytes": activation.numel() * activation.element_size(),
            "prefix": measure(lambda: model.prefix(x, split).cpu(), device, args.warmup, args.repeats),
            "resident_suffix": measure(lambda: model.suffix(activation, split), device, args.warmup, args.repeats),
            "host_suffix": measure(lambda: model.suffix(host_activation, split).cpu(), device, args.warmup, args.repeats),
            "copy_and_encode": measure(lambda: activation.detach().cpu().contiguous().numpy().tobytes(),
                                       device, args.warmup, args.repeats),
        }
    write_json(args.output, report)
    print(f"Profile saved: {args.output}")


if __name__ == "__main__":
    main()
