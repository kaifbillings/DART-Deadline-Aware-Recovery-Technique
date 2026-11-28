# ImageNet validation data

The Mac dataset root is `/Users/kaibillings/Projects/DART/data/imagenet`.
Prepared images live under `val/<WordNet ID>/`; `validation_manifest.json`
records portable relative paths and zero-based torchvision class labels.
The entire data directory is ignored by Git. No training images are required
for the core pretrained split-inference experiments.

Official archives: `ILSVRC2012_img_val.tar` and `ILSVRC2012_devkit_t12.tar.gz`.
Source: https://image-net.org/challenges/LSVRC/2012/2012-downloads.php
Use only in accordance with ImageNet's research/educational access terms.

From the repository root, after downloading both archives into `data/imagenet`:

```sh
python -m pip install -e '.[dataset]'
python -m dart.dataset --root data/imagenet
```

Preparation verifies both archive checksums against torchvision's official
ImageNet metadata before extraction, maps devkit IDs through WordNet IDs, and
checks 50,000 images with 50 per class. Raw devkit labels are not directly usable
as torchvision indices. Keep the archives for integrity checks and reproducibility.
Do not precreate an empty `val` directory: torchvision treats an existing one as
already extracted. If extraction is interrupted, inspect the partial directory
before retrying; the final count check prevents a partial corpus being accepted.

The manifest is an inventory, not a frozen experimental partition. Select and
record disjoint calibration/evaluation image IDs before tuning. The open-loop development harness accepts `--manifest data/imagenet/validation_manifest.json`
and `--max-images 32`; it selects a reproducible random subset using `--seed`,
preloads it, and cycles through those images. This is a functional check, not a
frozen experimental partition or full-corpus evaluation. Full-corpus accuracy is not implied by preparing the data.

Example on the Mac, without any remote helper:

```sh
.venv/bin/python -m dart.queued --model resnet50 --device mps --policy local --manifest data/imagenet/validation_manifest.json --max-images 32 --rate 5 --duration 4 --deadline-ms 1000 --output results/imagenet-local-smoke.json
```

On the configured Mac environment, package installation uses `.bootstrap/bin/uv pip install --python .venv/bin/python -e ".[dataset]"` rather than pip inside the runtime environment. SciPy is already installed there.

## Verified installation (2026-10-14)

Both official archive MD5 checks passed on the Mac. Preparation confirmed 50,000
images, 1,000 classes, and 50 images per class. The manifest is located at:
`/Users/kaibillings/Projects/DART/data/imagenet/validation_manifest.json`.

A native MPS ResNet50 local-only smoke run used 32 distinct seeded images: all
32 completed before the one-second deadline, 23 predictions were correct, and
retained activation bytes ended at zero. This small development sample verifies
label plumbing and metric computation, not full-dataset accuracy or recovery gain.
Report: `results/imagenet-local-smoke.json` (also retrieved to the Windows repo).
Manifest SHA256: `c574bbc138d0da3e47d2349240724f202488b1dbdb46270f38f52ab5b52764a4`.


## Frozen partitions (2026-10-28)

Use `configs/frozen/imagenet-partitions-v1/` for subsequent work: 5,000 images
for development, 5,000 for calibration, 5,000 for tuning, and 35,000 held out for
evaluation. Each class contributes 5/5/5/35 images. All 64 images found in prior
DART exposure records are confined to development. The manifests and image
contents have SHA-256 checksums. See [frozen protocol](FROZEN_PROTOCOL.md).
The 32-image examples above describe historical functional tests, not the new
scientific partitions. Frozen trials reject purpose mismatches and image changes
and require a distinct image for every request within a trial.
