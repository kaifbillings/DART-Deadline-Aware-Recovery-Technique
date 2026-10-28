# Per-request deadline scheduling: code and local-test checkpoint

This correction follows the valid negative [v6 screen](ADMISSION_V6_RESULTS.md). V6 charged all outstanding recovery debt and the new request against the earliest pending deadline. It could reject later work even when completing older recovery first would let both requests finish on time. Deferred recoveries could also remain idle after admission entered local mode.

The correction checks each completion against its own deadline and makes the single local worker follow that schedule. All 102 local tests passed, including 24 new scheduling tests. This is not evidence that the hardware no-loss gate now passes. No device deployment, calibration, hardware experiment, or held-out image access was performed for this correction.

## Scheduling contract

The forecast includes the active operation's empirical remaining cost, queued prefixes/full-local work/continuations, and one future suffix for each pending split without a local continuation already scheduled. It does not double-count active or queued continuations. Prefix precedes suffix for the same request. Active execution cannot be preempted. An active losing attempt still blocks the worker after its request becomes terminal, but no longer owns a service deadline.

Waiting work follows earliest absolute deadline order with deterministic ties. Each operation carries the existing configured overhead and guard allowances. Full-local and prefix-plus-suffix admission alternatives are checked separately against every affected request deadline. Resource admission, hysteresis thresholds, activation reservations, and rejection accounting remain in force.

The worker follows the same ordering. If the earliest obligation is deferred recovery, a later ready job may run first only when a new forecast shows that every reserved deadline still fits. Otherwise recovery is queued immediately. Entering local mode also queues admitted recoveries for draining. Even with no new arrivals or ready jobs, the controller advances recovery when remaining forecast slack reaches overhead plus guard and one 1 ms polling interval. Existing policy/pressure timers may trigger sooner.

Fixed, adaptive, immediate, and DART therefore share a scheduling safeguard. Timer-only labels must not imply that this safeguard is absent. Local-only and no-recovery retain their original worker behavior. Scheduling reads current state, never future arrivals, faults, or remote completion times.

Example: at time 0.10, an older request needs 0.05 seconds and is due at 0.20; a new full-local request needs 0.35 seconds and is due at 0.60. The corrected order completes them at 0.15 and 0.50 before allowances. Charging both to 0.20 incorrectly rejects the new request. A forecast that actually misses either deadline is still refused; rejections remain service losses.

## Configuration and audit records

Enable `--admission-scheduling per_request` alongside a positive `--early-admission-reserve-slots` and `--capacity-fallback local`. The default `aggregate` retains the v6 algorithm for explicit comparison. The new flag is forwarded by the experiment runner and included in frozen parameters/source hashing. Old frozen settings cannot validate this source; historical artifacts remain unchanged.

Admission logs contain both candidate schedules, completion forecasts, per-request slack, and the first violated deadline. The old aggregate budget is explicitly marked diagnostic-only. Dispatch logs identify the selected operation and whether it was earliest-deadline work or fit ahead of reserved recovery. Recovery reasons distinguish policy timing, pressure, local-mode draining, and deadline reservation.

Progress starts at actual executor execution, not dispatch. As before, remaining empirical cost clips at zero after an overrun; this condition is now recorded. Execution variability, overruns, event-loop delay, and network variability mean forecasts are not hard real-time guarantees. Recalibration must measure additional scheduling overhead. Forecasting examines bounded live state rather than accumulated trial history.

## Unchanged requirements

- Eight pending requests, eight actual remote attempts, 16 MiB combined reserved/retained activations, and one serialized local worker at the research operating point. This activation cap does not cover model workspace or allocator caching.
- Remote leases remain until attempts really finish, including after a local winner. Cancellation releases only the cancelled attempt's lease. Prefix failure, size mismatch, cancellation, and shutdown drain reservations.
- No observed reduction in both paired correct-before-deadline rate and timely completion versus local-only in every confirmation condition/seed. Every rejection, submission, and losing computation remains accounted for.
- The 35,000-image held-out evaluation partition remains untouched. V5 and v6 failures remain valid historical evidence.

## Validation and next step

New tests cover per-request feasibility, true overload, precedence, active blocking, executor delay, safe/unsafe dispatch ahead of recovery, idle recovery enforcement, mode-transition draining, shared policy treatment, unchanged controls, remote wins and queued cancellation, prefix errors/size mismatch, and cancellation while reservations or remote leases remain live. Existing tests are retained. A cancellation test initially relied on wall-clock ordering; explicit synchronization now ensures it tests the intended queued-cancellation race. No resource limit or service criterion was relaxed. See [the implementation status](../reports/per-request-scheduling/implementation-status.json) for fingerprints.

Before another hardware run, synchronize this exact source, remeasure timing and scheduling overhead, verify device correctness, and create a new prospective tuning-only study/freeze with `admission_scheduling=per_request`. Keep the current limits and gate. Apply the safeguard equally to recovering baselines and report timer overrides. Advance to fresh-seed confirmation only if screening passes; local functional tests do not authorize a held-out claim.
