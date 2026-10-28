# Admission-aware fallback: engineering checkpoint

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

The full local suite passed 59 tests, including seven new admission regressions. Tests exercise both fallback paths under all four recovering policies, retained remote leases, activation limits, infeasible admission, exactly-once completion, legacy rejection mode, and the unchanged no-recovery control. These are functional checks with a small test model, not Orin/Mac performance evidence.

Next implement and test a common pressure response before logical pending slots fill. That remains distinct from handling already-full remote capacity. Then recalibrate the affected execution paths on the Orin/Mac, run a short paired tuning screen with identical admission rules and resource limits, and use fresh seeds for confirmation. Preserve an ablation with capacity fallback disabled so timing gains and admission gains remain distinguishable.

Before prescribing the next scientific comparison, choose the acceptable correct-before-deadline loss versus local-only inference. Recommended objective: no planned service loss, with source execution savings secondary. Any nonzero tolerance and the statistical decision rule must be specified before new comparison outcomes are inspected. Finite-sample observations of equal service are not proof of equivalence.

An experiment time budget or course deadline will determine confirmation scope. The previous 100-trial confirmation took about 80 minutes. Do not consume the 35,000-image held-out partition during this engineering stage.
