# Admission-aware fallback: historical v4 checkpoint

**Validity update:** Actual activation references could outlive the tracked leases in this version. V4 confirmation was stopped for that defect. See [the corrected v5 checkpoint](ADMISSION_V5_STATUS.md); retain the material below as method history, not validation of the corrected runtime.

Status: initial implementation, with local regression validation only. Hardware performance has not been measured for this version. The v3 results and freezes are unchanged, and held-out evaluation remains paused.

## Implemented shared behavior

Enable `--capacity-fallback local` in `dart.queued`, `dart.experiment`, or study case parameters. The default `reject` preserves the earlier capacity rule. The same fallback applies to immediate, fixed, adaptive, and deadline recovery. Local-only and no-recovery retain their original definitions.

1. At arrival, if remote leases already fill the remote limit but a logical request slot remains, submit full local inference when its estimated completion fits the deadline. This avoids computing a prefix that cannot be offloaded.
2. After a prefix, if remote leases have filled in the meantime, retain the activation and submit local continuation when its estimated completion fits the deadline and the activation byte cap permits retention.
3. Reject when logical request slots are full, the retained-activation budget is insufficient, or the local completion estimate does not fit. Log the distinct reason.

The admission estimate includes current FIFO queue work, the profiled full/suffix cost, dispatch overhead, and the guard. It does not use future arrivals or a hidden outage trace. Empirical costs are not hard real-time guarantees. The recovery policy's margin and prefix reserve still govern its ordinary recovery timer, rather than changing the common capacity admission rule.

Remote leases remain counted until the actual attempt ends, even after local completion. Pending limits and retained-activation limits are unchanged. The byte cap covers retained activations, not total process memory or transient model workspace. No network work is declared canceled merely because another path won.

## Auditable accounting

- Each local attempt identifies full primary inference, full capacity fallback, capacity continuation, or ordinary recovery continuation.
- Full capacity fallback contributes to source execution time but is not mislabeled as a cached continuation.
- Capacity decisions record the source-clock decision time, deadline, queue estimate, compute cost, overhead, guard, and feasibility result.
- Reports include peak and final outstanding remote requests, retained-activation peaks and cleanup, and late/losing attempts.
- The general experiment runner now forwards both capacity fallback and the existing DART prefix reserve. New settings freezes bind both parameters. Historical settings remain reproducible with their original implementation; they are not rewritten for this version.

## Validation and next work

The full local suite passed 61 regression checks, including nine new admission regressions. Tests exercise both fallback paths under all four recovering policies, retained remote leases, activation limits, infeasible admission, exactly-once completion, legacy rejection mode, and the unchanged no-recovery control. These are functional checks with a small test model, not Orin/Mac performance evidence.

A common pressure response is now implemented and regression-tested. With `--pressure-reserve-slots 1` and local capacity fallback enabled, a recovering policy expedites the oldest eligible continuation when logical pending reaches max-live minus one, provided its local budget fits. It starts no additional pressure-driven continuation while another local full/continuation job remains outstanding. Ordinary timers still run. No-recovery does not gain this behavior; the default reserve is zero. Peak pending and the pressure trigger reason are logged.

Next recalibrate the affected execution paths on the Orin/Mac, run a short paired tuning screen with identical admission rules and resource limits, and use fresh seeds for confirmation. Preserve an ablation with capacity fallback disabled so timing gains and admission gains remain distinguishable.

The user chose no planned service loss versus local-only inference, with source execution savings secondary. Any nonzero tolerance and the statistical decision rule must be specified before new comparison outcomes are inspected. Finite-sample observations of equal service are not proof of equivalence.

The user allocated a four-hour device window for this stage. The previous 100-trial confirmation took about 80 minutes. Do not consume the 35,000-image held-out partition during this engineering stage.

## User decisions and prospective v4 screen

The user selected no planned service loss and made a four-hour device window available on October 28, 2026. Correct-before-deadline service is primary; source execution savings are secondary. For the initial screen, a candidate must match or exceed paired local-only J and timely completion in both conditions before it is eligible for a longer confirmation. This is an observed-data gate, not a statistical noninferiority claim. Any loss is reported, not traded away for work savings. No nonzero margin is introduced after inspecting results.

Recalibration uses the calibration partition and the existing maximum-context-p99 rule, adding mixed full/prefix/continuation phases for the changed paths. The guard remains 1 ms intentional polling plus measured excess-loop-lag p99. The first tuning screen focuses on the known layer-2 bottleneck: 25 arrivals/s, 500 ms deadline, 10 s trials, healthy and 500 ms reply holds during [2,6) s, fresh seed 6300. Use the previously selected timers without a new timer search: fixed 120 ms, adaptive 60 ms, DART prefix reserve 2. Compare local-only and no-recovery, all four recovering policies with common fallback plus a one-slot pressure reserve, and fixed/DART ablations with fallback only and legacy rejection. This is 20 trials, randomized within paired conditions. Resource limits stay at eight and 16 MiB. Freeze the exact plan after calibration but before tuning results; do not overwrite v3.

## Second tuning stage: specified after the first screen

The first screen failed the no-loss gate: DART with one reserved pending slot rejected two of 250 stalled requests (one pending-limit rejection and one post-prefix local-budget rejection), while local and common fixed recovery completed all requests. Therefore no confirmation was started from that screen. Test earlier shared pressure reserves of two and three slots, keeping timers, byte limits, max-live, calibration, workload and fault semantics unchanged. Use fresh seed 6301, the same 10-second paired conditions, and all four recovering policies at both reserves plus local/no-recovery controls (20 trials). This is additional tuning, not confirmation. Select a reserve only if DART matches paired local J and timely completion in both conditions; choose lower mean source execution among eligible reserves and then apply the same selected reserve to all recovering policies in fresh-seed confirmation. Preserve both screens, including failures.

## Confirmation specification

The second screen selected reserve 3: DART completed all 250 requests in each condition and matched local J. Reserve 2 lost one stalled request and was ineligible. The selected reserve is shared by all recovering policies, including fixed and adaptive baselines. Run six policies (local, no-recovery, immediate, fixed, adaptive, DART), two conditions and five fresh seeds 6400–6404: 60 trials of 30 seconds each, 750 distinct tuning images per trial, and reply holds during [6,18) seconds. Keep all other settings fixed. Report all outcomes. If service losses recur, confirmation has not established the desired criterion; do not retune on these confirmation seeds or replace failed runs selectively. Source savings remain secondary and are compared to both local and fixed recovery with paired run intervals.

## Conditional stronger-baseline check

Before inspecting confirmation outcomes, specify an additional balanced timer screen if the first confirmation meets the no-loss criterion. The old fixed 120 ms and adaptive 60 ms settings were selected before admission changed, so they must not be presented as newly optimal. Give fixed and adaptive three candidates each (60/120/240 ms), and DART three prefix reserves (0/1/2), all with common pressure reserve 3, identical limits and the same measured costs. Include local, no-recovery and immediate controls. Use fresh tuning seed 6500, 10-second healthy/stall pairs: 24 trials. Apply the same service-first gate and mean-source-work tie-break within each policy. Any subsequent confirmation must use new seeds 6600-6604 and all results must be retained. If the first confirmation loses service, prioritize diagnosing that failure and do not claim the service target was met.
