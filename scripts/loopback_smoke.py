"""Run two processes on this host. This is NOT an Orin/M4 benchmark."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import time
import uuid


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--weights", choices=["random", "pretrained"], default="pretrained")
    p.add_argument("--model", choices=["resnet18", "resnet50"], default="resnet18")
    p.add_argument("--image")
    args = p.parse_args()
    out = Path("results") / ("loopback-" + uuid.uuid4().hex)
    out.mkdir(parents=True)
    ready = out / "helper-ready.json"
    base = [sys.executable, "-m", "dart"]
    common = ["--weights", args.weights, "--model", args.model, "--device", "cpu"]
    with (out / "helper.log").open("w", encoding="utf-8") as log:
        child = subprocess.Popen(base + ["helper", *common, "--port", "0",
                                       "--ready-file", str(ready)], stdout=log, stderr=log)
        try:
            until = time.monotonic() + 180
            config = None
            while time.monotonic() < until:
                if child.poll() is not None:
                    raise RuntimeError(f"Helper exited; see {out / 'helper.log'}")
                if ready.exists():
                    try:
                        config = json.loads(ready.read_text())
                        break
                    except json.JSONDecodeError:
                        pass
                time.sleep(.1)
            if config is None:
                raise TimeoutError(f"Helper did not become ready; see {out}")
            for split in ("layer1", "layer2", "layer3"):
                command = base + ["client", *common, "--port", str(config["port"]),
                                  "--split", split, "--output", str(out / f"{split}.json")]
                if args.image:
                    command += ["--image", args.image]
                subprocess.run(command, check=True, timeout=120)
        finally:
            child.terminate()
            try:
                child.wait(timeout=10)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
    print(f"Two-process CPU loopback passed. Reports: {out}")


if __name__ == "__main__":
    main()
