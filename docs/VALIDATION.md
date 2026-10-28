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

## Recovery development and ResNet50 checks (2026-10-14)

- 30 tests passed on Windows CPU and the native Mac environment. Coverage includes
  stage equivalence, framing, concurrent completion races, activation leases,
  deadline/queue rules, late results, explicit disconnect, capacity rejection,
  open-loop accounting, manifest labels, and arrival end boundaries.
- Pretrained ResNet50 passed nine local comparisons on each device and twelve
  Windows-prefix/Mac-MPS-suffix comparisons (nine synthetic, three real-image),
  covering all three splits at the original tolerance.
- ResNet50 checkpoint state SHA256:
  `68aa0468cf50a9e2b3d28d44e7e0109f4b4af01ca6670d203ef04ad256ad40ee`.
- Both devices produced warm full/prefix/suffix/copy profiles, retained as raw
  samples in `results/*resnet50-profile.json`. These are development costs.
- All six open-loop policy paths were exercised against a Mac helper delaying
  responses by 1.5 seconds. Final runs each submitted ten requests at 5/s,
  with a one-second deadline and four live slots. All reports accounted for every
  submission and ended with zero retained activation bytes. Returned predictions
  agreed with the sample's reference prediction. No ground-truth accuracy was
  inferred from that agreement; J remains null for these unlabeled runs.
- Reports: `results/mac-cross-resnet50-*.json`, `results/mac-queued-*.json`.
  Source final policy runs used revision `ea72d6a`; helper code was loaded at
  `aa53b69` (helper implementation unchanged). These are functional tests with
  application-level delay and an SSH tunnel, not paired research comparisons.

## Not established yet

Initial Orin CUDA and Orin-to-Mac equivalence checks are now recorded below.
Useful split speedup, sustained source GPU memory/thermal limits, calibrated network
outages, and statistically supported recovery benefit remain unmeasured. The open-loop runner remains a development implementation; frozen
calibration/evaluation partitions and hardware validation remain to be completed.

## Labeled data readiness (2026-10-14)

The official validation images and devkit passed their published checksums and
were prepared on the Mac (50,000 images / 1,000 classes). A 32-image native MPS
local-only smoke test at revision `558b981` completed all requests before deadline
and classified 23 correctly. Ground-truth labels now feed J directly. This is
only an integration check; no full-ImageNet or Orin recovery result is claimed.
See DATASET.md for paths and manifest provenance.


## Reconnection and experiment execution (2026-10-16)

Implementation revision: `5c57956`.

- All 37 automated tests passed on Windows CPU and native Apple silicon. Coverage
  includes health identity/nonce checks, availability generations, TCP interruption
  and reentry, paired-plan validation, hard child timeout, and resume provenance.
- Twelve Windows same-host pretrained ResNet50 trials passed (six policies each
  in healthy and interrupted conditions), including unchanged resume. This initial
  smoke preceded the additional manifest-hash check in the committed revision.
- Twelve labeled Mac CPU-source/CPU-helper ResNet50 trials passed on the committed
  revision, including unchanged resume. Every trial submitted five requests from
  the same seeded development subset. J was populated from ImageNet labels.
  These tiny same-host trials do not estimate generalization or policy superiority.
- Twelve Windows CPU-source/Mac MPS-helper ResNet50 trials passed over an SSH
  tunnel on the committed revision. Every trial accounted for five submissions,
  released all retained activation bytes, and resumed without rerunning. Every
  interrupted trial recorded available/unavailable/available and both scheduled
  outage transitions. The temporary helper and tunnel were stopped afterward.
- All trials used split layer2, batch one, frozen host-return profiles, and a TCP
  disconnect proxy. Outages were 0.6–1.6 seconds in 2.5-second trials; deadlines
  were 800 ms. No packet-level, Orin, or research-performance claim follows.

Local evidence: `results/runner-smoke-20261016`,
`results/cross-device-runner-20261016`, and
`results/mac-labeled-runner-summary-20261016.json`.
Full labeled evidence remains on the Mac at
`~/Projects/DART/results/labeled-runner-smoke-20261016`.


## Orin hardware setup and correctness (2026-10-28)

Source and helper revision during tests: `99d476b`. The source was the physical
Orin Nano Super, running Jetson Linux R39.2.1 with PyTorch 2.12.1+cu132 and
CUDA 13.2, Python 3.12.3, float32 and TF32 disabled. The helper was the existing
Mac MPS environment (PyTorch 2.9.1 / torchvision 0.24.1). See JETSON_SETUP.md for
hardware, installation provenance, and the unresolved cuSPARSELt metadata warning.
`pip check` is NOT clean; actual tested execution succeeds. No vendor files were
patched and no driver, power mode, or system Python changes were made.

