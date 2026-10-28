# Loaded recovery validation v3

This study separates controller timing, admission losses, and source execution work. All measurements use the calibration or tuning partitions; the 35,000-image evaluation partition remains untouched.

## Implementation and calibration

- Queue progress now starts at actual worker execution, not executor dispatch. Dispatched jobs retain ownership until execution finishes.
- Records include dispatch delay, trigger lateness, queue-estimate error, admission occupancy, and rejection reasons.
- DART can budget zero, one, or two additional measured prefix costs without reading future arrival trace entries. This is a conservative budget, not a scheduling reservation or hard deadline guarantee.
- The guard includes the intentional 1 ms polling interval plus measured event-loop lag p99. The earlier partial screen omitted that interval; its records are preserved separately and excluded from this corrected screen.
- The complete 51-test regression suite passed. An additional profile-format regression passed alongside the existing six freeze tests. Both split paths passed five pre-run Orin-to-Mac correctness checks.

Calibration used 200 distinct calibration images, fixed 10/25 requests per second, full/prefix/mixed execution, and twenty dormant continuation samples per split. Budgets are the maximum context p99, not pooled p99 or worst-case bounds. Calibration includes local source load; it does not reproduce every possible network/CPU contention state.

| Budget | Layer 2 | Layer 3 |
|---|---:|---:|
| Prefix ms | 26.884 | 41.446 |
| Continuation ms | 34.196 | 16.900 |

Full inference budget: 48.357 ms. Dispatch allowance: 0.365 ms. Polling plus lag guard: 1.461 ms.

With all times in seconds, the DART trigger is `max(offload, deadline - estimated_queue - suffix_budget - dispatch_allowance - polling_guard - reserve * prefix_budget)`. Additional arbitrary margin is zero in this study.

## Corrected screen

All 48 trials / 8,400 submissions passed the input, checksum, source-error and activation-cleanup audit. There were no health-unavailable events. Completed predictions agreed with paired local predictions. The partial superseded screen is not included in these totals.

Each policy received three candidates: fixed and adaptive initial timeouts 60/120/240 ms, or DART reserves 0/1/2 prefixes. Selection used balanced healthy/stall mean J first and source work second, independently per region. This is one-seed tuning selection, not proof of the globally best timeout.

| Region | Selected fixed | Selected adaptive initial | Selected DART reserve (prefix costs) |
|---|---:|---:|---:|
| layer3 | 120 ms | 120 ms | 1 |
| layer2 | 120 ms | 60 ms | 2 |

At layer 3 (10/s, 250 ms), selected DART and fixed timeout both met every deadline in the screen. At layer 2 (25/s, 500 ms), their stall completion was 79.6% and 80%, respectively. Lower DART source work did not establish equivalent service. The longer confirmation tests these selected candidates with fresh inputs.

![All screened candidates](figures/loaded-v3/screen.png)

## Fresh-seed confirmation

All 100 trials / 52,500 submissions passed the audit. Five paired seeds were run for each condition, 30 seconds per trial. These are tuning confirmation runs, not held-out evaluation. Images repeat across paired policies and seeds; submission counts are not unique-image counts.

| Region / condition | Policy | J | Timely completion | Source ms/submission | Rejected | Expired |
|---|---|---:|---:|---:|---:|---:|
| layer3 / healthy | local | 81.13% | 100.00% | 38.04 | 0 | 0 |
| layer3 / healthy | no_recovery | 81.13% | 100.00% | 33.61 | 0 | 0 |
| layer3 / healthy | fixed | 81.13% | 100.00% | 33.57 | 0 | 0 |
| layer3 / healthy | adaptive | 81.13% | 100.00% | 33.76 | 0 | 0 |
| layer3 / healthy | DART | 81.13% | 100.00% | 33.75 | 0 | 0 |
| layer3 / response_stall | local | 81.13% | 100.00% | 37.90 | 0 | 0 |
| layer3 / response_stall | no_recovery | 48.60% | 60.00% | 33.96 | 0 | 600 |
| layer3 / response_stall | fixed | 81.13% | 100.00% | 37.43 | 0 | 0 |
| layer3 / response_stall | adaptive | 50.07% | 61.80% | 34.28 | 0 | 573 |
| layer3 / response_stall | DART | 81.13% | 100.00% | 37.60 | 0 | 0 |
| layer2 / healthy | local | 80.64% | 100.00% | 30.70 | 0 | 0 |
| layer2 / healthy | no_recovery | 79.17% | 98.24% | 21.05 | 46 | 20 |
| layer2 / healthy | fixed | 80.37% | 99.65% | 31.83 | 13 | 0 |
| layer2 / healthy | adaptive | 80.05% | 99.23% | 21.73 | 24 | 5 |
| layer2 / healthy | DART | 80.24% | 99.57% | 21.30 | 16 | 0 |
| layer2 / response_stall | local | 80.64% | 100.00% | 30.71 | 0 | 0 |
| layer2 / response_stall | no_recovery | 47.73% | 59.39% | 19.92 | 778 | 745 |
| layer2 / response_stall | fixed | 64.29% | 79.60% | 30.90 | 765 | 0 |
| layer2 / response_stall | adaptive | 48.77% | 60.75% | 21.23 | 758 | 714 |
| layer2 / response_stall | DART | 64.32% | 79.73% | 24.42 | 760 | 0 |

