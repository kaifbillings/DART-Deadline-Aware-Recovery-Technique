# Recorded environments and setup

`environments/jetson-boundary.json` is extracted from a measured boundary trial.
`environments/mac-setup.json` is the retained Mac setup probe, not a fresh probe
from the boundary sessions. This distinction is important: exact historical Mac
transitive package versions were not retained in a complete lockfile. These
instructions pin the known framework pair without claiming a full environment lock.

| Component | Jetson source | Mac helper |
|---|---|---|
| Device | Orin Nano Super, 8 GB class | MacBook Pro, Apple M4 |
| Recorded Python | 3.12.3 | 3.12.15 |
| Recorded platform | Linux 6.8.12-1021-tegra, aarch64, glibc 2.39 | macOS 27.0.1, arm64 |
| Framework | PyTorch 2.12.1+cu132 | PyTorch 2.9.1 |
| torchvision | 0.27.1+cu132 | 0.24.1 |
| Backend | CUDA 13.2 | MPS, CPU fallback unset |
| Execution | FP32, one framework thread | FP32, one framework thread |

Jetson Linux is R39.2.1. The tested system used 25 W mode 1, dynamic clocks
(no forced maximum-clock setting), Wi-Fi power saving off and active cooling.
These are recorded conditions, not a claim that a different JetPack can use the
same wheels. Preserve the existing OS/driver stack or treat a new stack as a new
replication environment. See `docs/JETSON_SETUP.md` for original setup evidence.

## Jetson

With a compatible Python 3.12 and the recorded R39/CUDA platform:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-jetson-jp72.txt
python -m pip install -e .
mkdir -p results/replication-environment
python -m pip freeze > results/replication-environment/jetson-pip-freeze.txt
python -m pip check > results/replication-environment/jetson-pip-check.txt
python -m dart probe --device cuda --output results/replication-environment/jetson.json
python -m dart validate --device cuda --model resnet50 --output results/replication-environment/jetson-splits.json
```

If `venv` lacks ensurepip, the original installation used a private environment
and PyPA's pip zipapp rather than changing system Python. The original
`pip check` reported a cuSPARSELt wheel-tag warning (`manylinux2014_sbsa`). A
compute-capability warning was also recorded. Do not report a clean dependency
check or silently patch vendor packages. Retain the actual warnings and require
successful CUDA execution and cross-device agreement before measurements.

Record `nvpmodel -q`, `uname -a`, `/etc/nv_tegra_release`, GPU/thermal telemetry,
the active Wi-Fi interface and its power-save state before each session. If
necessary, use the device's supported power-mode control to select the recorded
25 W mode. Do not assume mode ID 1 means the same thing on other images.

## Mac

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r reproducibility/requirements-mac.txt
python -m pip install -e .
mkdir -p results/replication-environment
python -m pip freeze > results/replication-environment/mac-pip-freeze.txt
python -m pip check > results/replication-environment/mac-pip-check.txt
python -m dart probe --device mps --output results/replication-environment/mac.json
python -m dart validate --device mps --model resnet50 --output results/replication-environment/mac-splits.json
```

Use native arm64 Python. Keep the Mac awake and connected for the entire session.
Leave `PYTORCH_ENABLE_MPS_FALLBACK` unset as in the recorded environment. Both
devices download torchvision's `ResNet50_Weights.IMAGENET1K_V2` weights on first
use; finish that download before measuring. The frozen state digest is
`68aa0468cf50a9e2b3d28d44e7e0109f4b4af01ca6670d203ef04ad256ad40ee`.
It is a model-state digest, not the checkpoint-file SHA-256.

No full pip lock or fresh boundary-session Mac probe has been reconstructed.
The package makes that evidence gap explicit rather than inventing versions.
