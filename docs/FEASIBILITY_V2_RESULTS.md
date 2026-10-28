# Feasibility v2 results - 28 October 2026

The study found a source-work trade-off, not an established DART advantage. Keep
held-out evaluation paused until recovery timing and admission behavior are
validated under load. Do not describe the selected split as equivalent to local
performance or claim an offloading latency/energy improvement.

## What ran

- 24 feasibility trials: local plus three splits, 10/25/40 requests/s,
  150/500 ms deadlines, 10 seconds per trial, paired seed 3000.
- 24 timeout/stall trials: 12 variants in healthy and reply-hold conditions,
  layer 3, 10 requests/s, 250 ms deadline, 6 seconds, paired seed 4000.
- 10 confirmation trials: local versus layer-2 no-recovery, five fresh paired
  seeds 5000-5004, 25 requests/s, 500 ms deadline, 30 seconds per trial.
  This plan was committed as `ceb5314` before execution. Its 800-image input cap
  accommodates 750 requests; live admission remains capped at eight requests.

All 58 trials passed integrity checks: 14,940 submissions, matching inputs within
paired blocks, distinct images within each trial, verified report/input hashes,
zero source execution errors, zero activation bytes retained after cleanup, and
zero health-unavailable events. Images can repeat between trials and paired
seeds; 14,940 is not a unique-image count. All inputs belong to the frozen tuning
partition. **No images from the 35,000-image evaluation partition were used.**

The earlier preflight failure remains preserved and excluded from performance
scores; no workload ran in that failed attempt. The implementation had passed
49 regression tests before these device runs. No controller changes were made
between the accepted screen and confirmation trials.

## Longer confirmation qualifies the short-screen finding

The short screen suggested layer 2 at 25 requests/s and 500 ms as a candidate:
all requests completed with the same J and about 33% less source execution work.
The longer confirmation did not fully reproduce its completion performance.

| Metric, five pairs / 3,750 submissions per route | Local | Layer-2 split, no recovery |
|---|---:|---:|
| Correct before deadline, J | 80.24% | 79.28% |
| Completion before deadline | 100.00% | 98.75% |
| Rejected requests | 0 | 28 |
| Expired requests | 0 | 19 |
| Source execution ms per submission | 30.79 | 21.07 |
| Source execution ms per admitted request | 30.79 | 21.22 |

Mean paired source-work reduction was 31.58%; J fell by 0.96 percentage points.
One split run completed only 95.07% of its requests. Keep that run in the result;
there was no recorded health failure justifying exclusion. Healthy means no
injected fault, not guaranteed absence of Wi-Fi jitter. Health probes do not
establish that individual inference requests have acceptable tail latency.

The lower work includes the effect of rejecting 28 requests. Reporting work per
admitted request helps expose that effect, but does not establish equivalent
service. At eight live requests and 25 arrivals/s, sustained delays can exhaust
admission capacity before the 500 ms deadline. Investigate actual admission and
latency traces rather than simply raising the limit until the result improves.

Run-level bootstrap intervals are provided in the machine-readable summary:
J difference -2.373 to -0.027 percentage points; source-work reduction 30.86 to
32.26%. With only five same-session paired runs these are descriptive, not proof
of generalization or an equivalence test. Do not treat requests as independent
replicates. The observed work saving is conditional on this setup and workload.

![Fresh-seed confirmation](figures/confirmation-v2.png)

## Tuned fixed timeout is the stronger current recovery baseline

All healthy timeout-screen trials completed before deadline, with J = 86.67%.
The stall condition holds replies for 500 ms for arrivals in [1,4) seconds;
30 of 60 planned requests are affected. The helper computes the suffix first,
then delays its reply outside the GPU executor. Connections and health checks
remain live. This is an application-level response stall, not packet loss,
server GPU suspension, or a complete DDIL/network-outage model.

| Stall policy | J | Completion before deadline | Source ms/submission | Local continuations |
|---|---:|---:|---:|---:|
| Local | 86.67% | 100% | 38.08 | 0 |
| No recovery | 43.33% | 50% | 34.13 | 0 |
| Immediate | 86.67% | 100% | 43.69 | 60 |
| Fixed 20 ms | 86.67% | 100% | 41.79 | 60 |
| Fixed 60 ms | 86.67% | 100% | 42.37 | 52 |
| Fixed 120 ms | 86.67% | 100% | 38.57 | 30 |
| Adaptive initial 20 ms | 51.67% | 58.33% | 34.92 | 6 |
| Adaptive initial 60 ms | 53.33% | 60% | 35.41 | 7 |
| Adaptive initial 120 ms | 51.67% | 58.33% | 35.36 | 5 |
| DART margin 0.18 ms | 76.67% | 90% | 39.26 | 30 |
| DART margin 5 ms | 71.67% | 85% | 40.14 | 30 |
| DART margin 15 ms | 78.33% | 90% | 40.04 | 30 |

