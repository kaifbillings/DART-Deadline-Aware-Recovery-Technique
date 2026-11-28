import argparse
import json
import math
import socket
import time
import uuid

import torch

from . import protocol
from .models import SPLITS, SplitResNet
from .runtime import configure, device_for, file_hash, manifest, sync, write_json
from .service import HelperServer


def compare(reference, actual, atol, rtol):
    reference, actual = reference.cpu(), actual.cpu()
    return {
        "logits_close": bool(torch.allclose(reference, actual, atol=atol, rtol=rtol)),
        "top1_agrees": bool(torch.equal(reference.argmax(1), actual.argmax(1))),
        "reference_top1": reference.argmax(1).tolist(),
        "actual_top1": actual.argmax(1).tolist(),
        "max_abs_error": float((reference - actual).abs().max()),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="DART milestone 1 correctness harness")
    parser.add_argument("command", choices=["probe", "validate", "helper", "client"])
    parser.add_argument("--device", choices=["cpu", "cuda", "mps"], default="cpu")
    parser.add_argument("--model", choices=["resnet18", "resnet50"], default="resnet18")
    parser.add_argument("--weights", choices=["pretrained", "random"], default="pretrained")
    parser.add_argument("--cache-dir", default=".cache/torch")
    parser.add_argument("--threads", type=int, default=1)
    parser.add_argument("--split", choices=SPLITS, default="layer2")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--max-response-hold-ms", type=float, default=0, help="Explicitly enable bounded response-stall injection")
    parser.add_argument("--allow-peer", help="Helper-only permitted source IPv4 address")
    parser.add_argument("--port", type=int, default=50051)
    parser.add_argument("--timeout", type=float, default=30)
    parser.add_argument("--image", help="Optional local image; otherwise seeded synthetic input")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--requests", type=int, default=3)
    parser.add_argument("--atol", type=float, default=1e-4)
    parser.add_argument("--rtol", type=float, default=1e-3)
    parser.add_argument("--output", default="results/report.json")
    parser.add_argument("--ready-file", help="Helper writes actual bound port after model loads")
    parser.add_argument("--response-delay-ms", type=float, default=0,
                        help="Helper-only response delay test hook, not network emulation")
    parser.add_argument("--fault-mode", choices=["none", "disconnect-before", "disconnect-after"], default="none")
    args = parser.parse_args(argv)
    if (args.requests < 1 or not math.isfinite(args.timeout) or args.timeout <= 0
            or not math.isfinite(args.response_delay_ms) or args.response_delay_ms < 0
            or any(not math.isfinite(x) or x < 0 for x in (args.atol, args.rtol))):
        parser.error("Positive requests/timeout and finite nonnegative tolerances required")
    configure(args.cache_dir, args.threads)
    device = device_for(args.device)
    environment = manifest(device)
    if args.command == "probe":
        write_json(args.output, environment)
        print(json.dumps(environment, indent=2))
        return 0
    model = SplitResNet(args.model, args.weights, device)
    if args.command == "helper":
        with HelperServer((args.host, args.port), model, args.timeout,
                          args.response_delay_ms / 1000, args.fault_mode, args.allow_peer, args.max_response_hold_ms) as server:
            ready = {"host": args.host, "port": server.server_address[1],
                     "identity": model.identity, "environment": environment}
            if args.ready_file:
                write_json(args.ready_file, ready)
            print(json.dumps(ready), flush=True)
            server.serve_forever()
        return 0
    run_id = str(uuid.uuid4())
    report = {
        "run_id": run_id, "kind": "correctness_only_not_performance_benchmark",
        "environment": environment, "identity": model.identity,
        "input_kind": "image" if args.image else "synthetic",
        "image_sha256": file_hash(args.image) if args.image else None,
        "preprocessing": str(model.weight_spec.transforms()) if args.image else "seeded standard normal NCHW",
        "atol": args.atol, "rtol": args.rtol, "records": [],
        "clock": "source perf_counter_ns; helper reports durations only",
    }
    connection = None
    failed = False
    try:
        if args.command == "client":
            connection = socket.create_connection((args.host, args.port), args.timeout)
            connection.settimeout(args.timeout)
        for i in range(args.requests):
            x = model.input(args.image, args.seed + i)
            reference = model.full(x).cpu()
            splits = SPLITS if args.command == "validate" else [args.split]
            for split in splits:
                request_id = f"{i}-{split}"
                record = {"request_id": request_id, "split": split, "seed": args.seed + i}
                sync(device)
                record["arrival_ns"] = time.perf_counter_ns()
                activation = model.prefix(x, split)
                sync(device)
                record["prefix_end_ns"] = time.perf_counter_ns()
                record["activation_bytes"] = activation.numel() * activation.element_size()
                if connection:
                    protocol.send(connection, {"type": "infer", "run_id": run_id,
                        "request_id": request_id, "identity": model.identity, "split": split}, activation)
                    record["send_end_ns"] = time.perf_counter_ns()
                    response, actual = protocol.receive(connection, args.timeout)
                    if (response.get("type") != "result" or response.get("run_id") != run_id
                            or response.get("request_id") != request_id
                            or response.get("identity") != model.identity
                            or response.get("split") != split or tuple(actual.shape) != (1, 1000)
                            or type(response.get("helper_execution_ns")) is not int
                            or response["helper_execution_ns"] < 0
                            or not isinstance(response.get("helper_environment"), dict)):
                        raise protocol.ProtocolError(f"Invalid response: {response.get('message', 'identity/shape mismatch')}")
                    record["helper_execution_ns"] = response["helper_execution_ns"]
                    report["helper_environment"] = response["helper_environment"]
                else:
                    actual = model.suffix(activation, split).cpu()
                record["completion_ns"] = time.perf_counter_ns()
                record["elapsed_ms"] = (record["completion_ns"] - record["arrival_ns"]) / 1e6
                record.update(compare(reference, actual, args.atol, args.rtol))
                failed |= not (record["logits_close"] and record["top1_agrees"])
                report["records"].append(record)
    except (OSError, EOFError, ValueError, RuntimeError) as exc:
        report["error"] = f"{type(exc).__name__}: {exc}"
        failed = True
    finally:
        if connection:
            connection.close()
        report["passed"] = not failed
        write_json(args.output, report)
    print(f"{'PASS' if not failed else 'FAIL'}: {len(report['records'])} comparisons; {args.output}")
    return 1 if failed else 0
