# Reproduce the operating-point paper

Companion package for Kai F. Billings, **Operating Limits of Reserved Recovery
for Split Inference Under Intermittent Connectivity** (November 2026 revision).
This package preserves the observed no-service-loss requirement, the 264 ms
fixed timer, and the original resource limits. It does not launch experiments
when you run the analysis commands below.

## Three reproducibility levels

1. **Regenerate the paper:** included decision records and a request-195 trace
   excerpt reproduce Tables I–III and Figures 1–2. No hardware, model weights,
   ImageNet images, or PyTorch are required.
2. **Audit raw measurements:** the four separately packaged raw archives allow
   recomputation of service, source work, phase scores, image order and resource
   checks for all 368 trials. They contain no image pixels or model weights.
3. **Repeat on hardware:** run the unchanged, hash-locked runners on a Jetson
   Orin Nano Super source and Apple M4 MacBook Pro helper. Timing and pass counts
   can change with hardware, system load and Wi-Fi. A rerun is a replication,
   not a byte-identical replay of the measurements.

## Quick start: results and figures

Run from the repository root with Python 3.12:

```sh
python -m venv .venv-analysis
# macOS/Linux
source .venv-analysis/bin/activate
# Windows PowerShell alternative: .venv-analysis\Scripts\Activate.ps1
python -m pip install -r reproducibility/requirements-analysis.txt
python -m unittest discover -s reproducibility/tests -v
python reproducibility/reproduce.py --output results/reproduced-paper-01
```

Use a new output directory each time. The script verifies the package inventory,
frozen implementation/profile/runner hashes, all paired gates and trial coverage
before writing results. `--no-figures` skips plotting. The analysis dependency pins
are the versions used to test this package, not the historical device environments.

| Output | Manuscript mapping |
|---|---|
| `table1-operating-points.csv` | Table I, number of conditions passing both gates |
| `boundary-condition-results.csv` | Every operating point, policy and condition |
| `table2-initial.csv` | Table II, initial three-condition recovery evidence |
| `table3-timer.csv` | Table III, first five-condition timer confirmation |
| `paired-seed-differences.csv` | All 180 nonlocal paired comparisons |
| `figure1-seed-variation.png/.pdf` | Figure 1, compact portrait layout |
| `figure1-seed-variation-slides.png/.pdf` | Same data in a landscape layout |
| `figure2-request195.csv/.png/.pdf` | Figure 2, actual recovered-request timeline |
| `verification.json` | Counts and the reproduced pass matrix |

Expected Table I (DART / adaptive / fixed): **3/3/5**, **0/0/0**, **3/2/0**
for (25 requests/s, 500 ms), (30 requests/s, 500 ms), and (25 requests/s, 400 ms).
Numerical values and decisions are reproducible. PDF metadata, font rendering,
and image file bytes can differ across plotting environments.

## Evidence stages and frozen inputs

| Stage | Protocol | Seeds A / B | Trials | Submissions | Images |
|---|---|---|---:|---:|---:|
| Initial | `configs/studies/final-v1/protocol.json` | 9511,9512 / 9521,9522 | 48 | 28,800 | 2,336 distinct |
| Timer confirmation | `configs/studies/timer-confirm-v1/protocol.json` | 9711,9712 / 9721,9722 | 80 | 48,000 | 2,400 new |
| Boundary confirmation | `configs/studies/boundary-confirm-v1/protocol.json` | 10011,10012 / 10021,10022 | 240 | 153,600 | 2,880 new |

The original files remain in their original repository locations. `manifest.json`
records their exact bytes, the source snapshot, runners, decision exports,
environment records and raw-archive checksums. The controller digest is computed
over sorted `src/dart/*.py` filenames and LF-normalized contents. A dirty historical
checkout means a Git revision alone cannot identify the executed implementation.
Do not edit the frozen runner to fix its stale tuning-only docstring: its hash
is part of the confirmation protocol. Its executed cases use evaluation inputs.

Boundary seeds have disjoint 720-image manifests. A seed samples 600 images for
25/s and 720 for 30/s. Each trial lasts 24 s. Four policies and five conditions
are paired on image order and arrivals. Each group of three trials visits all
operating points in randomized order. Session B starts with a fresh helper.

## Interpretation and pass rule

For every paired seed, timely completion and correct-before-deadline rate must
both be at least local-only. TCP trials also require this in every contiguous
fault phase. Rejections remain in the submitted-request denominator. A condition
passes efficiency only if service passes and source execution per submission is
strictly lower on every seed. A favorable pooled mean cannot rescue a failed seed.

Source execution includes prefix work and all local execution, including losing
attempts. It is measured through host return, not pure GPU busy time, total
two-device energy or end-to-end response time. Four seeds across two sessions
provide descriptive comparisons. Repeated submissions are correlated and do not
establish a population no-loss guarantee. The figure's black crosses mark service
failures even when source execution is lower.

## Raw audit

The prepared release directory contains `raw/` with the four archives listed in
`manifest.json`. No public download URL is claimed until that release is uploaded.
Point this command at that directory; the auditor reads the archives in place
and does not extract archive members. It uses a temporary uncompressed tar for
efficient reads; allow about 1.5 GB of temporary disk space:

```sh
python reproducibility/audit_raw.py --archives /path/to/release/raw \
  --output results/raw-audit-01.json
```

Expected: 368 audited trials, zero resource-cap violations, maximum pending 8,
remote 5 and committed activation bytes 11,239,424. The decision exports are
byte-for-byte copies of each archived `decision.json`. The timeline excerpt is
checked against the full original report during this audit. Existing measured
outcomes, including failures of the service gate, are retained.

## Hardware replication and release

Follow [environment setup](ENVIRONMENTS.md), then
[hardware replication](HARDWARE.md). The repository contains image paths, labels
and hashes but excludes ImageNet archives, images, model weights, SSH credentials,
virtual environments and caches. Obtain ImageNet through its access process.
Public distribution and licensing status are described in [release notes](RELEASE.md).