- All 37 existing regression tests passed on the Jetson (CPU unit/integration
  coverage); separate GPU validation established CUDA execution.
- Twenty-four local CUDA comparisons passed: ResNet18 and ResNet50, three split
  points, three synthetic inputs and one real image per model. Maximum logit
  difference between full and split execution on the same GPU was zero.
- Twelve ResNet50 Orin-CUDA-prefix/Mac-MPS-suffix comparisons passed: three
  synthetic inputs and one real image at each split. All top predictions matched;
  maximum absolute logit difference was 2.861023e-6. Original tolerances remained
  atol=1e-4 and rtol=1e-3. The checkpoint state hash matched the prior ResNet50 hash.
- A 32-image labeled development subset was copied from the Mac's verified
  validation corpus with seed 17; its manifest retains the source-manifest hash.
  This is not a held-out partition or an ImageNet accuracy evaluation.
- A preliminary ResNet50 CUDA host-return profile was generated (5 warm-ups,
  30 samples per measured path). It is a warm synthetic development profile,
  not final calibration. A bounded tegrastats sample was captured separately.

Evidence is retained on the Jetson under `~/Projects/DART/results` and copied
locally into `results/orin-20261028`. These correctness tests used localhost SSH
forwarding through Windows across Wi-Fi. The extra hop and encryption preclude
interpreting these times as direct Orin-to-Mac network performance.


### Recovery runner audit and Wi-Fi interruption

The first 12 labeled CUDA/MPS trials completed and resumed without rerunning, but
the final audit rejected that smoke run: one trial began with an unexpected failed
initial health probe (200 ms timeout), then recovered before the planned outage.
Keep this evidence; it is not a clean paired validation result. This exposed a
missing child startup gate, fixed in `964b5a8`. A planned trial now requires its
own initial helper probe to succeed before any arrivals. A regression test proves
no workload starts when that probe fails; all 38 tests pass on Windows and Orin.

A separate repeat with a uniform 500 ms probe timeout stopped after three complete
trials when the Jetson's actual Wi-Fi connection dropped and its DHCP address
changed. The next trial was marked invalid_report by the helper preflight gate.
Remaining trials were not run. This is infrastructure failure, not a zero-score
policy result. The device did not reboot: NetworkManager logs showed repeated
reassociation and DHCP restarts with strong signal. Wi-Fi power saving was on;
its role is a hypothesis being tested, not an established cause.

Evidence: `results/orin-mac-runner-20261028` and
`results/orin-mac-runner-20261028-probe500ms` on the Jetson; a local archive is
`results/orin-20261028/orin-results-20261028.tar.gz`.


After the user temporarily disabled Wi-Fi power saving, a fresh run at revision
`964b5a8` passed all 12 labeled trials (six policies in healthy and interrupted
conditions), five submissions per trial, batch one, split layer2. Probe timeout
was 500 ms for every policy; probe interval was 100 ms. Every outage trial recorded
available/unavailable/available, all reports released retained activations, and
resume left the progress index unchanged. The helper code remained loaded from
`99d476b`; its implementation was unchanged by `964b5a8`.

This successful run is `results/orin-mac-runner-20261028-wifi-nosave` on the Jetson.
The complete evidence archive is copied to
`results/orin-20261028/orin-results-final-20261028.tar.gz` locally and extracted
under `results/orin-20261028/final`. Earlier unsuccessful audits are retained.
The temporary MPS helper and active test tunnels were stopped after validation.
A single stable run does not establish that power saving caused the earlier
failures. Final research still needs a stable fixed transport configuration,
representative calibration, held-out partitions, and independent repetitions.

## Frozen calibration and tuning-only pilot (2026-10-28)

The new 1,000-image representative calibration and 12-trial pilot are documented
in [CALIBRATION_20261028.md](CALIBRATION_20261028.md). All 44 regression tests pass,
including slow bookkeeping without false health transitions. The pilot used 468
submissions from the disjoint tuning partition, released every activation, and
resumed without rerunning completed trials. Raw evidence is in
`results/calibration-20261028/`; the versioned profile, settings and plans are in
`configs/frozen/orin-mac-wifi-v1/`. No held-out evaluation inference was run.
The measured fastest split p95 (145 ms) exceeded local p95 (46 ms), and the
network had long latency tails. Treat these as deployment limitations, not
proof of a recovery-performance benefit.
