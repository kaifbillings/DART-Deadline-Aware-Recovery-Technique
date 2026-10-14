"""Deterministic workload and paired-run planning; does not execute experiments."""
import argparse
import math
import random

from .policies import POLICIES
from .runtime import write_json


def arrivals(rate, duration, seed, mode="fixed"):
    if not all(math.isfinite(x) and x > 0 for x in (rate, duration)):
        raise ValueError("Positive finite rate and duration required")
    if mode not in ("fixed", "bursty"):
        raise ValueError("Unknown arrival mode")
    if mode == "fixed":
        if rate * duration > 1_000_000:
            raise ValueError("Trace exceeds one million requests")
        return [i / rate for i in range(math.ceil(rate * duration)) if i / rate < duration]
    rng = random.Random(seed)
    result = []
    current = 0.0
    while current < duration:
        result.append(current)
        # Bursty mode uses a seeded mixture of short/long interarrival times.
        # Expected interval = 0.8 * 0.25/rate + 0.2 * 4/rate = 1/rate.
        current += (.25 if rng.random() < .8 else 4) / rate
        if len(result) > 1_000_000:
            raise ValueError("Trace exceeds one million requests")
    return result


def make_plan(local_rate, local_p95_ms, duration=30, seeds=5):
    if seeds < 5 or not all(math.isfinite(x) and x > 0 for x in (local_rate, local_p95_ms, duration)):
        raise ValueError("Positive measured costs and at least five paired seeds required")
    runs = []
    for load in (.25, .60, .90):
        for deadline_ratio in (1, 1.5):
            for scenario in ("healthy", "short_outages", "long_outages"):
                for seed in range(seeds):
                    order = list(POLICIES)
                    block = f"{load}-{deadline_ratio}-{scenario}-{seed}"
                    random.Random(block).shuffle(order)
                    trace = arrivals(load * local_rate, duration, seed)
                    budget = local_p95_ms * deadline_ratio / 1000
                    length = budget * (.25 if scenario == "short_outages" else 2)
                    # Shared absolute run offsets, not policy-dependent phase triggers.
                    outages = [] if scenario == "healthy" else [
                        [round(duration * f, 6), round(min(duration, duration * f + length), 6)]
                        for f in (.25, .5, .75)]
                    for order_index, policy in enumerate(order):
                        runs.append({"paired_block": block, "order": order_index, "policy": policy,
                                     "seed": seed, "load_fraction": load, "scenario": scenario,
                                     "deadline_ms": budget * 1000, "arrivals_seconds": trace,
                                     "outage_intervals_seconds": outages})
    return {"kind": "unexecuted_core_plan", "local_rate": local_rate,
            "local_p95_ms": local_p95_ms, "duration_seconds": duration,
            "warning": "Freeze using measured Orin costs; this file is not experimental evidence.",
            "runs": runs}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--local-rate", type=float, required=True)
    p.add_argument("--local-p95-ms", type=float, required=True)
    p.add_argument("--duration", type=float, default=30)
    p.add_argument("--output", default="results/core-plan.json")
    args = p.parse_args()
    plan = make_plan(args.local_rate, args.local_p95_ms, args.duration)
    write_json(args.output, plan)
    print(f"Saved {len(plan['runs'])} planned runs, not executed: {args.output}")


if __name__ == "__main__":
    main()
