# Corrected admission and recovery: v5 results

Stage: **screen**. Audited v5 trials: 24; requests: 6,000. All images came from the tuning partition. The 35,000-image held-out evaluation remains untouched.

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
| healthy | adaptive-pressure-3-timeout-120 | 1 | 78.000 | 100.000 | 27.402 | 0 | 0 |
| healthy | adaptive-pressure-3-timeout-240 | 1 | 78.000 | 99.600 | 26.614 | 1 | 0 |
| healthy | adaptive-pressure-3-timeout-60 | 1 | 78.000 | 100.000 | 26.922 | 0 | 0 |
| healthy | deadline-pressure-3-reserve-0 | 1 | 78.000 | 100.000 | 27.851 | 0 | 0 |
| healthy | deadline-pressure-3-reserve-1 | 1 | 78.000 | 100.000 | 27.997 | 0 | 0 |
| healthy | deadline-pressure-3-reserve-2 | 1 | 78.000 | 100.000 | 25.964 | 0 | 0 |
| healthy | fixed-pressure-3-timeout-120 | 1 | 78.000 | 100.000 | 33.908 | 0 | 0 |
| healthy | fixed-pressure-3-timeout-240 | 1 | 78.000 | 100.000 | 25.591 | 0 | 0 |
| healthy | fixed-pressure-3-timeout-60 | 1 | 78.000 | 100.000 | 34.598 | 0 | 0 |
| healthy | immediate-pressure-3 | 1 | 78.000 | 100.000 | 33.113 | 0 | 0 |
| healthy | local | 1 | 78.000 | 100.000 | 30.328 | 0 | 0 |
| healthy | no_recovery | 1 | 78.000 | 100.000 | 20.692 | 0 | 0 |
| response_stall | adaptive-pressure-3-timeout-120 | 1 | 76.400 | 98.000 | 28.163 | 0 | 5 |
| response_stall | adaptive-pressure-3-timeout-240 | 1 | 73.200 | 93.600 | 29.483 | 1 | 15 |
| response_stall | adaptive-pressure-3-timeout-60 | 1 | 74.800 | 96.000 | 29.489 | 0 | 10 |
| response_stall | deadline-pressure-3-reserve-0 | 1 | 78.000 | 99.600 | 32.131 | 1 | 0 |
| response_stall | deadline-pressure-3-reserve-1 | 1 | 78.000 | 100.000 | 32.914 | 0 | 0 |
| response_stall | deadline-pressure-3-reserve-2 | 1 | 78.000 | 100.000 | 27.625 | 0 | 0 |
| response_stall | fixed-pressure-3-timeout-120 | 1 | 78.000 | 100.000 | 31.493 | 0 | 0 |
| response_stall | fixed-pressure-3-timeout-240 | 1 | 78.000 | 100.000 | 29.608 | 0 | 0 |
| response_stall | fixed-pressure-3-timeout-60 | 1 | 78.000 | 100.000 | 33.627 | 0 | 0 |
| response_stall | immediate-pressure-3 | 1 | 78.000 | 100.000 | 32.443 | 0 | 0 |
| response_stall | local | 1 | 78.000 | 100.000 | 30.405 | 0 | 0 |
| response_stall | no_recovery | 1 | 46.800 | 59.600 | 19.770 | 50 | 51 |

## Evidence and limits

Audits check hashes, paired inputs/arrival traces, tuning membership, source execution errors, retained-activation cleanup, and pending/remote/activation bounds. Detailed rows include prediction comparisons, all late/losing work, full fallback counts, continuation counts and pressure triggers. Object-lifetime tests complement bookkeeping checks. Raw archives have recorded hashes; telemetry consists of five-second read-only samples and cannot exclude every transient event.

Source execution is host-return duration, not energy or pure GPU busy time. Results apply to this FP32 PyTorch/MPS prototype and operating point, not an optimized TensorRT local deployment. Reply holds are not physical disconnection, packet loss, a GPU pause, or a complete DDIL model. Independent-session robustness and actual disconnection/reconnection validation remain separate work before the final held-out freeze.

See [prospective method](ADMISSION_V5.md), [audited evidence](../reports/admission-v5/), [plans](../configs/studies/admission-v5/), and [v4 invalidation](../reports/admission-v4/confirmation-invalidation.json).
