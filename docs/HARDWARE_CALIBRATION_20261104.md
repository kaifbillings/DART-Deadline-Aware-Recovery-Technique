# Per-request scheduler: hardware calibration and functional validation

On November 4, 2026, both devices were synchronized to `b172e9b`, with matching controller fingerprint `354ae355fa4f90540ec0f7cc7c7ce5034a8cbeeb42b241018a4bc526233fc84c`. The Orin remained in 25 W mode 1 with Wi-Fi power saving off. ResNet-50 FP32 weights matched on Orin CUDA and Mac MPS. No held-out images were accessed.

## Completed checks

- Loaded source calibration: 200 distinct images from the frozen calibration partition; 16 prescribed phases covering full inference, prefixes, mixed work, capacity mixtures, and dormant continuations. Budgets remain the maximum context p99.
- Cross-device logit validation: three layer-2 comparisons passed the existing numerical tolerances.
- Network validation: 200 calibration-image predictions at each of layer 2 and layer 3, with zero disagreements against source full inference. Measurements were sequential healthy Wi-Fi round trips, not loaded-network guarantees.
- Controller checks: two rounds of twelve synthetic runs, covering six policies in healthy and 500 ms reply-hold conditions. Each run submitted 50 requests at 25/s with 500 ms deadlines. All 1,200 submissions remain recorded. Predictions, source errors, resource bounds, and cleanup were checked; labels and scientific accuracy were not evaluated.

| Measured quantity | Milliseconds |
|---|---:|
| Full-local execution budget | 50.994 |
| Layer-2 prefix budget | 28.618 |
| Layer-2 cached continuation budget | 34.889 |
| Loaded executor dispatch p99 | 0.426 |
| Controller overhead allowance after calibration | 6.924 |
| Guard: polling interval plus loaded loop-lag p99 | 1.443 |
| Layer-2 sequential split round trip p50 / p95 / p99 | 135.816 / 166.510 / 226.373 |
| Layer-3 sequential split round trip p50 / p95 / p99 | 101.088 / 115.798 / 127.745 |

The first controller run exposed admission and scheduling tails beyond the queue-only allowance. Both its results and the original profile are preserved. A separate controller profile adds the loaded executor-dispatch p99, the maximum admission-decision context p99, and the maximum final scheduling-decision-to-dispatch context p99. The resulting 6.924 ms allowance was fixed before the second round. No model budget, resource limit, timer choice, admission threshold, or success criterion was relaxed. This empirical sum is conservative accounting of measured components, not a bound on every event-loop delay.

Use `configs/frozen/orin-per-request-20261104/profile-controller.json` for the next prospective plan, with its explicit `controller_overhead_ms` as `overhead_ms`. Preserve `local_dispatch` as the actual measured executor statistic; do not mistake it for the new combined allowance. `profile.json` retains the original source-only calibration. Previous v5/v6 evidence remains unchanged.

## Functional outcomes and limits

With the combined allowance, local-only, immediate, fixed, adaptive, and DART each completed 50/50 requests by deadline in both short conditions. No-recovery completed 26/50 healthy and 23/50 stalled requests; its rejected and expired requests remain counted. These are short synthetic checks, with `J` unavailable, and are not a paired service-preservation result or evidence of an accuracy benefit.

Across the checks, peaks stayed within eight pending requests, eight actual remote attempts, and 16 MiB combined retained/reserved activations, with one serialized local worker. Every run drained retained/reserved activations and remote attempts to zero. The cap excludes model workspace and allocator caching. The Mac helper and its temporary keep-awake process were verified stopped after validation.

The next step is a new, source/profile-bound, longer paired tuning screen with fresh seeds and identical scheduling safeguards for all recovering baselines. Keep the no-observed-loss criterion in both correct-before-deadline rate and timely completion against local-only in every condition/seed. Short checks cannot qualify the controller for confirmation or held-out evaluation. Runtime overhead and network tails still require independent-session validation.

Compact evidence and raw-archive fingerprints are in [the hardware session record](../reports/per-request-scheduling/hardware-20261104/session.json). Raw archives remain under `results/per-request-20261104-evidence` and `results/per-request-20261104-recheck-evidence`, and on the Jetson. Runtime warnings and environment versions are retained in the raw logs.
