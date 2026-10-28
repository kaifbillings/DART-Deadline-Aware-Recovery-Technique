# Next engineering target: admission before saturation

Update: the [earlier admission prototype](EARLY_ADMISSION_IMPLEMENTATION.md) reached [v6 hardware validation](ADMISSION_V6_RESULTS.md), which failed the no-loss gate. The [per-request correction](PER_REQUEST_SCHEDULING.md) now implements individual deadline forecasts, matching dispatch order, and local-mode recovery draining. It is at a code-and-local-test checkpoint; its hardware validation has not started. The sequence below records the original approach. Preserve all resource limits and service criteria; do not reinterpret rejected requests as successful protection.

## Decision from v5

The completed, audited confirmation is a valid negative result for the user's no-planned-service-loss objective. DART rejected 45 of 7,500 submissions across its ten trials; local-only rejected or expired none. Keep v5 immutable and the 35,000-image evaluation partition untouched. Do not relax the criterion or replace unfavorable confirmation trials.

The immediate engineering issue is admission under accumulated work, not another timer-only search. Shared v5 fallback starts when remote capacity is already full; pressure response can still leave all eight pending slots occupied. Admission also encounters insufficient forecast local time or retained-activation capacity after a prefix has already run. The existing logs establish these decisions, not that a particular proposed fix will eliminate them.

## Implementation sequence

1. Add a common pre-prefix admission decision that observes pending requests, outstanding remote leases, retained bytes, reserved future activation space, and queued local work. Record its complete inputs, decision, and timestamp. Reserve capacity atomically so a later prefix completion cannot invalidate an earlier resource promise.
2. Evaluate a bounded local-mode transition before saturation. New requests use full local inference while previously admitted splits drain. Existing requests keep their deadlines, IDs and duplicate suppression. Account for the extra work of simultaneous prefixes, continuations and full-local jobs; do not assume switching to local is free.
3. Add hysteresis for resuming split inference, based on observable resource/health state. Do not expose the future fault schedule to the controller. Specify thresholds prospectively as a small, equal-budget tuning search rather than fitting the v5 failures individually.
4. Keep remote leases until attempts really end and keep the same eight-pending, eight-remote and 16 MiB retained-activation limits. No queue expansion, hidden extra worker, or unlimited local fallback. Define an explicit failure result when the empirical completion budget cannot be met.
5. Apply the admission wrapper to fixed, adaptive and DART alike. Maintain local-only, no-recovery and immediate controls. Recalibrate changed source code and bind the new source/profile/plan hashes before hardware measurements.

## Required checks

- Transition tests: bursts, near-full pending capacity, remote completion during prefix execution, remote leases outliving local winners, activation reservation exhaustion, and stall recovery.
- Lifetime tests: success, cancellation and exceptions release reservations and tensors; late remote results cannot double-release or overwrite a winner.
- Accounting: every submission has one outcome; all losing work is counted; local fallback is distinguished from cached continuation; bounds hold during transitions and after drain.
- Functional hardware check before performance runs: identical preprocessing/weights and predictions on Orin CUDA versus Mac MPS, with current addresses, power mode and Wi-Fi settings recorded.

## New prospective evaluation

Use a new study version, fresh tuning seeds and a frozen selection rule. Start with longer healthy and injected-stall trials so a short screen is not the only qualification evidence. Evaluate stalled intervals and transitions separately, as well as the whole run. Select service-preserving candidates first and source execution savings second, retaining nonqualifying comparisons explicitly.

Confirm selected settings on fresh seeds without retuning or replacing valid failures. Require no observed reduction in both paired correct-before-deadline rate and timely completion versus local-only in every condition/seed. Report uncertainty and admit that finite no-loss observations cannot prove a hard guarantee. Only then test independent sessions, actual disconnect/reconnect behavior, and the supported rate/deadline range before a final held-out freeze.

If split inference cannot meet the objective at this operating point, keep local-only as the supported operating mode and report the boundary of useful offloading. A negative boundary result is preferable to claiming a no-loss benefit the evidence does not support.

## Session handoff

V5 measurement finished at approximately 12:44 p.m. Eastern on October 28, 2026, inside the user's four-hour window ending 1:16 p.m. The Mac helper and its experiment keep-awake child were stopped afterward. The next admission strategy subsequently completed the failed v6 screen. The per-request correction is now at a code-and-local-test checkpoint; its hardware validation is pending. Confirm device availability before another long hardware campaign outside that window.

Reproduction and evidence: [v5 results](ADMISSION_V5_RESULTS.md), [diagnostic records](../reports/admission-v5/confirmation/failure-diagnostics.json), and [original prospective method](ADMISSION_V5.md).