Fixed, adaptive and DART each received three candidates. Adaptive estimates
learn every observed successful response, including late replies after a local
winner. Under balanced healthy/stall mean J with work as secondary criterion,
120 ms is the strongest tested fixed candidate and 15 ms the strongest tested
DART candidate. These are one-seed tuning selections, not confirmed winners.
Fixed 120 met every deadline in both conditions; tested DART settings did not.
Do not claim DART superiority or run the held-out set to rescue this outcome.

![All timeout candidates](figures/timeout-stalls-v2.png)

## Timing evidence and the next implementation milestone

DART's stall trials had layer-3 prefix p95 execution of 39.47-40.56 ms, versus
28.44 ms in the frozen calibration. Actual queue waits exceeded their estimates;
the p95 underestimate was 8.27-13.04 ms across the three settings. The first local
continuation could also exceed the frozen 17.00 ms suffix budget. These
observations support a timing-budget problem; they do not isolate one cause.

Code inspection identifies two additional hypotheses to test: `LocalQueue`
marks dispatch before the worker actually begins execution, and a newly arriving
prefix can increase the queue after a previous latest-start decision. Accounting
for the current queue alone does not reserve capacity against future arrivals.
A larger arbitrary margin is not a substitute for validating these mechanisms.

1. Instrument worker start separately from dispatch; record trigger delay,
   queue prediction error, prefix/suffix execution and admission occupancy.
2. Use the calibration partition for timing profiles at the actual offered load,
   including the first continuation after inactivity and relevant queue states.
   Version this separately; preserve v1 and all v2 outcomes.
3. Correct queue-progress accounting and evaluate an explicit conservative
   recovery budget or scheduling reservation. Add targeted regressions for
   dispatch delay and new prefix arrivals around the recovery trigger.
4. Re-run fair, equally budgeted tuning comparisons against fixed 120 and the
   other controls. Keep J primary and work secondary; report rejections,
   expirations and all candidates. Test recovery at the selected layer-2 region
   rather than transferring layer-3 stall results without measurement.
5. Confirm the revised configuration with fresh paired seeds and longer runs.
   Freeze a final protocol only after the completion/work trade-off is acceptable
   and explicitly justified. If fixed timeout remains best, report that result;
   a boundary/negative result is preferable to an unsupported novelty claim.
6. Only then run the untouched evaluation partition. Add physical/network outage
   mechanisms separately if making DDIL or reconnection-generalization claims.

## Measurement scope and reproducibility

Orin Nano Super remained in 25 W mode with dynamic clocks; source Wi-Fi power
saving was off and its NetworkManager profile reported `disable` after the runs.
Mac M4 Pro used MPS. Temperature/clock sampling covered only part of the first
screen, not every trial. The helper persisted between trials; initial split
screen calls can include cold helper effects. Confirmation used an already
running helper. No energy measurement was performed.

Source work means measured host-return execution durations, including late or
losing executed work. It is not pure GPU busy time, system-wide compute cost or
energy. Splitting adds helper work and activation traffic. Across offered rates,
image counts differ: compare paired routes within a condition rather than
attributing every change in J across rates to load.

![Exploratory feasibility screen](figures/feasibility-v2.png)

Portable numeric evidence is in [reports/feasibility-v2](../reports/feasibility-v2/):
all 58 trial summaries, audit, paired confirmation intervals and timing details.
Raw request-level evidence and downloaded archives remain in the ignored local
`results/feasibility-v2-evidence/` directory, with originals on the Jetson.
The runtime changes were committed before execution in `239b761`; confirmation
plan commit `ceb5314` changed no runtime source. Input plans and their source,
profile and tuning-manifest fingerprints remain under `configs/studies/feasibility-v2/`.

To regenerate from the archived raw evidence, run from the repository root:

```sh
python scripts/analyze_feasibility.py
python scripts/summarize_confirmation.py
python scripts/diagnose_recovery.py
python -m pip install -r scripts/requirements-analysis.txt
python scripts/plot_feasibility.py
```

The analysis environment used Python 3.12 and Matplotlib 3.10.7. Plots do not
modify measurements, device runtimes, source profiles or dataset partitions.
