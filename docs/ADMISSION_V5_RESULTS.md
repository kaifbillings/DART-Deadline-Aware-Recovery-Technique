# Corrected admission and recovery: v5 results

Stage: **confirmation**. Audited v5 trials: 84; requests: 51,000. All images came from the tuning partition. The 35,000-image held-out evaluation remains untouched.

## Decision

The corrected implementation passed the evidence/resource audit, but DART failed the prespecified no-planned-service-loss criterion. Do not promote this configuration to final held-out evaluation. Preserve every confirmation outcome; this is a valid negative result, not an invalidated run.

DART rejected 6/3,750 healthy requests and 39/3,750 stalled-response requests, with no expirations. Local-only and immediate recovery completed every request on time. DART matched paired local service in only three of ten condition/seed cases. Its correct-before-deadline rate was 79.627% healthy and 78.987% during stalls, versus 79.733% for local-only in both conditions.

Healthy source execution was 25.784 ms/submission for DART versus 30.625 ms local-only (15.8% lower), but service was lower. During stalls, DART used 30.963 ms versus 30.799 ms local-only; this provides no demonstrated saving over local-only. Against the tuned fixed timer, DART improved stalled-response timely completion by 0.480 percentage points and used 1.096 ms less source execution per submission. Its healthy execution difference versus fixed was small and the paired interval crossed zero. These narrower baseline advantages do not satisfy the chosen primary criterion.

The one-seed, 10-second screen did not establish robustness: the longer, fresh-seed confirmation exposed losses. Confirmation changed both seed and trial duration, so duration alone is not an established cause.

![Confirmation comparison](figures/admission-v5/confirmation.png)

## Engineering result

Capacity fallback and pending-pressure protection are shared by all recovering policies. Already-full remote capacity routes a feasible new request to full local inference. Capacity that fills after prefix computation can instead use the retained activation for local continuation. Pressure reserve three expedites an eligible continuation when pending reaches five of eight, without adding another pressure-driven continuation while a local full/continuation job remains outstanding.

Completed jobs now release function/finalizer closures, consumed result tensors and loop references. This fixes a real reference-retention defect found during v4 confirmation: bookkeeping leases had ended but objects could remain reachable. Object-lifetime regressions check completed, canceled and failed jobs and a live runner with actual outstanding remote references. A clean full local run passed 63 tests; one earlier timing-sensitive legacy CPU test failed once, passed in isolation, then passed in the clean full run.

The v4 confirmation was stopped after 46 indexed complete trials and one interrupted entry, for the implementation defect rather than observed performance. All v4 artifacts are retained as diagnostic evidence and excluded from the corrected validation. Historical v3 results are unchanged; their bookkeeping checks alone do not establish actual object-lifetime bounds.

## Prospective comparison

Hardware: Orin Nano Super source, M4 Pro MacBook helper; ResNet-50 ImageNet classification; layer-2 split; CUDA/MPS FP32; existing 25 W source configuration with dynamic clocks. Operating point: 25 arrivals/s, 500 ms deadlines, eight pending requests, eight outstanding remote attempts, and 16 MiB retained activations. The byte cap excludes transient model workspace, preloaded inputs and allocator caching; it is not a total-process RAM limit.

Fresh calibration uses only calibration images and the maximum context p99 for full/prefix/suffix execution, including mixed and dormant paths. The guard adds the deliberate 1 ms polling interval to measured excess event-loop lag. These are empirical budgets, not hard worst-case guarantees.

The 24-trial screen gives fixed and adaptive three timer candidates each (60/120/240 ms) and DART three prefix reserves (0/1/2), all with identical capacity fallback and pressure reserve three. Local, no-recovery and immediate controls are included. Fresh seed 6500 is paired across 10-second conditions. Eligible candidates must match local J and timely completion in both conditions, then minimize mean source work. An adaptive baseline that fails the gate is retained and labeled rather than omitted.

Any confirmation uses fixed selected settings, six policies, two conditions, five fresh seeds 6600-6604 and 30-second trials. No retuning or selective replacement on confirmation outcomes is allowed. The injected fault holds responses for 500 ms after computation: arrival intervals [2,6) s for screening and [6,18) s for confirmation.

