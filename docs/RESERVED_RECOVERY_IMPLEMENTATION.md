# Recovery with deadline reservations: local implementation checkpoint

V7 met the observed service criterion but used 6.61% more source execution than local-only. Its recovery triggers came entirely from pending pressure and local-mode draining. This opt-in correction separates routing new requests locally from immediately executing older cached continuations.

Enable `--recovery-dispatch reserved` with `--admission-scheduling per_request` and the existing early admission/local fallback configuration. The default `eager` retains v7 behavior for a future controlled comparison. The experiment runner forwards the new parameter; frozen settings include it and reject overrides. Historical plans, profiles, and results are unchanged and cannot validate the new source fingerprint.

## Behavior

Reserved mode suppresses only pending-pressure and local-mode-only recovery triggers. Entering local mode still routes new work through bounded full-local admission. It continues to reserve local completion time for every pending split and checks every affected deadline before admitting new work.

Fixed, adaptive, immediate, and DART retain their own policy timers. Transport failure still causes recovery. If dispatching a later ready job would jeopardize an older reservation, the worker starts the older continuation first. The existing idle-worker reservation check still advances recovery before forecast slack is exhausted, even without subsequent arrivals. Thus stalled remote work cannot be left indefinitely waiting for a distant timer.

The common treatment applies equally to recovering policies. Local-only and no-recovery remain unchanged. No new timer value, future-network knowledge, worker, queue expansion, or memory allowance is introduced. Reserved mode may keep requests pending longer and can still reject work when the forecast or hard resource cap is exceeded. Those rejections remain losses.

## Unchanged constraints

- Eight pending requests, eight real remote attempts, 16 MiB combined reserved/retained activations, and one serialized local worker at the research operating point.
- The same admission thresholds, hysteresis, empirical model budgets, overhead/guard semantics, and exactly-once result handling.
- Remote attempts retain their leases until they actually finish, including after local completion. Reservation/cancellation/error cleanup is preserved.
- No observed loss in either paired correct-before-deadline rate or timely completion versus local-only in every condition/seed. No held-out access or hardware run in this implementation step.

`pressure_reserve_slots` remains available for the eager comparison but does not trigger recovery in reserved mode. This changes the recovery policy, not the pending/remote/activation caps or early admission thresholds. Policy timers can still initiate work before the latest feasible deadline; the correction does not claim to eliminate all avoidable computation.

## Validation

All 112 local tests passed, including ten new tests. A deterministic workload comparison shows eager mode executes a continuation that reserved mode avoids when the remote result arrives in time; both requests finish before their deadlines. Additional tests cover pressure suppression, idle stalls, unsafe later full-local jobs, all four policy timers, true overload/rejection accounting, unchanged controls, transport errors, invalid configuration, cancellation, remote winners, prefix failure, and reservation-size mismatch. Existing v7 tests continue to pass with the default eager treatment.

These are functional tests, not a measured speedup or a hardware service gate. Fingerprints and the test log hash are in [the implementation record](../reports/reserved-recovery/implementation-status.json).

Before hardware measurement, revalidate and recalibrate the new source, then freeze a fresh tuning-only comparison of eager versus reserved dispatch with equal treatment across recovering baselines. Keep the every-pair service criterion and all resource limits. Preserve v7's positive service result and negative efficiency result; no held-out promotion is justified by these local tests.