| DART minus selected fixed | Mean J difference, percentage points [95% interval] | Source ms difference [95% interval] |
|---|---:|---:|
| layer3 / healthy | 0.000 [0.000, 0.000] | 0.180 [-0.381, 0.655] |
| layer3 / response_stall | 0.000 [0.000, 0.000] | 0.168 [-0.426, 0.622] |
| layer2 / healthy | -0.133 [-0.960, 0.533] | -10.527 [-11.245, -9.698] |
| layer2 / response_stall | 0.027 [-0.160, 0.240] | -6.480 [-7.036, -5.853] |

The source-work reduction versus selected fixed timeout is 33.07% in healthy layer-2 trials and 20.97% during layer-2 stalls. Healthy local continuations fell from 1,767 to 14; stall continuations fell from 1,924 to 755. Hindsight timely-remote continuations were 1,757 versus 10 when healthy and 1,174 versus zero during stalls. These hindsight counts are descriptive, not information available to the controller.

Layer-2 prefix execution time per submission was higher for DART despite fewer executed prefixes: 21.20 versus 20.21 ms when healthy, and 19.87 versus 18.99 ms during stalls. The net work reduction therefore primarily reflects less continuation execution, rather than only work avoided by rejecting requests. Clock/cache/queue effects mean execution duration is not an operation count.

During stalls, fixed timeout rejected 765 requests after prefix execution. DART rejected 760: 80 at the pending-request limit and 680 after prefix execution at the remote limit. All other selected DART/fixed requests completed before deadline; neither selected policy had an expired request in confirmation.

Intervals resample paired runs, not individual requests. Only five same-session pairs support each contrast; the intervals are descriptive and do not establish equivalence or generalization.

Health-unavailable events: 0. Prediction disagreements among shared completed requests versus local: 0.

![Confirmation means](figures/loaded-v3/confirmation.png)

![Paired differences](figures/loaded-v3/paired-differences.png)

## Decision and next milestone

The timing milestone is complete: selected DART had zero expired requests in these confirmation conditions; its service losses were rejections. Layer 3 shows no demonstrated advantage over the selected fixed timeout. Layer 2 shows substantially lower measured source execution with small observed J differences, but five paired runs do not establish equivalent service. Local-only still completed every request; collaboration does not outperform it on completion.

Do not start held-out evaluation yet. The next engineering target is common admission and local fallback under remote-capacity pressure: distinguish logical pending requests from outstanding remote leases, avoid discarding a computed prefix when local continuation is feasible, and test an explicit pressure response before the pending limit is exhausted. Apply the same admission rules to all recovering baselines, keep limits bounded, and retain leases until outstanding work really ends. Preserve v3 unchanged as the reference.

Prespecify acceptable service loss before further comparisons, then recalibrate if the execution path changes, repeat fair tuning and fresh-seed confirmation, and only afterward freeze the final evaluation. A boundary/negative result remains valid if the stronger baseline still wins. Physical disconnect/reconnection and packet-level DDIL validation remain separate work.

## Interpretation limits and evidence

The helper holds replies for 500 ms after computing, without suspending GPU execution or closing sockets. Screen holds apply to planned arrivals in [2,6) seconds; confirmation uses [6,18). These are silent application response stalls, not a general physical DDIL or packet-loss model.

The eight-live-request and 16 MiB limits are unchanged. Remote attempts retain their leases until they actually finish, even after a local winner. A recovery timer can therefore complete an admitted request without freeing remote capacity. Inspect pending-limit versus remote-limit rejections and prefix work executed before rejection; do not attribute every work difference to reduced speculative continuation.

Recorded trigger lateness is the difference from the latest recomputed trigger; it can include a queue-induced change in that trigger, not just scheduling delay. The helper persisted between trials; there was no per-trial helper reset. Compare routes within each paired condition because the regions use different image counts.

Source work is host-return execution duration, including late and losing work. It is not energy, pure GPU busy time, system-wide compute cost, or demonstrated spare capacity for another application. Orin remains at 25 W with dynamic clocks, and Mac uses MPS. Read-only temperature/clock telemetry spans each corrected study invocation.

Full candidate tables, paired contrasts, prediction comparisons and queue diagnostics are under [reports/loaded-v3](../reports/loaded-v3/). Raw evidence is retained locally under `results/loaded-v3-evidence/` and on the Jetson. Plans and fingerprints are under `configs/studies/loaded-v3/`; the measured profile is `configs/frozen/orin-loaded-v3/profile.json`. The prospective method is [LOADED_TIMING_V3.md](LOADED_TIMING_V3.md).

Reproduce tables with `scripts/analyze_loaded_study.py`, work aggregates and archive/telemetry summaries with `scripts/summarize_loaded_evidence.py`, plots with `scripts/plot_loaded_study.py`, and this report with `scripts/write_loaded_report.py`. No dataset image is included in the public report artifacts.
