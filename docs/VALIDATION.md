# Validation record

Date: 14 October 2026.

## Tested locally

- Windows x86-64 CPU, isolated Python 3.12 environment.
- PyTorch 2.9.1+cpu and torchvision 0.24.1+cpu.
- Explicit ResNet18 IMAGENET1K_V1 pretrained weights, downloaded from PyTorch.
- Three seeded synthetic input tensors, each compared at layer1, layer2, and layer3.
- Full versus split logits and top-1 predictions agree within atol=1e-4, rtol=1e-3.
- Separate source/helper processes communicate over real localhost TCP: all nine
  pretrained comparisons pass. This verifies the wire path, not a physical network.
- Unit/integration tests cover offline ResNet18/ResNet50 splitting, checkpoint
  identity, repeated TCP requests, shape/size rejection, receive timeout, truncation,
  nonfinite values, and mismatched checkpoint rejection.

Generated JSON records remain in ignored `results/`. Model weights remain in
ignored `.cache/`. Use `python -m unittest discover -s tests -v`,
`python -m dart validate`, and `python scripts/loopback_smoke.py` to reproduce.
Network tests need a local TCP-enabled execution environment; a sandbox that blocks
loopback traffic cannot run them correctly.

## Mac and cross-device validation

On 14 October 2026 the native ARM64 Mac environment was set up and tested:

- Apple M4 Pro, 24 GiB unified memory, macOS 27.0.1.
- Isolated Python 3.12.15, PyTorch 2.9.1, torchvision 0.24.1.
- MPS available and explicitly selected; MPS fallback environment unset.
- All 10 CPU unit/integration tests also pass on the Mac.
- Native MPS full-versus-split ResNet18: nine synthetic-input comparisons pass.
- Windows CPU prefix to Mac MPS suffix over an SSH tunnel: nine synthetic-input
  comparisons pass, three inputs at each of the three complete stage boundaries.
- A real-image preprocessing check using PyTorch Hub's public dog image passes at
  all three stage boundaries. All predictions match the Windows full-model
  reference (class index 258). This is a consistency check, not labeled accuracy.

| Split | Maximum absolute logit error across synthetic inputs | Real-image error |
|---|---:|---:|
| layer1 | 3.933906555175781e-06 | 7.62939453125e-06 |
| layer2 | 2.86102294921875e-06 | 4.76837158203125e-06 |
| layer3 | 2.86102294921875e-06 | 4.76837158203125e-06 |

All comparisons used atol=1e-4 and rtol=1e-3 without relaxing the initial tolerance.
Both devices reported identical state hash:
`094df4b1b397fac5e8410f369c01e0f392aec6657701f0391bfc1776146f7ff2`.
These tests used code revision `785747282ab397c1e85bbb80364ce1729148f2d6`.
The Mac manifests show a dirty checkout solely because the isolated `.bootstrap/`
directory was not yet ignored; no source files were modified there.

Reports: `results/mac-environment.json`, `results/mac-resnet18.json`,
`results/windows-mac-layer*.json`, and `results/windows-mac-image-layer*.json`.
The sample image stays outside Git and was obtained from
https://raw.githubusercontent.com/pytorch/hub/master/images/dog.jpg.
The temporary helper and SSH tunnel are stopped after testing.

## Not established yet

Orin CUDA correctness, Orin-to-Mac equivalence, broad image-suite correctness,
ImageNet accuracy, useful split speedup, memory/thermal profiles, deadline recovery,
concurrent request scheduling, and fault tolerance have not been measured.
Synthetic input success is not a classification-accuracy result. Timing records
are correctness diagnostics without the later experiment's warm-up/paired design.
