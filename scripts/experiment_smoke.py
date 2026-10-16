"""Real multi-process runner smoke test. Same-host results are functional only."""
import argparse
import json
from pathlib import Path
import random
import subprocess
import sys
import time

from dart.policies import POLICIES
from dart.runtime import write_json


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--profile", required=True)
    p.add_argument("--output-dir", required=True)
    p.add_argument("--model", default="resnet18", choices=["resnet18", "resnet50"])
    p.add_argument("--weights", default="random", choices=["random", "pretrained"])
    p.add_argument("--manifest")
    p.add_argument("--dataset-root")
    args = p.parse_args()
    out = Path(args.output_dir).resolve()
    out.mkdir(parents=True, exist_ok=False)
    trials = []
    for scenario, intervals in (("healthy", []), ("disconnect", [[.6, 1.6]])):
        order = list(POLICIES)
        random.Random(17).shuffle(order)
        for i, policy in enumerate(order):
            trials.append({"paired_block": scenario, "order": i, "policy": policy, "seed": 17,
                           "deadline_ms": 800, "scenario": scenario, "load_fraction": None,
                           "arrivals_seconds": [0, .5, 1, 1.5, 2], "outage_intervals_seconds": intervals})
    plan = out / "plan.json"
    write_json(plan, {"duration_seconds": 2.5, "runs": trials})
    ready = out / "ready.json"
    with (out / "helper.log").open("w", encoding="utf-8") as log:
        helper = subprocess.Popen([sys.executable, "-m", "dart", "helper", "--model", args.model,
            "--weights", args.weights, "--port", "0", "--ready-file", str(ready),
            "--response-delay-ms", "50"], stdout=log, stderr=log)
        try:
            deadline = time.monotonic() + 60
            while not ready.exists():
                if helper.poll() is not None or time.monotonic() >= deadline:
                    raise RuntimeError("Smoke helper did not start")
                time.sleep(.1)
            port = json.loads(ready.read_text())["port"]
            command = [sys.executable, "-m", "dart.experiment", "--plan", str(plan),
                "--profile", args.profile, "--output-dir", str(out / "runs"), "--model", args.model,
                "--weights", args.weights, "--port", str(port), "--max-live", "4",
                "--health-interval", ".1", "--health-timeout", ".2", "--trial-timeout", "60"]
            for key in ("manifest", "dataset_root"):
                if getattr(args, key):
                    command += ["--" + key.replace("_", "-"), getattr(args, key)]
            subprocess.run(command, check=True, timeout=900)
            # Resume must leave completed report checksums and attempts unchanged.
            before = (out / "runs/index.json").read_bytes()
            subprocess.run(command + ["--resume"], check=True, timeout=30)
            assert before == (out / "runs/index.json").read_bytes()
            index = json.loads(before)
            for i, entry in index["runs"].items():
                report = json.loads((out / "runs" / entry["report"]).read_text())
                assert report["summary"]["submitted"] == 5
                assert report["activation_remaining_bytes"] == 0
                if trials[int(i)]["scenario"] == "disconnect":
                    assert [e["available"] for e in report["health_events"]] == [True, False, True]
                    assert len(report["fault_events"]) == 2
            print(f"PASS: 12 trials, accounting, outage reentry, cleanup and unchanged resume: {out}")
        finally:
            helper.terminate()
            try:
                helper.wait(timeout=10)
            except subprocess.TimeoutExpired:
                helper.kill()
                helper.wait()


if __name__ == "__main__":
    main()
