"""Execute paired plans in bounded child processes with immutable provenance."""
import argparse
from collections import defaultdict
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
import time

from .analysis import paired_interval
from .faults import normalize_intervals
from .policies import POLICIES
from .runtime import file_hash, write_json
from .connectivity import probe


def validate_trial(trial, duration):
    if (type(duration) not in (int, float) or not math.isfinite(duration) or duration <= 0
            or trial.get("policy") not in POLICIES or type(trial.get("seed")) is not int
            or trial["seed"] < 0 or not isinstance(trial.get("paired_block"), str)
            or not trial["paired_block"] or type(trial.get("deadline_ms")) not in (int, float)
            or not math.isfinite(trial["deadline_ms"]) or trial["deadline_ms"] <= 0):
        raise ValueError("Invalid trial metadata")
    offsets = trial.get("arrivals_seconds")
    if (not isinstance(offsets, list) or not offsets or len(offsets) > 1_000_000
            or any(type(x) not in (int, float) or not math.isfinite(x) or not 0 <= x < duration for x in offsets)
            or offsets != sorted(offsets)):
        raise ValueError("Arrival offsets must be a sorted nonempty bounded trace")
    hold = trial.get("response_hold_ms", 0)
    if type(hold) not in (int, float) or not math.isfinite(hold) or not 0 <= hold <= 30000:
        raise ValueError("Invalid response hold")
    stalls = normalize_intervals(trial.get("stall_intervals_seconds", []))
    if any(end > duration for _, end in stalls):
        raise ValueError("Stall window ends after arrivals")
    intervals = normalize_intervals(trial["outage_intervals_seconds"])
    if any(end > duration for _, end in intervals):
        raise ValueError("Outage ends after run duration")


def validate_plan(plan):
    duration = plan["duration_seconds"]
    blocks = defaultdict(list)
    if not plan.get("runs"):
        raise ValueError("Plan has no runs")
    for trial in plan["runs"]:
        validate_trial(trial, duration)
        blocks[trial["paired_block"]].append(trial)
    for block in blocks.values():
        if len(block) != len(POLICIES) or {t["policy"] for t in block} != set(POLICIES):
            raise ValueError("Each paired block must contain each policy exactly once")
        for key in ("seed", "deadline_ms", "arrivals_seconds", "outage_intervals_seconds", "scenario", "load_fraction", "response_hold_ms", "stall_intervals_seconds"):
            if any(t.get(key) != block[0].get(key) for t in block):
                raise ValueError(f"Paired block differs in {key}")
        if sorted(t["order"] for t in block) != list(range(len(POLICIES))):
            raise ValueError("Policy order must be a permutation")
    return [dict(t, duration_seconds=duration) for block in blocks.values()
            for t in sorted(block, key=lambda t: t["order"])]


def atomic_json(path, value):
    path = Path(path)
    temporary = path.with_suffix(path.suffix + ".tmp")
    write_json(temporary, value)
    temporary.replace(path)


def source_hash():
    h = hashlib.sha256()
    for path in sorted(Path(__file__).parent.glob("*.py")):
        h.update(path.name.encode())
        h.update(path.read_bytes())
    return h.hexdigest()


def wait_idle(host, port, identity, budget=10, probe_timeout=.5):
    deadline = time.monotonic() + budget
    error = None
    while time.monotonic() < deadline:
        try:
            return probe(host, port, min(probe_timeout, max(.01, (deadline - time.monotonic()) / 3)), identity, True)
        except (OSError, EOFError, ValueError) as exc:
            error = str(exc)
            time.sleep(.1)
    raise ValueError(f"Helper did not become reachable and idle: {error}")


