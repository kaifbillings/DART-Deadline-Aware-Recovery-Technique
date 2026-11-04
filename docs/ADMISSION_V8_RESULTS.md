# V8 paired comparison: reserved recovery reduces overhead, without a net saving over local-only

The frozen [v8 protocol](ADMISSION_V8.md) completed 40 trials and 60,000 tuning submissions on the Orin Nano Super and MacBook Pro M4. The corrected controller was synced to both devices, recalibrated, and measured with one shared frozen timing profile. All valid outcomes are retained; no trial was replaced or configuration retuned during the screen.

**Reserved DART matched local-only in both correct-before-deadline rate J and timely completion in all four condition/seed pairs. It used 5.74% less source execution than eager DART, but 0.73% more than local-only.** The correction reduced unnecessary recovery work at this operating point. It has not established the intended overall execution-saving benefit or a DART-specific timer advantage.

## Paired outcomes

Each treatment below contains four equally sized trials, totaling 6,000 submissions. J includes every submission, including rejections and expirations. The service gate requires matching or exceeding local-only on both J and timely completion in every pair, not merely in aggregate. Source execution includes losing attempts and is not energy.

| Treatment | Timely | J | Rejected | Expired | Source ms/submission | Every-pair service gate |
|---|---:|---:|---:|---:|---:|---|
| Local-only | 100.000% | 80.167% | 0 | 0 | 31.663 | Pass |
| DART / eager | 99.983% | 80.150% | 1 | 0 | 33.836 | Fail |
| DART / reserved | 100.000% | 80.167% | 0 | 0 | 31.895 | Pass |
| Fixed 240 ms / eager | 99.817% | 80.033% | 11 | 0 | 34.258 | Fail |
| Fixed 240 ms / reserved | 100.000% | 80.167% | 0 | 0 | 32.173 | Pass |
| Adaptive 120 ms / eager | 99.750% | 80.000% | 15 | 0 | 34.152 | Fail |
| Adaptive 120 ms / reserved | 100.000% | 80.167% | 0 | 0 | 31.857 | Pass |
| Immediate / eager | 100.000% | 80.167% | 0 | 0 | 34.682 | Pass |
| Immediate / reserved | 100.000% | 80.167% | 0 | 0 | 34.413 | Pass |
| No recovery | 47.517% | 38.067% | 2082 | 1067 | 19.053 | Fail |

Eager DART rejected one request in the first stall pair. Eager fixed rejected two and nine requests in the two stall pairs; eager adaptive rejected 15 in the first stall pair. Reserved fixed, adaptive, and DART all preserved service in every pair. Both immediate treatments also passed. No-recovery's low cost accompanies substantial service loss and is ineligible.

| DART pair | Reserved minus eager source ms | Reserved minus local source ms | Reserved J minus local | Reserved timely minus local |
|---|---:|---:|---:|---:|
| healthy, 7400 | -2.563 | -0.128 | 0 | 0 |
| response_stall, 7400 | -1.632 | +0.481 | 0 | 0 |
| healthy, 7401 | -2.265 | -0.048 | 0 | 0 |
| response_stall, 7401 | -1.303 | +0.624 | 0 | 0 |

Reserved DART used less source work than eager in every pair. Its small healthy-network savings versus local-only were outweighed by extra stall-condition work. Reserved adaptive's overall source cost was slightly below reserved DART's, and both were above local-only; these two-seed observations do not establish a general ranking.

This is one session with two seeds, not a statistical equivalence result or a guarantee of zero future service loss. The 6,000 submissions per treatment are repeated observations within these trials, not 6,000 independent experimental replications.

![Audited v8 service and source-execution comparison](figures/admission-v8/screen.png)

## Recovery mechanism

| DART measure, across 6,000 submissions | Eager | Reserved |
|---|---:|---:|
| Executed local continuations | 1,683 | 558 |
| Direct full-local admissions executed | 4,047 | 3,571 |
| Prefixes executed | 1,952 | 2,429 |
| Continuations with an observed timely remote result | 1,411 | 285 |
| Nonwinning continuation execution, ms | 9,662.8 | 2,896.0 |
| Policy-timer recovery triggers | 0 | 637 |
| Deadline-reservation recovery triggers | 0 | 61 |
| Pending-pressure recovery triggers | 558 | 0 |
| Local-mode drain recovery triggers | 1,289 | 0 |

Executed local continuations fell by 1,125 (66.84%). Trigger counts need not equal executed continuations: queued recovery can be cancelled before it runs. The hindsight measures of timely remote results and losing work are descriptive, not information available to the controller when it made its decision.