| Condition | Variant | Runs | J (%) | Timely (%) | Source ms/request | Rejected | Expired |
|---|---|---:|---:|---:|---:|---:|---:|
| healthy | adaptive-pressure-3-timeout-120 | 5 | 79.520 | 99.680 | 27.015 | 12 | 0 |
| healthy | deadline-pressure-3-reserve-2 | 5 | 79.627 | 99.840 | 25.784 | 6 | 0 |
| healthy | fixed-pressure-3-timeout-240 | 5 | 79.733 | 100.000 | 26.055 | 0 | 0 |
| healthy | immediate-pressure-3 | 5 | 79.733 | 100.000 | 33.094 | 0 | 0 |
| healthy | local | 5 | 79.733 | 100.000 | 30.625 | 0 | 0 |
| healthy | no_recovery | 5 | 79.707 | 99.947 | 21.038 | 2 | 0 |
| response_stall | adaptive-pressure-3-timeout-120 | 5 | 69.600 | 87.520 | 33.020 | 109 | 359 |
| response_stall | deadline-pressure-3-reserve-2 | 5 | 78.987 | 98.960 | 30.963 | 39 | 0 |
| response_stall | fixed-pressure-3-timeout-240 | 5 | 78.533 | 98.480 | 32.060 | 53 | 4 |
| response_stall | immediate-pressure-3 | 5 | 79.733 | 100.000 | 33.015 | 0 | 0 |
| response_stall | local | 5 | 79.733 | 100.000 | 30.799 | 0 | 0 |
| response_stall | no_recovery | 5 | 46.907 | 59.467 | 20.326 | 763 | 757 |

## Service criterion

DART matched or exceeded paired local J and timely completion in every confirmation condition/seed: **False**. This is the prespecified observed no-loss gate, not proof of statistical equivalence or a hard deadline guarantee.

## Paired source execution differences

Negative differences favor DART. Intervals are descriptive 95% bootstraps of five paired runs per condition, not resampled individual requests. Same-session runs and overlapping tuning-image subsets limit generalization.

| Condition / reference | DART minus reference (ms/request) | 95% interval |
|---|---:|---:|
| healthy/deadline-minus-local | -4.840 | [-5.907, -3.831] |
| healthy/deadline-minus-fixed | -0.271 | [-1.450, 1.328] |
| response_stall/deadline-minus-local | 0.165 | [-0.289, 0.597] |
| response_stall/deadline-minus-fixed | -1.096 | [-2.185, -0.153] |

## Evidence and limits

Audits check hashes, paired inputs/arrival traces, tuning membership, source execution errors, retained-activation cleanup, and pending/remote/activation bounds. Detailed rows include prediction comparisons, all late/losing work, full fallback counts, continuation counts and pressure triggers. Object-lifetime tests complement bookkeeping checks. Raw archives have recorded hashes; telemetry consists of five-second read-only samples and cannot exclude every transient event.

Source execution is host-return duration, not energy or pure GPU busy time. Results apply to this FP32 PyTorch/MPS prototype and operating point, not an optimized TensorRT local deployment. Reply holds are not physical disconnection, packet loss, a GPU pause, or a complete DDIL model. Independent-session robustness and actual disconnection/reconnection validation remain separate work before the final held-out freeze.

See [prospective method](ADMISSION_V5.md), [audited evidence](../reports/admission-v5/), [plans](../configs/studies/admission-v5/), and [v4 invalidation](../reports/admission-v4/confirmation-invalidation.json).

## Failure diagnosis and next target

All six healthy DART rejections were pending-limit rejections. During stalls, 15 were pending-limit, 20 were capacity-deadline-budget, and four were activation-limit rejections. A failed budget check is the configured forecast refusing work, not evidence that the counterfactual request necessarily would have missed its deadline.

The confirmation recorded 0 prediction disagreements on comparable completed requests and 0 helper-unavailable events. Observed peaks were 8 pending requests, 8 remote attempts, and 16,056,320 retained activation bytes, within the unchanged limits. Cleanup passed. Five-second telemetry reached 51.718 C at its hottest observed sensor; this does not rule out unsampled events.

Next, investigate admission before saturation: reserve local completion capacity before issuing another split request; account for pending requests, real remote leases, retained activations and queued local work; route new work locally while recovery pressure drains; use hysteresis before resuming offload. Apply the same wrapper to fixed, adaptive and DART policies and keep the resource limits unchanged. This is a proposed correction, not a validated solution.

First add targeted transition/lifetime tests and diagnostic traces, then recalibrate any changed implementation. Use a new prospective tuning/confirmation version and fresh seeds; retain v5 as evidence. Include long healthy runs, stall onset/recovery, and then actual disconnect/reconnect tests. Keep final held-out evaluation locked until the new candidate passes the unchanged service criterion. See [next engineering target](ADMISSION_NEXT_STEPS.md).
