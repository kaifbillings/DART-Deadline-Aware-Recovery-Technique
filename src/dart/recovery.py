"""Isolated-request real recovery demo. Not the proposal's open-loop experiment.

One request at a time; local queue estimate is zero. Both attempts are drained so
late/losing computation is observable. This validates lifecycle and timing logic,
not capacity, throughput, or queue-aware policy benefit.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import math
import socket
import time
import uuid

import numpy as np

from . import protocol
from .analysis import score
from .lifecycle import ActivationStore, Registry
from .models import SPLITS, SplitResNet
from .policies import AdaptiveTimeout, POLICIES, trigger_at
from .profile import measure
from .runtime import configure, device_for, manifest, sync, write_json


def remote_attempt(host, port, timeout, metadata, activation):
    started = time.perf_counter()
    try:
        with socket.create_connection((host, port), timeout=timeout) as conn:
            conn.settimeout(timeout)
            protocol.send(conn, metadata, activation)
            response, logits = protocol.receive(conn, timeout)
        if (response.get("type") != "result" or response.get("identity") != metadata["identity"]
                or response.get("request_id") != metadata["request_id"]
                or response.get("run_id") != metadata["run_id"]
                or response.get("split") != metadata["split"] or tuple(logits.shape) != (1, 1000)
                or type(response.get("helper_execution_ns")) is not int
                or response["helper_execution_ns"] < 0):
            raise ValueError("Invalid helper response")
        ended = time.perf_counter()
        return {"path": "remote", "started": started, "ended": ended,
                "prediction": int(logits.argmax()), "error": None,
                "compute_ms": response["helper_execution_ns"] / 1e6}
    except (OSError, EOFError, ValueError, RuntimeError) as exc:
        return {"path": "remote", "started": started, "ended": time.perf_counter(),
                "prediction": None, "error": str(exc), "compute_ms": None}


def local_attempt(model, activation, split):
    sync(model.device)
    started = time.perf_counter()
    logits = model.suffix(activation, split).cpu()
    ended = time.perf_counter()
    return {"path": "local", "started": started, "ended": ended,
            "prediction": int(logits.argmax()), "error": None,
            "compute_ms": (ended - started) * 1000}


def leased_call(store, key, fn, *args):
    try:
        return fn(*args)
    finally:
        store.release(key)


def run(args):
    configure(args.cache_dir)
    model = SplitResNet(args.model, args.weights, device_for(args.device))
    registry = Registry()
    store = ActivationStore(args.activation_limit_bytes)
    adaptive = AdaptiveTimeout(mean=args.fixed_ms / 1000, deviation=0)
    x = model.input(args.image, args.seed)
    activation = model.prefix(x, args.split)
    profile = measure(lambda: model.suffix(activation, args.split), model.device, 3, 10)
    suffix_cost = profile["p95_ms"] / 1000
    del activation
    run_id = str(uuid.uuid4())
    report = {"run_id": run_id, "kind": "isolated_request_recovery_not_open_loop",
              "policy": args.policy, "configuration": vars(args),
              "environment": manifest(model.device), "identity": model.identity,
              "suffix_profile": profile, "queue_estimate_seconds": 0,
              "records": [], "remote_compute_accounting": "unknown when response is lost",
              "input_kind": "image" if args.image else "synthetic",
              "cancellation": "logical expiry/completion; attempts drain for accounting"}
    with ThreadPoolExecutor(max_workers=1) as local_pool, ThreadPoolExecutor(max_workers=1) as remote_pool:
        for i in range(args.requests):
            key = str(i)
            x = model.input(args.image, args.seed + i)
            reference = int(model.full(x).cpu().argmax())  # correctness only, outside timed path
            start = time.perf_counter()
            deadline = start + args.deadline_ms / 1000
            registry.submit(key, deadline)
            record = {"request_id": key, "arrival": start, "deadline": deadline,
                      "label": args.label, "reference_top1": reference, "attempts": []}
            if args.policy == "local":
                logits = model.full(x).cpu()
                finish = time.perf_counter()
                registry.complete(key, "local", finish, int(logits.argmax()))
                record["attempts"].append({"path": "local", "started": start, "ended": finish,
                    "prediction": int(logits.argmax()), "error": None, "compute_ms": (finish - start) * 1000})
            else:
                activation = model.prefix(x, args.split)
                sync(model.device)
                offload = time.perf_counter()
                record["prefix_end"] = offload
                if not store.retain(key, activation):
                    registry.requests[key].status = "rejected"
                elif offload >= deadline:
                    registry.expire(key, offload)
                    store.release(key)
                else:
                    metadata = {"type": "infer", "run_id": run_id, "request_id": key,
                                "identity": model.identity, "split": args.split}
                    remote_tensor = store.acquire(key)
                    remote = remote_pool.submit(leased_call, store, key, remote_attempt,
                        args.host, args.port, args.transport_timeout, metadata, remote_tensor)
                    local = None
                    consumed = set()
                    failed = False
                    while registry.requests[key].status == "pending":
                        now = time.perf_counter()
                        completed = [(name, f.result()) for name, f in (("remote", remote), ("local", local))
                                     if f is not None and f.done() and name not in consumed]
                        for name, result in sorted(completed, key=lambda pair: pair[1]["ended"]):
                            consumed.add(name)
                            record["attempts"].append(result)
                            if result["error"]:
                                failed = True
                            else:
                                registry.complete(key, name, result["ended"], result["prediction"])
                        if registry.requests[key].status != "pending":
                            break
                        registry.expire(key, now)
                        if registry.requests[key].status != "pending":
                            break
                        when = trigger_at(args.policy, offload=offload, deadline=deadline,
                            suffix=suffix_cost, overhead=args.overhead_ms / 1000,
                            margin=args.margin_ms / 1000, guard=args.guard_ms / 1000,
                            fixed=args.fixed_ms / 1000, adaptive=adaptive.timeout, transport_failed=failed)
                        if local is None and now >= when:
                            record["planned_trigger"] = when
                            record["actual_trigger"] = now
                            local_tensor = store.acquire(key)
                            local = local_pool.submit(leased_call, store, key, local_attempt,
                                                      model, local_tensor, args.split)
                        time.sleep(.001)
                    store.release(key)  # attempts still hold leases if running
                    for name, future in (("remote", remote), ("local", local)):
                        if future is not None and name not in consumed:
                            result = future.result()
                            record["attempts"].append(result)
                            if result["error"] is None:
                                registry.complete(key, name, result["ended"], result["prediction"])
                    result = remote.result()
                    adaptive.observe(None if result["error"] else result["ended"] - offload)
                    record["remote_observation_after_drain"] = True
                del activation
            state = registry.requests[key]
            record.update(status=state.status, winner=state.winner, completion=state.completion,
                          prediction=state.prediction, duplicate_results=state.duplicate_results)
            record["reference_agrees"] = state.prediction == reference if state.prediction is not None else None
            report["records"].append(record)
    report["activation_peak_bytes"] = store.peak
    report["activation_remaining_bytes"] = store.used
    report["summary"] = score(report["records"])
    write_json(args.output, report)
    print(json.dumps(report["summary"]))
    print(f"Saved {args.output}; retained bytes after drain: {store.used}")
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--policy", choices=POLICIES, default="deadline")
    p.add_argument("--model", choices=["resnet18", "resnet50"], default="resnet18")
    p.add_argument("--weights", choices=["pretrained", "random"], default="pretrained")
    p.add_argument("--device", choices=["cpu", "cuda", "mps"], default="cpu")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=50051)
    p.add_argument("--requests", type=int, default=3)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--deadline-ms", type=float, default=500)
    p.add_argument("--fixed-ms", type=float, default=50)
    p.add_argument("--margin-ms", type=float, default=10)
    p.add_argument("--overhead-ms", type=float, default=0)
    p.add_argument("--guard-ms", type=float, default=2)
    p.add_argument("--transport-timeout", type=float, default=5)
    p.add_argument("--activation-limit-bytes", type=int, default=16 * 1024 * 1024)
    p.add_argument("--image")
    p.add_argument("--label", type=int, help="Verified ground-truth index; omit for unlabelled input")
    p.add_argument("--cache-dir", default=".cache/torch")
    p.add_argument("--split", choices=SPLITS, default="layer2")
    p.add_argument("--output", default="results/recovery.json")
    args = p.parse_args()
    numbers = (args.deadline_ms, args.fixed_ms, args.margin_ms, args.overhead_ms, args.guard_ms, args.transport_timeout)
    if (args.requests < 1 or any(not math.isfinite(x) or x < 0 for x in numbers)
            or args.deadline_ms == 0 or args.transport_timeout == 0
            or args.activation_limit_bytes < 0 or (args.label is not None and (not args.image or not 0 <= args.label < 1000))):
        p.error("Invalid bounds or label; labels require a real image")
    run(args)


if __name__ == "__main__":
    main()