Reserved mode removed pressure/local-mode-only recovery triggers as intended, while preserving timers and per-request deadline enforcement. DART's timer now participates, unlike in eager mode. However, reserved fixed and adaptive also preserve service and reduce eager overhead. Adaptive reserved used 332 deadline-reservation triggers and only 16 policy-timer triggers. Thus the evidence supports the common scheduling correction; it does not isolate an advantage unique to DART's timer.

## Calibration and operating conditions

The same 200 frozen calibration images supplied 16 loaded/dormant timing contexts. Cross-device logits passed; 400 calibration-image prediction comparisons across layers 2 and 3 had zero disagreement. Initial and final synthetic checks across both dispatch modes comprised 48 runs and 2,400 submissions. Both modes used the same combined overhead allowance, taking the worse measured admission and final-dispatch contexts rather than giving either treatment a favorable profile.

Frozen budgets were 50.184 ms full-local, 33.696 ms layer-2 prefix, 57.477 ms layer-2 suffix, 3.289 ms controller overhead, and 1.417 ms guard. These empirical p99-based allowances are not hard upper bounds. Network timeout/health settings and policy-specific constants remained fixed during the comparison.

Each trial ran for 60 seconds with 1,500 distinct tuning images, 25 arrivals/s, 500 ms deadlines, ResNet-50 FP32, and a layer-2 split. Seeds were 7400 and 7401. Healthy and 500 ms application reply-stall conditions were paired, with stalls applying to arrivals in [12,36) seconds. Ten treatment/control variants ran in randomized order within each condition/seed block. Explicit frozen arrival traces determine the effective rate; the unused CLI rate default in raw configuration does not determine this replay workload.

Orin remained in 25 W mode 1 with dynamic clocks and Wi-Fi power saving off. Limits stayed at eight pending requests, eight actual remote attempts, 16 MiB combined reserved/retained activations, and one serialized local worker. The activation cap excludes preloaded inputs, model workspace, and allocator caching.

## Audit and reproducibility

- All 40 trials completed. Paired image IDs, arrivals, and stall windows matched, and all images belonged to the frozen tuning partition. The frozen 25/s trace spacing and trial lengths were checked explicitly.
- Scores and execution-work totals were recomputed from raw attempts. Exact treatment settings, report checksums, plan/profile/source fingerprints, and per-request feasibility accounting passed.
- Zero source execution errors, remote attempt errors, comparable prediction disagreements, or helper-unavailable events.
- Peaks were eight pending requests, eight actual remote attempts, and 12,845,056 activation bytes (12.25 MiB), below the 16,777,216-byte cap. Reserved and retained activations and remote attempts drained to zero after every trial.
- The monitor exited. The Mac helper and its keep-awake process were verified stopped after measurement.
- Maximum sampled temperatures were 53.156 C CPU and 52.968 C GPU. Five-second sampling cannot exclude shorter transients.
- The 35,000-image held-out partition remains untouched. No confirmation or held-out run was started.

Both device checkouts were synced to `a314b51` for the frozen plan. The Mac helper started at `ce333ae`; the intervening commit changed plans/scripts/documentation, not controller source. The shared controller fingerprint was `0a1a3f42d8ae05992401ff458b33dcfa7c1645410a45dd42ab411cc871b52123`. The earlier implementation passed 112 local tests; this task made no controller-source changes. A post-run audit-script duration lookup was corrected and the complete audit rerun successfully; raw evidence and frozen inputs were unchanged.

See [machine-readable decision](../reports/admission-v8/screen/decision.json), [paired rows](../reports/admission-v8/screen/rows.json), [failure diagnostics](../reports/admission-v8/screen/failure-diagnostics.json), [session record](../reports/admission-v8/hardware-session.json), and [evidence hashes](../reports/admission-v8/evidence-hashes.json). Calibration records are under `reports/admission-v8/calibration`. Raw archives and extracted evidence are preserved locally under `results/admission-v8-evidence` and on the Jetson; the large raw data are not committed to Git.

## Decision and next step

Keep local-only as the supported efficient mode at this operating point. Retain reserved recovery as the improved experimental treatment; do not promote eager DART or declare the execution-saving objective achieved. Leave the service criterion, resource limits, and held-out partition unchanged.

Before another large screen, use the saved tuning traces to separate full-local, prefix, suffix, and losing-continuation costs, and assess whether any feasible split has sufficient local compute headroom to beat full-local execution under the same reservations. Any new split, budget, or policy is a new prospective experiment, not a reinterpretation of this screen. A service-only independent-session confirmation of reserved recovery could be useful, but would not itself establish resource savings. Fresh-seed independent-session validation and physical disconnect/reconnect experiments are still needed for broader resilience claims; application reply stalls are not physical DDIL outages.
