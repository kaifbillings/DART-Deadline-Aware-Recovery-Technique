# Orin/Mac Wi-Fi calibration freeze — 2026-10-28

The data freeze and timing freeze are complete. No held-out evaluation inference
was run. Configuration: `configs/frozen/orin-mac-wifi-v1/`; protocol and commands:
[FROZEN_PROTOCOL.md](FROZEN_PROTOCOL.md).

## Measured result

One complete run used 1,000 calibration images, one per ImageNet class, after a
60-second local warm-up and warm-up of every split on both devices. It took
789.6 seconds, with 1,000 full local inferences, 3,000 remote split inferences,
and 3,000 local continuations. Every remote/local continuation top-1 matched the
full reference. This checks equivalence on calibration inputs, not accuracy on
the held-out set. Runtime: ResNet-50 V2, FP32, batch one, Orin CUDA source and
Mac MPS helper, direct Wi-Fi, source loopback disconnect proxy.

| Path | Median, ms | p95, ms | p99, ms |
|---|---:|---:|---:|
| Full local inference | 34.54 | 46.02 | 49.57 |
| Split after layer 1, end to end | 198.61 | 333.10 | 1,392.05 |
| Split after layer 2, end to end | 142.72 | 224.77 | 1,007.04 |
| Split after layer 3, end to end | 107.76 | 144.99 | 568.75 |

Layer 3 is selected by the preregistered lowest-split-p95 rule. **It is still
about 3.15 times local p95.** The measured configuration does not support a
healthy-network offloading speedup claim. It remains usable as a constrained,
negative deployment condition for studying recovery behavior. Do not interpret
beating a timeout baseline here as evidence that offloading beats local-only.

The first attempt stopped on a three-second transfer timeout. The complete
repeat used a 30-second observation window to measure slow successful transfers,
including a 14.44-second layer-1 round trip and 4.50-second layer-3 round trip.
This is not a stationary low-latency link: layer-3 p95 across five chronological
200-image blocks was 142.04, 137.59, 135.43, 121.69, and 278.99 ms. The frozen
whole-run p95 is an empirical reference, not a future latency guarantee.

## Frozen controller and transport values

| Setting | Value |
|---|---:|
| Shared split | layer3 |
| Local full / prefix / continuation p95 | 46.0185 / 28.4386 / 17.0034 ms |
| Fixed recovery timeout; adaptive initial mean | 116.13 ms |
| Additional suffix variability margin | 0.18 ms |
| Dispatch overhead reserve | 0.56 ms |
| Timer guard | 1.07 ms |
| Transport timeout | 8.99124 s |
| Health probe interval | 0.25201 s |
| Health probe timeout | 2.18908 s |
| Live-request / retained-activation limits | 8 / 16 MiB |
| Maximum preloaded images per trial | 588 |
| Hard process timeout | 180 s |

Adaptive alpha=0.2 and multiplier=4 remain existing constants; initial deviation
is zero. Parameters were derived from calibration quantiles before the pilot,
not selected by maximizing pilot J. The separate tuning partition remains
available for a declared future search; any parameter change requires a new
versioned settings file and must precede evaluation.

Core deadlines remain 46.02 and 69.03 ms. Offered loads are approximately 5.43,
13.04, and 19.56 requests/s, based on a conservative 21.73 requests/s local
reference. Since even the median split latency exceeds both deadlines, waiting
for the helper has little opportunity to succeed in this grid. The fixed
116.13 ms baseline also cannot time out before these deadlines absent an explicit
transport failure. This is an operating-point limitation, not a demonstrated
advantage of the proposed controller. Before claiming a general recovery benefit,
include a justified feasible collaborative operating point or explicitly frame
this as an unfavorable deployment result. Do not alter the held-out grid after
looking at its scores.

The inherited short/long outages last approximately 11.5–17.3 ms and 92–138 ms,
respectively, with three outages per 30-second trial. Some outages are shorter
than health polling and may affect few arrivals. These are TCP resets/refusals,
not a calibrated packet-loss or bandwidth model. The 540-run evaluation plan
is frozen and unexecuted; power and external-validity arguments still belong in
the scientific analysis.

## Hardware and validation evidence

The Orin stayed in its existing 25 W mode, with Wi-Fi power saving off. Ninety-four
read-only thermal/clock samples from the latter part of calibration showed a
maximum GPU/junction temperature of 46.656 C and GPU frequencies from 306 to
918 MHz. Clocks were not locked. These observations do not prove absence of all
throttling, and the profile is not portable to another power or clock mode.
Helper and deployment provenance is saved in `deployment.json`.

All 44 regression tests passed. A reproduced bookkeeping defect was fixed:
synchronous Git/environment collection could block the loopback proxy and create
a false final health failure. Environment collection now runs off the event loop
before timed arrivals; the regression test deliberately delays it.

The frozen settings passed 12 real two-device pilot trials: two complete
six-policy blocks, healthy and interrupted, using 468 tuning-only submissions.
All reports passed checksum/accounting checks, all retained activations were
released, images were distinct within each trial and identical across paired
policies, and no evaluation image was used. Healthy trials had no false
unavailability events. Interrupted trials logged all six scheduled proxy
transitions; polling did not observe every brief outage, as expected. Resuming
changed neither the progress-index hash nor completed trials. This is functional
validation, not five independent repetitions or a paper-quality J comparison.

Local raw evidence: `results/calibration-20261028/`, including the complete
calibration, partial-run failure note, telemetry, helper manifest, archived pilot,
and `pilot-audit.json`. Portable summaries and evidence hashes are committed with
the frozen configuration. Dataset images and raw machine addresses are not in Git.
The initial failed attempt had no raw partial-sample file; its last progress
message showed 100 images, and its exact completed count is unknown.
