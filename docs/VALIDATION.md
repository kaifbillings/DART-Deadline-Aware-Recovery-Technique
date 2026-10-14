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

## Not established yet

Native Mac MPS correctness, Orin CUDA correctness, cross-backend equivalence,
ImageNet accuracy, useful split speedup, memory/thermal profiles, deadline recovery,
concurrent request scheduling, and fault tolerance have not been measured.
Synthetic input success is not a classification-accuracy result. Timing records
are correctness diagnostics without the later experiment's warm-up/paired design.
