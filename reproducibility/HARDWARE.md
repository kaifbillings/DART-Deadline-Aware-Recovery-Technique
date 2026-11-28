# Repeat the frozen experiment

Run all commands from the repository root on the named device. Install the
environment first and run `python reproducibility/reproduce.py --no-figures
--output results/preflight-analysis` in the separate analysis environment to
verify source and evidence hashes. Preserve the frozen profile. Recalibrating
creates a new study and cannot be described as the same frozen protocol.

## Data and correctness

Obtain the ILSVRC2012 validation and devkit archives through ImageNet's download
process, as documented in `docs/DATASET.md`. Prepare the class-organized files:

```sh
python -m pip install -e '.[dataset]'
python -m dart.dataset --root data/imagenet
python reproducibility/check_images.py --dataset-root data/imagenet --stage boundary
```

Expected paths are `data/imagenet/val/<wnid>/ILSVRC2012_val_XXXXXXXX.JPEG`.
Use the frozen zero-based torchvision labels, not raw devkit class IDs. The
Jetson needs the selected image files. The helper executes received activations
and does not need the image corpus. Do not regenerate or edit the frozen image
manifests. They contain hashes, not image pixels. Reusing these now-observed
images reproduces the protocol but is not another unused held-out confirmation.

Before starting the fault-enabled helper, check clean CUDA-to-MPS predictions
on a development image. Start the helper on the Mac, substituting actual private
network addresses for `MAC_IP` and `JETSON_IP`:

```sh
python -m dart helper --device mps --model resnet50 --weights pretrained \
  --threads 1 --host MAC_IP --allow-peer JETSON_IP --port 50052
```

On the Jetson:

```sh
python -m dart client --device cuda --model resnet50 --weights pretrained \
  --threads 1 --host MAC_IP --port 50052 --split layer2 \
  --image PATH_TO_DEVELOPMENT_IMAGE --output results/cross-device-check.json
python -m unittest discover -s tests -q
```

Use the direct Wi-Fi path for measured inference. SSH is for management, not an
inference tunnel. Keep model warm-up, OS activity, power mode, cooling, interface
power saving and other workload conditions consistent. Record differences.

## Boundary sessions A and B

Stop the correctness helper. Start a fresh helper for session A on the Mac:

```sh
python -m dart helper --device mps --model resnet50 --weights pretrained \
  --threads 1 --host MAC_IP --allow-peer JETSON_IP --port 50052 \
  --max-response-hold-ms 500
```

On the Jetson:

```sh
python scripts/run_boundary_confirmation.py --session A --host MAC_IP \
  --output results/replication-boundary-A
```

After completion, stop and restart the Mac helper with the same command, then:

```sh
python scripts/run_boundary_confirmation.py --session B --host MAC_IP \
  --output results/replication-boundary-B
```

Each session contains 120 interleaved 24-second trials, so measured trial time
alone is 48 minutes per session. Readiness checks, loading, drainage and model
initialization add time. Keep both devices available until the process exits and
the final `decision.json` exists. A process exit alone does not establish success.
The runner creates its output directory with `exist_ok=False` and has no resume
mode. Retain interrupted outputs and classify whether any measurement occurred.
Use a new output path for a documented restart; do not discard measured failures.

No service/resource settings should be overridden. Limits are eight pending,
eight actual remote attempts, 16 MiB combined reserved/retained activations and a
serialized local worker. Model weights, preloaded inputs and allocator caches are
outside that 16 MiB accounting scope. Healthy, one/three TCP cuts and one/three
500 ms reply-stall schedules stay fixed. The 264 ms timer starts at offload, with
transport failure and deadline protection able to trigger recovery earlier.

## Earlier paper stages (optional)

Use a fresh helper for each session, identical fault allowance and new outputs.
The original initial stage and timer stage can be repeated with:

```sh
python scripts/run_final_v1.py evaluate --release-held-out --session A \
  --host MAC_IP --output results/replication-initial-A
python scripts/run_final_v1.py evaluate --release-held-out --session B \
  --host MAC_IP --output results/replication-initial-B
python scripts/run_timer_confirmation.py --session A --host MAC_IP \
  --output results/replication-timer-A
python scripts/run_timer_confirmation.py --session B --host MAC_IP \
  --output results/replication-timer-B
```

Check the relevant manifests with `check_images.py --stage initial` or `timer`
first. The initial check covers the full 35,000-image evaluation pool. These
commands preserve the original historical release flag and do not reclassify
previously observed images as unseen. Keep replication outputs separate from
the packaged historical evidence. Do not replace the package's decision files.
