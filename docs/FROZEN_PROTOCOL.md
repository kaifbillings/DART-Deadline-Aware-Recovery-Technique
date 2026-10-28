# Frozen data and calibrated experiment protocol

The ImageNet manifests in `configs/frozen/imagenet-partitions-v1/` are immutable
versioned inputs. They partition all 50,000 official validation images into:

| Purpose | Images | Images per class |
|---|---:|---:|
| Development | 5,000 | 5 |
| Timing calibration | 5,000 | 5 |
| Controller tuning / integration pilots | 5,000 | 5 |
| Held-out evaluation | 35,000 | 35 |

All 64 images identified in the existing DART exposure audit, including entire
preloaded seed-0 and seed-17 subsets, are assigned to development. This audit
covers recorded DART usage, not unknown use outside the project. Every image has
an SHA-256 content checksum; every partition is checksummed in `index.json`.
Git preserves the exact JSON bytes across operating systems. The manifests
contain paths, labels and hashes, not image content. Official archive provenance
remains in the original prepared dataset manifest.

Evaluation is held out from DART controller development and parameter selection.
It is not an independent test of the pretrained model-selection process, since
ImageNet validation is a widely used model benchmark. Do not tune after observing
evaluation scores. A change justified by evaluation requires a new study protocol
and a genuinely unused test set, not renaming previously observed data.

## Calibration method

`python -m dart.calibrate` accepts only the frozen calibration partition. Slot 0
uses one image from each of 1,000 classes. It warms every split on both devices,
then sustains local execution for 60 seconds before sampling. Images are decoded
and preprocessed before the measurement clock. Measurements include FP32 host
returns and, for recovery, CPU activation reload onto the Orin GPU.

The source uses the same serialized worker as experiments. Remote calls open a
fresh TCP connection and traverse the same source loopback proxy as experiment
trials, then travel directly over Wi-Fi to the Mac. There is no Windows forwarding
hop. All three complete ResNet stages are measured in randomized order. Remote
and local continuation top-1 results must agree with full inference. Calibration
labels do not select policy parameters or measure held-out accuracy.

The report records every successful timing sample, helper compute durations,
health round trips, queue dispatch delay and event-loop timer lag. These are
application-path measurements, not independent radio latency or raw bandwidth.
The temporary 1 ms timer probe adds instrumentation overhead. A failed run is
invalid and retains partial evidence; it must not be merged into a successful
profile as if all intended requests completed. A longer observation timeout is
for measuring the tail, not a policy recovery timeout.

## Deterministic settings derivation

`python -m dart.freeze_settings --calibration REPORT --partitions
configs/frozen/imagenet-partitions-v1 --output-dir NEW_DIRECTORY` refuses an
existing directory and incomplete or mismatched calibration data. Its rules are:

* Choose the split with the smallest measured healthy end-to-end p95, using the
  same split for all six policies. Report separately whether it beats local p95.
* Use remote round-trip p95 for the fixed timeout and initial adaptive mean.
  Keep the existing adaptive constants alpha=0.2 and multiplier=4; deviation
  starts at zero. This is calibration-derived preregistration, not an outcome-
  optimized hyperparameter search.
* Use local suffix p95 as its execution estimate, adding only the p99-minus-p95
  excess as margin. Add measured dispatch p99 and timer-lag p99 separately to
  avoid counting suffix execution twice. These quantiles are empirical reserves,
  not hard worst-case guarantees or a calibrated joint failure probability.
* Set transport timeout to at least two seconds and twice the largest observed
  remote duration. Set health timeout to at least 500 ms and twice the largest
  observed probe duration. Poll no faster than 50 ms or five times health p99.
* Keep eight live requests and a 16 MiB activation limit. These are existing
  bounded-resource choices, not newly optimized parameters.

The core workload grid remains 25%, 60%, 90% of the conservative reference rate
`1000 / local_p95_ms`; this is not a measured saturation throughput. Deadlines
remain 1x and 1.5x local p95. Healthy, short-disconnection and long-disconnection
conditions use five paired seeds and all six policies: 540 trials per plan.
Arrival phase and outage position are seeded. Tuning uses seeds 1000-1004;
evaluation uses 10000-10004. Their traces are independent, while all policies
within a block share the same inputs, trace, and outage schedule.

Short outages last 0.25 deadline budgets; long outages last two budgets. These
are explicit TCP disconnections at the source proxy, not packet loss, controlled
bandwidth, `netem`, or a verified operational DDIL trace. Very short outages can
be missed by health polling; explicit failed transfers still trigger recovery.
Wi-Fi variability remains a measured property of this deployment.

## Running a frozen plan

Start the Mac helper on its Wi-Fi address, allowing only the current Orin address:

```sh
python -m dart helper --model resnet50 --device mps --host MAC_WIFI_IP --allow-peer ORIN_WIFI_IP --port 50051
```

Keep the Mac awake for the experiment. The helper has an IP allowlist, not
cryptographic authentication; use the trusted project LAN and stop it afterward.

On the Orin, supply the profile, plan, partition manifest, and matching settings:

```sh
python -m dart.experiment --settings FREEZE/evaluation-settings.json --plan FREEZE/evaluation-plan.json --profile FREEZE/profile.json --manifest configs/frozen/imagenet-partitions-v1/evaluation.json --dataset-root data/imagenet --host MAC_WIFI_IP --output-dir results/evaluation-01
```

Replace `FREEZE` with the versioned calibration directory. The runner rejects
checksums or purposes that disagree and disallows overriding frozen parameter
flags. Preload capacity covers the largest trial; every request in a frozen
trial receives a distinct image. Images can recur across paired policies and
separate trials. The evaluation pool is 35,000 images, not a claim that every
image is necessarily exercised by the planned sample. Preprocessing remains
outside timed arrivals. The score denominator includes every scheduled request.

The full corpus remains on the Mac. Calibration and tuning images have been
copied to the Orin. Copy the evaluation partition images before final execution;
no evaluation inference was needed to create the data freeze or timing profile.
For a pilot, use the tuning manifest and a separately checksummed tuning plan,
never the evaluation partition. One or two pilot blocks are integration checks,
not the five-run scientific evaluation. All six policies must finish before a
block is eligible for paired comparisons.

Recheck Wi-Fi power saving, power mode, software versions, helper identity, and
competing workloads before running. The user's Wi-Fi power-saving change was
temporary; it may need reapplication after reboot. No router reservation or
persistent privileged network change was made. Update runtime addresses when
DHCP changes; do not change an address during a run. A different device, power
mode, transport path, or runtime requires new calibration. Never substitute the
old synthetic profile silently.
