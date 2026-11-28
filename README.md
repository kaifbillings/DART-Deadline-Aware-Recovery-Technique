# DART â€” Deadline-Aware Recovery Technique

Research prototype for deadline-aware local continuation of split inference.
Intended devices: **Jetson Orin Nano Super source + Apple M4 MacBook Pro helper**.

## Current paper and reproducibility

The completed study measures how offered load and deadline change the success of
reserved recovery on the Jetson Orin Nano Super and Apple M4 MacBook Pro.
Start with the [reproducibility package](reproducibility/README.md) to regenerate
all manuscript tables and figures without hardware or ImageNet. It includes
frozen protocols, environment setup, a raw-trace audit and hardware rerun commands.
The operating-point confirmation contains 240 trials and 153,600 submissions.
The package is prepared locally; public release assets are not yet published.

## Historical development record

The sections below record earlier milestones and superseded pending statuses.
For the current scientific claims and replication instructions, use the package
above and the [boundary results](reports/boundary-confirm-v1/RESULTS.md).

### Initial scaffold scope

Milestone 1 scaffold: explicit checkpoint/preprocessing, complete ResNet stage
splits, FP32 tensor transport, local-versus-remote logit comparison, environment
manifests, and source-monotonic timing records. ResNet18 is the default; ResNet50
is supported for the next stage. No recovery controller or performance benefit
is claimed by this implementation.

Windows CPU and native Mac MPS correctness checks now pass, including a real-image
Windows-prefix/Mac-suffix test at all three split points. The Orin is still pending.
See the [validation record](docs/VALIDATION.md) for exact evidence and limitations.

## Local Windows setup

