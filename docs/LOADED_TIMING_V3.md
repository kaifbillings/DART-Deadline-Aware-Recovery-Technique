# Loaded timing and recovery validation v3

Prospective protocol, 28 October 2026. Preserve all v1/v2 artifacts and the
35,000-image evaluation partition. This revision fixes dispatch-vs-execution
accounting and records admission occupancy/rejection reasons and trigger delay.
It does not change admission limits, model, hardware power mode or FIFO order.

Source calibration uses 200 frozen calibration images (seed 6000), fixed 10/25
requests/s, full/prefix/mixed phases, and twenty one-second dormant continuations
per split. Mixed phases continue half of prefixes after 180/360 ms respectively.
Layer 2 and layer 3 budgets are the maximum measured context p99 for each path;
this is an explicit empirical envelope, not a pooled percentile or guarantee.
Local dispatch p99 sets overhead. Guard is the 1 ms intentional polling
interval plus loop-lag p99. No tuning labels choose
these costs. Calibration source and data hashes are saved with the report.

After calibration, use the same measured budgets for every policy. Test healthy
and 500 ms application reply-hold conditions: layer 3 at 10/s, deadline 250 ms;
layer 2 at 25/s, deadline 500 ms. Ten seconds per tuning trial, seed 6100, holds
for planned arrivals [2,6). Randomize variant order within each paired condition.
Controls: local, no recovery, immediate. Equal three-candidate budgets:
fixed 60/120/240 ms; adaptive initial 60/120/240 ms; DART prefix-work reserves
0/1/2 with zero additional arbitrary margin. The reserve adds measured prefix
cost to DART's recovery budget; it neither predicts future trace entries nor
reserves execution capacity. Bursts larger than that budget can still defeat it.
Keep the maximum live count eight and the activation budget 16 MiB.

Rank candidates by balanced healthy/stall mean J first and mean source execution
work second, separately for each operating region. Preserve every outcome.
Confirm selected fixed/adaptive/DART candidates plus local and no recovery with
fresh seeds 6200-6204, 30 seconds per case, with healthy and hold conditions.
Confirmation holds apply to arrivals in [6,18) seconds, preserving the screen's
40% affected window. Use paired run-level comparisons and report rejected/expired requests. Candidate
selection and all confirmation remain tuning-only. If the screen exposes a
correctness or measurement defect, stop and version a repair; do not silently
retune mid-study or promote an unfavorable result to held-out evaluation.

Readiness: verified helper identity, persistent Wi-Fi power saving off, 25 W
Orin mode, source and input hashes. A failed readiness check is infrastructure
failure, not a zero performance score. A surviving helper probe does not imply
inference tail latency is acceptable. Record helper holds explicitly; this does
not replace physical disconnect/reconnection or packet-level DDIL experiments.

The initial screen plan omitted the known 1 ms polling interval from its guard.
It was stopped during the healthy layer-3 block, before stall-policy results
were inspected. Preserve its partial records under `results/loaded-v3-screen`;
they are not the final screen. The corrected prospective plan is
`screen-poll-guard.json`, with a new output directory `results/loaded-v3-screen-r2`.
No model cost or candidate was changed in this correction.
