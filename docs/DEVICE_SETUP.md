# Device setup and SSH deployment

The Orin is now available; see [Orin setup](JETSON_SETUP.md) for its platform and
validation status. Native MPS and Windows-to-Mac correctness checks
have passed on a small input set; see [validation](VALIDATION.md). The Mac project
is installed in `~/Projects/DART`, with Python at `.venv/bin/python`.

The Mac had only system Python 3.9.6, so an isolated `.bootstrap` environment was
used to install uv and provision Python 3.12.15 for `.venv`. System Python was not
replaced. Mac PyTorch/torchvision versions are 2.9.1/0.24.1. Source was transferred
using a Git bundle over SSH because GitHub credentials were not configured on the
Mac. Its current Git origin is that bundle, not an authenticated GitHub remote.

## Access

Use Windows OpenSSH to reach each machine. Enable Remote Login on the Mac and
configure an SSH key through the normal local authentication process. Do not put
passwords, private keys, local addresses, or personal SSH configuration in Git.
Verify host fingerprints before accepting them. Example aliases in your own SSH
config are `dart-mac` and `dart-orin`; these are placeholders, not configured hosts.

The supplied Windows setup script installs a dedicated public key. If the key has
a passphrase, enable/start the Windows `ssh-agent` service and load it with
`ssh-add` in your own terminal. Automated commands use the dedicated key with
`-i` and `-o IdentitiesOnly=yes`; without those options the non-default filename
may not be selected. No password or private key belongs in the repository.

Clone the repository separately on each device and check out the same revision.
Create a local Python virtual environment with `python3 -m venv .venv`. On macOS,
install a compatible native ARM64 PyTorch/torchvision pair; the initial Windows
reference pair is torch 2.9.1 / torchvision 0.24.1. Do not use the CPU-index
requirements file on Jetson. Inspect JetPack first and use NVIDIA's supported
wheel/container and matching torchvision:

- https://docs.nvidia.com/deeplearning/frameworks/install-pytorch-jetson-platform/index.html
- https://docs.nvidia.com/deeplearning/frameworks/install-pytorch-jetson-platform-release-notes/pytorch-jetson-rel.html
- https://docs.pytorch.org/docs/stable/notes/mps.html

Install the DART package with `python -m pip install -e .` after platform PyTorch.
Run `python -m dart probe --device mps --output results/mac-environment.json` on
the Mac; use `--device cuda` on Orin. An unavailable requested accelerator fails
explicitly. Record actual hardware memory, power settings, cooling, and software
versions alongside the generated manifest. Do not silently enable MPS fallback.

## First remote test

On Mac, from the repository's activated environment:

```sh
python -m dart validate --device mps --output results/mac-local.json
python -m dart helper --device mps --host 127.0.0.1 --port 50051
```

For functional access before the wired lab connection is ready, open an SSH tunnel
from the source/control machine: `ssh -N -L 50051:127.0.0.1:50051 dart-mac`.
Then run the client on that source machine with `--host 127.0.0.1`. Use `--device
cpu` on this Windows computer or `--device cuda` on the Orin. The local and remote
model/weights must match. SSH tunneling is a functional check, not the final wired
network experiment: encryption and forwarding add work.

For the eventual isolated wired lab setup, bind the Mac helper to its specific
wired address and allow only the source's experimental connection. Run:

```sh
python -m dart client --device cuda --host MAC_WIRED_ADDRESS --port 50051 --split layer2 --image data/test.jpg --output results/orin-mac.json
```

Use an actual image you have permission to use; no ImageNet redistribution is
included. Repeat all three splits and several images. The first accepted physical
milestone requires matching predictions, justified numerical tolerance, both
environment manifests, and the source-clock result log. Never claim that the
local loopback tests establish CUDA/MPS equivalence.

The service is an unauthenticated research protocol. It binds to localhost by
default; use an SSH tunnel or trusted isolated lab network. It accepts up to 16 concurrent connections while one worker serializes GPU
execution. Source activation retention and recovery are implemented as development
harnesses; cancellation of running work remains logical rather than preemptive.