Use Python 3.10 or newer with a compatible PyTorch build; the initial validation
environment uses Python 3.12. Create and activate a project virtual environment:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements-cpu.txt
python -m pip install -e .
python -m dart probe --output results/environment.json
python -m unittest discover -s tests -v
```

The user-specific development environment may have been created with the Codex
bundled Python. A normal Python install is preferable for independent reuse.
PyTorch is installed separately so installing this package does not replace a
Jetson-specific runtime. Weights are downloaded to `.cache/torch`, which is ignored
by Git. Reports and images are also ignored.

## Verify the model split

```powershell
python -m dart validate --requests 3 --output results/local-resnet18.json
python scripts/loopback_smoke.py
```

`validate` compares complete stage boundaries layer1, layer2, and layer3 against
the unchanged full classifier. `loopback_smoke.py` starts a separate helper process
and sends three sequential requests per split over TCP. Both default to explicit
pretrained weights. `--weights random` runs offline deterministic tests only.

Without `--image`, inputs are seeded synthetic tensors. These establish numerical
and protocol correctness, **not ImageNet accuracy**. To exercise actual checkpoint
preprocessing, use `--image path/to/image.jpg` with either command (or with the
loopback script). The file hash and transforms are recorded. A passing report
requires both logit closeness and top-1 agreement. A mismatch returns exit code 1.

The comparison runs the full reference first, outside the split timing interval.
The timing includes prefix execution through returned logits, excluding loading,
preprocessing, connection setup, and reference computation. It is a diagnostic,
not a warmed, independent-device performance benchmark. The helper reports its
own execution duration; clocks are never subtracted across machines.

## Manual source and helper

Terminal 1:

```sh
python -m dart helper --device cpu --port 50051
```

Terminal 2:

```sh
python -m dart client --device cpu --host 127.0.0.1 --port 50051 --split layer2 --output results/client.json
```

See [device setup](docs/DEVICE_SETUP.md) for SSH and native MPS, and
[Orin setup](docs/JETSON_SETUP.md) for the installed Jetson CUDA environment.
Device selection is explicit; the application does not silently fall back to CPU.
The helper rejects a different weight hash, split/shape mismatch, malformed frames,
and nonfinite tensors. Binary payloads use bounded framing, not pickle.

## Recovery development

See [pre-Orin implementation](docs/PRE_ORIN.md) for profiling, six recovery policies,
exactly-once completion, bounded activation retention, and preliminary open-loop
execution. See [ImageNet setup](docs/DATASET.md) for the labeled validation corpus.

Orin CUDA and Orin-to-Mac split correctness checks have passed. The held-out
partitions and the direct Wi-Fi timing configuration are now frozen; see
[frozen protocol](docs/FROZEN_PROTOCOL.md) and
[measured calibration results](docs/CALIBRATION_20261028.md).
The fastest measured split has higher p95 latency than local inference on this
hardware/network, so these measurements do not establish an offloading speedup.
The TCP-disconnection pilot is an integration check; held-out scientific runs
and packet-level network characterization remain separate work.
See [experiment runner](docs/EXPERIMENT_RUNNER.md) for restart/resume behavior.

## Revised feasibility study

The held-out evaluation is paused while the tuning-only feasibility and response-
stall study tests whether collaboration offers a useful trade-off. See
[the v2 protocol](docs/FEASIBILITY_V2.md) and [execution status](docs/FEASIBILITY_V2_STATUS.md).
Existing v1 freezes remain historical artifacts bound to their original source.

The completed [58-trial tuning study](docs/FEASIBILITY_V2_RESULTS.md) found a
source-work trade-off with lower completion, and fixed timeout outperformed
the v2 DART settings in the stall screen. Final evaluation remains paused
pending loaded timing and queue validation.

The [v3 loaded-timing study](docs/LOADED_TIMING_V3_RESULTS.md) corrects queue
execution timing and tests measured prefix-work reserves. See its report for
148 completed tuning/confirmation trials and the remaining admission bottleneck.

The [admission fallback engineering checkpoint](docs/ADMISSION_FALLBACK.md) adds
shared bounded local fallback and pending-pressure protection for recovering
policies. Corrected hardware validation is tracked in v5; held-out evaluation stays paused.

The [v5 engineering checkpoint](docs/ADMISSION_V5_STATUS.md) fixes a real
activation-reference retention issue and passes unit and real CUDA lifetime
checks. The corrected 24-trial screen and 60-trial confirmation are audited.
DART failed the no-loss gate; held-out evaluation remains paused. See the
[v5 results](docs/ADMISSION_V5_RESULTS.md) and [next target](docs/ADMISSION_NEXT_STEPS.md).
V4 partial confirmation is retained as diagnostic evidence.

The [earlier admission prototype](docs/EARLY_ADMISSION_IMPLEMENTATION.md) now
reserves prefix resources and routes new work locally before saturation, with
shared hysteresis and completion budgets. It is opt-in and locally tested.
The [v6 hardware validation](docs/ADMISSION_V6_RESULTS.md) completed 24 trials
after fresh calibration, but failed the no-loss gate because of admission-budget
rejections. Confirmation and held-out evaluation were not started; the next
correction is now implemented as an opt-in [per-request scheduler](docs/PER_REQUEST_SCHEDULING.md).
It checks individual deadlines, dispatches reserved work in that order, and drains
recovery when entering local mode. All 102 local tests pass; fresh hardware
validation and the unchanged no-loss gate remain required.

The [November 4 hardware calibration](docs/HARDWARE_CALIBRATION_20261104.md)
now verifies cross-device predictions and bounded controller operation with a
measured scheduling-overhead allowance. Short synthetic checks passed for DART;
the longer paired service gate and held-out evaluation remain pending.

The [v7 paired screen](docs/ADMISSION_V7_RESULTS.md) has now completed 24
60-second trials and 36,000 tuning submissions. DART matched local-only service
in every pair, but used 6.61% more source execution. Common pressure/drain
safeguards dominated recovery; no DART policy-timer trigger occurred. Held-out
evaluation remains paused while the execution-cost mechanism is investigated.

The [reserved recovery correction](docs/RESERVED_RECOVERY_IMPLEMENTATION.md)
now allows older remote work to finish during local mode when per-request
deadlines still fit. It preserves timers and deadline enforcement, passes 112
local tests, and remains opt-in.

The [v8 reserved-versus-eager comparison](docs/ADMISSION_V8_RESULTS.md)
completed 40 trials and 60,000 tuning submissions after shared recalibration.
Reserved DART preserved service in every pair, reduced source execution 5.74%
versus eager, and cut local continuations from 1,683 to 558. It still used
0.73% more source execution than local-only, so the overall efficiency objective
remains unproven. Resource limits were unchanged and the held-out partition
remains untouched. Local-only remains the supported efficient operating mode.
