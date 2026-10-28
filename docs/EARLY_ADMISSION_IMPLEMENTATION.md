# Earlier admission control: code and test checkpoint

This implements the next admission strategy after v5's valid negative confirmation. It is an opt-in prototype. The subsequent [v6 hardware validation](ADMISSION_V6_RESULTS.md) recalibrated this source and completed 24 trials, but failed the no-loss gate. The code-and-test checkpoint below is not evidence of service preservation. No held-out evaluation was performed. V5 plans, profiles and results remain historical evidence.

## Behavior

Before queuing a prefix, the shared wrapper checks pending requests, live remote leases plus reserved prefix slots, current helper availability, used/reserved activation bytes, queued local execution, and unfinished local recovery obligations. It reads current state only, never the future arrival or fault schedule.

The timing check charges queued work plus one suffix budget for each pending split that has no local job yet. It then charges the new full-local cost or prefix-plus-suffix cost. That total, including overhead and guard, must fit before the earliest deadline among the new request and existing pending requests. This intentionally conservative forecast may refuse work; it is not an exact scheduler simulation or a hard deadline guarantee.

Pending or committed remote pressure, insufficient activation space, helper unavailability, or an infeasible split forecast switches admission to full local inference. Separate low-water thresholds keep it local until pending and committed remote counts drain, helper health is available, and the split budget fits again. If full local cannot fit the protected completion budget either, the request is explicitly rejected. Every rejection remains in the denominator and counts against the unchanged no-loss criterion.

On a split decision, activation bytes are reserved before submitting the prefix, without yielding the event loop between decision and reservation. Reserved and retained bytes share the same cap. Prefix completion converts the reservation into actual storage; cancellation, expiry, failure and runner shutdown release it only after work drains. Actual remote attempts retain their independent leases even after local wins. An unexpected activation larger than its measured reservation fails closed with an explicit mismatch reason.

Activation size comes from the untimed warmup for the fixed input shape. The accounting cap does not cover transient model workspace, preloaded inputs or allocator caching. A shape-contract violation is detected after computation and is not a guarantee about transient allocation size.

The wrapper is identical for fixed, adaptive, immediate and DART recovery. Local-only and no-recovery controls do not gain it. Existing timer and pressure-response rules remain in place. Limits remain eight pending requests, eight remote attempts and 16 MiB retained/reserved activations at the research operating point; no worker or queue-capacity increase is introduced.

## Configuration and observability

- `--early-admission-reserve-slots`: default zero disables the new wrapper. A positive integer below `max-live` enables it and requires `--capacity-fallback local`.
- `--admission-resume-pending`: default one; must be nonnegative and below the high-water threshold `max-live - early-admission-reserve-slots`. It applies to both pending and committed remote counts.
- These parameters are forwarded by the experiment runner and included in frozen settings. For example, reserve three with max-live eight enters local mode at five; resume one requires both counts to drain to at most one. This example is not a selected hardware configuration.
- Each early decision records inputs, budgets, recovery-debt request IDs, route, reasons and before/after mode. Full-local admission work is labeled `full_admission` and counted separately from cached continuations, while remaining included in total source work.
- Reports add peak committed activation bytes and remaining reservation bytes. Cleanup must end with zero reserved/retained bytes and zero remote attempts.

## Validation and next step

The test suite covers shared policy treatment, unchanged controls, burst reservations, real remote leases outliving winners, hysteresis, protecting earlier deadlines, helper loss during prefix execution, completion during another prefix, insufficient budgets, activation-size mismatch, prefix errors, cancellation with queued prefixes and cancellation with live remote work. Existing exactly-once, accounting, timing, frozen-settings, protocol and reconnect tests remain included.

See `reports/early-admission/implementation-status.json` for the final test count and source/log fingerprints. An initial assertion incorrectly expected adaptive to always run a final continuation; it was corrected because learned remote timing legitimately allows that reply to win. No service threshold or resource limit was changed to make tests pass.

Before hardware measurements: recalibrate this source version, define a new prospective study with equal admission treatment and search budgets, and freeze fresh tuning/confirmation seeds. Do not reuse v5's frozen implementation hash or claim its costs validate the additional admission overhead. Long healthy runs, stall transitions and independent-session/disconnect checks remain required. The 35,000-image evaluation partition stays locked until the unchanged service criterion passes.
