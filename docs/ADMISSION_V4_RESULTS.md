# Admission-aware recovery: v4 diagnostic results

**Validity update:** A completed-job reference-retention defect was verified during confirmation. The run was stopped with 46 indexed completed trials and one interrupted entry. The v4 screens and partial confirmation remain diagnostic evidence; their bookkeeping checks do not establish actual activation lifetime bounds. See `reports/admission-v4/confirmation-invalidation.json` and the corrected v5 work.

Scope: tuning and fresh-seed confirmation only. The 35,000-image held-out evaluation partition remains untouched. Source execution is measured host-return duration, including late/losing work; it is not an energy measurement.

## Objective and method

The user selected no planned service loss versus local-only inference. Correct-before-deadline rate (J) and timely completion are primary; source execution savings are secondary. The observed service gate requires matching or exceeding paired local-only results in both conditions. Passing is not proof of statistical equivalence.

Orin Nano Super is the source and M4 Pro MacBook the helper. Workload: ImageNet classification, ResNet-50, layer-2 split, 25 arrivals/s, 500 ms deadlines. Eight pending requests, eight outstanding remote attempts and 16 MiB retained activations remain bounded. Source uses CUDA at the existing 25 W configuration with dynamic clocks; helper uses MPS.

All recovering baselines share capacity fallback and pressure protection. Full local inference handles already-full remote capacity; cached continuation handles capacity that fills after a prefix. Outstanding remote leases remain counted until real completion. Pressure can expedite one eligible continuation while no other local full/continuation job is outstanding. Local-only and no-recovery keep their definitions.

## Progression

The first 20-trial screen used one reserved pending slot. DART reached 99.2% timely completion during stalls versus 79.2% under legacy rejection, but still rejected two requests; local and common fixed completed 100%. It failed the service-first gate. The failures were a pending-limit rejection and a post-prefix local-budget rejection.

The second 20-trial screen tested reserves of two and three with fresh seed 6301 and unchanged timers, limits, costs and faults. Each recovering policy received the same candidates. Earlier screen failures are retained. Any confirmation uses the selected common reserve for every recovering policy, with no further parameter tuning.

Final stage reported below: **pressure-screen**. Total audited trials: 40; submitted requests: 10,000.

| Condition | Variant | Runs | J (%) | Timely (%) | Source ms/request | Rejected | Expired |
|---|---|---:|---:|---:|---:|---:|---:|
| healthy | adaptive-pressure-2 | 1 | 82.800 | 100.000 | 22.429 | 0 | 0 |
| healthy | adaptive-pressure-3 | 1 | 82.800 | 100.000 | 25.977 | 0 | 0 |
| healthy | deadline-pressure-2 | 1 | 82.800 | 100.000 | 22.115 | 0 | 0 |
| healthy | deadline-pressure-3 | 1 | 82.800 | 100.000 | 26.157 | 0 | 0 |
| healthy | fixed-pressure-2 | 1 | 82.800 | 100.000 | 32.187 | 0 | 0 |
| healthy | fixed-pressure-3 | 1 | 82.800 | 100.000 | 34.300 | 0 | 0 |
| healthy | immediate-pressure-2 | 1 | 82.800 | 100.000 | 32.384 | 0 | 0 |
| healthy | immediate-pressure-3 | 1 | 82.800 | 100.000 | 33.427 | 0 | 0 |
| healthy | local | 1 | 82.800 | 100.000 | 30.136 | 0 | 0 |
| healthy | no_recovery | 1 | 82.800 | 100.000 | 20.994 | 0 | 0 |
| response_stall | adaptive-pressure-2 | 1 | 77.600 | 93.600 | 27.713 | 0 | 16 |
| response_stall | adaptive-pressure-3 | 1 | 79.600 | 94.800 | 31.646 | 1 | 12 |
| response_stall | deadline-pressure-2 | 1 | 82.400 | 99.600 | 26.654 | 1 | 0 |
| response_stall | deadline-pressure-3 | 1 | 82.800 | 100.000 | 29.470 | 0 | 0 |
| response_stall | fixed-pressure-2 | 1 | 82.800 | 100.000 | 31.341 | 0 | 0 |
| response_stall | fixed-pressure-3 | 1 | 82.800 | 100.000 | 32.833 | 0 | 0 |
| response_stall | immediate-pressure-2 | 1 | 82.800 | 100.000 | 32.344 | 0 | 0 |
| response_stall | immediate-pressure-3 | 1 | 82.800 | 100.000 | 32.719 | 0 | 0 |
| response_stall | local | 1 | 82.800 | 100.000 | 30.247 | 0 | 0 |
| response_stall | no_recovery | 1 | 50.000 | 59.600 | 19.378 | 51 | 50 |

## Integrity and limits

Audits verify report and input hashes, paired arrival and image traces, tuning-partition membership, zero source execution errors, retained-activation cleanup, and pending/remote/activation bounds. Completed predictions are compared against paired local results in the detailed tables. Raw evidence archive hashes and five-second telemetry summaries accompany the reports.

The injected fault holds replies for 500 ms after helper computation. It is not a packet blackhole, GPU pause, physical disconnect or complete DDIL model. Screen holds occur at [2,6) s; confirmation holds at [6,18) s. Calibration uses only calibration images and includes mixed full/prefix/continuation and dormant phases. Timing costs are empirical envelopes, not worst-case guarantees.

The initial screen plans differ between Windows authoring and Linux execution only in CRLF/LF line endings; parsed settings are identical. Per-run audits bind exact executed bytes. Predecessor-link byte mappings are retained in plan-byte-provenance.json. Confirmation uses an archived executed predecessor and byte-preserved plan. A failed preparation/preflight launched no confirmation trials and is retained separately.

No held-out success claim follows from these results. Confirmation failures must be reported without retuning the same confirmation seeds. Further work includes separate physical-disconnection/reconnection validation, independent-session robustness, and a prospective final evaluation freeze.

Evidence: [reports/admission-v4](../reports/admission-v4/), [engineering and prospective decisions](ADMISSION_FALLBACK.md), and [plans](../configs/studies/admission-v4/).
