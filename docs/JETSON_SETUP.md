# Orin Nano setup and validation

## Installed platform

Detected on 2026-10-28: Orin Nano Engineering Reference Developer Kit Super,
8 GB class (7.3 GiB reported by Linux), Ubuntu 24.04.4, Jetson Linux R39.2.1,
kernel 6.8.12-1021-tegra, NVIDIA driver 595.78. The existing power mode is 25 W
(mode 1), and nvfancontrol is active. Storage is a 233 GiB microSD filesystem.
No swap was configured. Power mode, clocks, drivers and system Python were not
changed during setup. Fan service status does not establish physical cooling
adequacy; check temperatures under sustained load before final experiments.

The repository is in `~/Projects/DART`; use `.venv/bin/python` inside that folder.
Git origin is the transferred bundle, not GitHub credentials. Source updates use
an inspected clean checkout and fast-forward bundle transfer, as on the Mac.

## Python environment

The system has Python 3.12.3 but lacks ensurepip. The private environment was
created with `python3 -m venv --without-pip .venv`; the official PyPA pip zipapp
at https://bootstrap.pypa.io/pip/pip.pyz bootstrapped pip inside it. This avoids
requiring administrator access or modifying the system Python installation.

The selected framework pair is PyTorch 2.12.1 / torchvision 0.27.1 with CUDA 13.2,
installed from the official PyTorch cu132 index. The pinned pair is in
`requirements-jetson-jp72.txt`. This is specific to the detected R39 platform;
do not reuse it on JetPack 6. NVIDIA confirms upstream cu132 package support for
Orin on JetPack 7.2:
https://forums.developer.nvidia.com/t/how-do-i-correctly-install-pytorch-on-jetpack-7-2/372773/5
The matching framework pair is documented at:
https://pytorch.org/get-started/previous-versions/

After the framework installation:

```sh
.venv/bin/python -m pip install -e .
.venv/bin/python -m pip check
.venv/bin/python -m dart probe --device cuda --output results/orin-environment.json
.venv/bin/python -m unittest discover -s tests -q
.venv/bin/python -m dart validate --device cuda --model resnet18 --output results/orin-resnet18.json
.venv/bin/python -m dart validate --device cuda --model resnet50 --output results/orin-resnet50.json
```

GPU availability alone is insufficient: require successful model execution and
split comparisons before accepting the environment. DART disables TF32 and uses
float32. The Mac retains its tested 2.9.1/0.24.1 installation; cross-device checks
must validate checkpoint hashes, predictions and logit tolerance across versions.

## Known upstream package warnings

`pip check` reports `nvidia-cusparselt-cu13 0.8.1 is not supported on this platform`.
Its downloaded filename is aarch64, but its internal WHEEL tag is
`py3-none-manylinux2014_sbsa`. This is an unresolved vendor metadata issue.
The installed vendor files were not patched. PyTorch pins this exact version;
blindly upgrading cuSPARSELt can introduce a declared dependency conflict.
Preserve `results/orin-pip-check-20261028.txt` alongside the environment evidence.
Do not describe this environment as having a clean package check.

PyTorch also emits a compute-capability 8.7 warning. NVIDIA explains that the
upstream sm_80 code runs on Orin with JetPack 7.2 and the warning is harmless:
https://forums.developer.nvidia.com/t/orin-agx-jp-7-2-pytorch-and-sm-87-support/378368/6
Warnings remain visible. Actual CUDA model and cross-device correctness tests,
rather than GPU discovery alone, determine acceptance for DART development.

## Data and transport

`data/imagenet-development` contains 32 labeled images selected with seed 17 from
the existing Mac validation manifest. Its manifest records source provenance.
It is a functional subset, not a held-out evaluation set. The full 50,000-image
corpus remains on the Mac; no images are committed to Git.

Wi-Fi is the available transport. Initial correctness checks use localhost-only
SSH forwarding via the Windows control computer so no private key is copied to
the Jetson and no inference service is exposed publicly. This adds an extra hop,
encryption, and forwarding work; these timings do not characterize a direct
Orin-to-Mac Wi-Fi path. A final network design and impairment scope must be fixed
before research measurements. Reserve device addresses in the router if DHCP
keeps changing them; do not guess an unused static address.

## Wi-Fi stability during setup

NetworkManager recorded repeated reassociation and DHCP restarts while the device
remained booted. Signal was strong and Wi-Fi power saving was initially enabled.
The user temporarily disabled power saving with:

```sh
sudo iw dev wlP1p1s0 set power_save off
iw dev wlP1p1s0 get power_save
```

This is a diagnostic change, not proof of the cause. It can revert on reconnect
or reboot. A router DHCP reservation can stabilize the address, but cannot by
itself prevent radio disconnects. Do not assign an arbitrary static address or
turn off DHCP across the network. Before research runs, fix and record the
connection settings and verify a stable management connection. The `sudo`
password stays in the user's terminal; unattended sudo was not enabled.

## Validation outcome

The Jetson passed 38 regression tests, 24 local CUDA split comparisons across
ResNet18/50, and 12 ResNet50 CUDA-to-MPS comparisons at the original tolerances.
A fresh six-policy healthy/outage smoke run passed all 12 labeled trials after
the temporary Wi-Fi adjustment, including resume and activation cleanup.
Earlier runs with startup-probe and real Wi-Fi failures are retained and excluded
from claims of clean validation. See VALIDATION.md for revisions and evidence.
One cuSPARSELt packaging metadata warning remains as documented above.

## Remaining research gates

Freeze disjoint calibration/tuning/evaluation image IDs and traces; establish
sustained thermal/memory behavior; select split and timing margins from real
source measurements; verify the final transport and impairment mechanism;
then run paired repetitions and ablations. Development smoke plans and warm
synthetic profiles are not evidence of a DART performance advantage.