def collect_summary(output, trials, index):
    rows = []
    grouped = defaultdict(dict)
    for i, trial in enumerate(trials):
        entry = index["runs"].get(str(i), {})
        row = {"trial": i, "paired_block": trial["paired_block"], "policy": trial["policy"],
               "status": entry.get("status", "not_run")}
        if entry.get("status") == "complete":
            report = json.loads((output / entry["report"]).read_text(encoding="utf-8"))
            row["summary"] = report["summary"]
            grouped[trial["paired_block"]][trial["policy"]] = (trial, report["summary"]["J"])
        rows.append(row)
    conditions = defaultdict(lambda: defaultdict(dict))
    for block_id, values in grouped.items():
        # A failed/missing policy invalidates the entire block for paired inference.
        if set(values) != set(POLICIES) or any(v[1] is None for v in values.values()):
            continue
        for policy, (trial, score) in values.items():
            key = json.dumps([trial.get("scenario"), trial.get("load_fraction"), trial["deadline_ms"]])
            conditions[key][policy][block_id] = score
    comparisons = []
    for condition, policies in conditions.items():
        for baseline in POLICIES:
            if baseline == "deadline" or len(policies[baseline]) < 2:
                continue
            ci = paired_interval(policies["deadline"], policies[baseline])
            comparisons.append({"condition": json.loads(condition), "baseline": baseline, **ci,
                                "meets_five_run_minimum": ci["paired_runs"] >= 5})
    return {"kind": "development_experiment_summary", "runs": rows, "paired_J_comparisons": comparisons,
            "limitations": "TCP disconnect proxy, not packet loss/netem. Synthetic/unlabeled inputs have no J. Invalid trials are not zero-score scientific observations."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--settings", help="Immutable calibrated settings with input hashes")
    parser.add_argument("--purpose", choices=["development", "tuning", "evaluation"], default="development")
    parser.add_argument("--plan", required=True)
    parser.add_argument("--profile", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--max-blocks", type=int)
    parser.add_argument("--model", choices=["resnet18", "resnet50"], default="resnet50")
    parser.add_argument("--weights", choices=["pretrained", "random"], default="pretrained")
    parser.add_argument("--device", choices=["cpu", "cuda", "mps"], default="cpu")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=50051)
    parser.add_argument("--split", choices=["layer1", "layer2", "layer3"], default="layer2")
    parser.add_argument("--manifest")
    parser.add_argument("--dataset-root")
    parser.add_argument("--max-images", type=int, default=32)
    parser.add_argument("--fixed-ms", type=float, default=50)
    parser.add_argument("--margin-ms", type=float, default=50)
    parser.add_argument("--overhead-ms", type=float, default=0)
    parser.add_argument("--guard-ms", type=float, default=2)
    parser.add_argument("--capacity-fallback", choices=["reject", "local"], default="reject")
    parser.add_argument("--arrival-reserve-prefixes", type=float, default=0)
    parser.add_argument("--pressure-reserve-slots", type=int, default=0)
    parser.add_argument("--early-admission-reserve-slots", type=int, default=0)
    parser.add_argument("--admission-resume-pending", type=int, default=1)
    parser.add_argument("--admission-scheduling", choices=["aggregate", "per_request"], default="aggregate")
    parser.add_argument("--recovery-dispatch", choices=["eager", "reserved"], default="eager")
    parser.add_argument("--max-live", type=int, default=8)
    parser.add_argument("--activation-limit-bytes", type=int, default=16 * 1024 * 1024)
    parser.add_argument("--transport-timeout", type=float, default=2)
    parser.add_argument("--health-interval", type=float, default=.25)
    parser.add_argument("--health-timeout", type=float, default=.2)
    parser.add_argument("--trial-timeout", type=float, default=120,
                        help="Hard process limit including load, warmup, arrivals and drain")
    args = parser.parse_args()
    if args.settings:
        from .settings import apply_settings
        apply_settings(args, sys.argv[1:])
    if args.purpose != "development":
        from .dataset import validate_partition
        if not args.manifest:
            raise ValueError("Frozen runs require a partition manifest")
        validate_partition(args.manifest, args.purpose)
    if (not math.isfinite(args.trial_timeout) or args.trial_timeout <= 0
            or (args.max_blocks is not None and args.max_blocks < 1)):
        parser.error("Positive trial-timeout and max-blocks required")
    plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
    if plan.get("purpose", "development") != args.purpose:
        raise ValueError("Plan purpose differs from input partition")
    profile = json.loads(Path(args.profile).read_text(encoding="utf-8"))
    if profile.get("cost_contract") != "host_return_v1":
        raise ValueError("Regenerate a host_return_v1 profile before experiments")
    trials = validate_plan(plan)
    if args.max_blocks:
        trials = trials[:args.max_blocks * len(POLICIES)]
    output = Path(args.output_dir).resolve()
    config = {k: v for k, v in vars(args).items() if k not in ("resume", "output_dir")}
    config.update(plan_sha256=file_hash(args.plan), profile_sha256=file_hash(args.profile),
                  manifest_sha256=file_hash(args.manifest) if args.manifest else None,
                  source_sha256=source_hash(), settings_sha256=file_hash(args.settings) if args.settings else None, python=sys.version)
    if args.resume:
        if json.loads((output / "configuration.json").read_text(encoding="utf-8")) != config:
            raise ValueError("Resume requires identical plan, profile, inputs, settings and source")
        index = json.loads((output / "index.json").read_text(encoding="utf-8"))
    else:
        output.mkdir(parents=True, exist_ok=False)
        atomic_json(output / "configuration.json", config)
        index = {"runs": {}}
        atomic_json(output / "index.json", index)
    for i, trial in enumerate(trials):
        previous = index["runs"].get(str(i), {})
        if previous.get("status") == "complete":
            if file_hash(output / previous["report"]) != previous["report_sha256"]:
                raise ValueError("Completed report changed since checkpoint")
            continue
        attempt = previous.get("attempt", 0) + 1
        stem = f"trial-{i:04d}-attempt-{attempt}"
        trial_path, report_path = output / f"{stem}-input.json", output / f"{stem}.json"
        atomic_json(trial_path, trial)
        command = [sys.executable, "-m", "dart.queued", "--trial", str(trial_path),
                   "--profile", str(Path(args.profile).resolve()), "--output", str(report_path)]
        for key in ("purpose", "model", "weights", "device", "host", "port", "split", "max_images", "fixed_ms",
                    "margin_ms", "overhead_ms", "guard_ms", "capacity_fallback", "arrival_reserve_prefixes", "pressure_reserve_slots", "early_admission_reserve_slots", "admission_resume_pending", "admission_scheduling", "recovery_dispatch", "max_live", "activation_limit_bytes",
                    "transport_timeout", "health_interval", "health_timeout", "manifest", "dataset_root"):
            value = getattr(args, key)
            if value is not None:
                command += ["--" + key.replace("_", "-"), str(value)]
        entry = {"status": "running", "attempt": attempt, "report": report_path.name,
                 "trial_sha256": file_hash(trial_path)}
        index["runs"][str(i)] = entry
        atomic_json(output / "index.json", index)
        started = time.monotonic()
        with (output / f"{stem}.log").open("w", encoding="utf-8") as log:
            try:
                entry["helper_instance_before"] = wait_idle(args.host, args.port, profile["identity"], probe_timeout=args.health_timeout)
                result = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, timeout=args.trial_timeout)
                entry["returncode"] = result.returncode
                if result.returncode:
                    entry["status"] = "invalid_exit"
                else:
                    report = json.loads(report_path.read_text(encoding="utf-8"))
                    if (report["summary"]["submitted"] != len(trial["arrivals_seconds"])
                            or report["activation_remaining_bytes"] != 0
                            or report.get("trial_sha256") != entry["trial_sha256"]
                            or report.get("profile_sha256") != config["profile_sha256"]
                            or report.get("input_manifest_sha256") != config["manifest_sha256"]):
                        raise ValueError("Trial accounting or provenance mismatch")
                    entry.update(status="complete", report_sha256=file_hash(report_path))
            except subprocess.TimeoutExpired:
                entry["status"] = "invalid_process_timeout"
            except (OSError, ValueError, KeyError) as exc:
                entry.update(status="invalid_report", error=str(exc))
        entry["elapsed_seconds"] = time.monotonic() - started
        atomic_json(output / "index.json", index)
        atomic_json(output / "summary.json", collect_summary(output, trials, index))
        print(f"{i + 1}/{len(trials)} {trial['policy']}: {entry['status']}", flush=True)
        if entry["status"] != "complete":
            # Stop on infrastructure failure rather than contaminate later trials.
            break
    atomic_json(output / "summary.json", collect_summary(output, trials, index))
    if any(entry["status"] != "complete" for entry in index["runs"].values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
