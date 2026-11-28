# Held-out evaluation of DART recovery

The frozen evaluation completed 48 trials and 28,800 submissions across 2,336 unique held-out images. Each session used a fresh helper and two fresh seeds. Each seed selected 600 distinct images, paired across all four treatments and three conditions. Percent correct before deadline uses every submission as its denominator.

The release followed controller calibration, tuning-only verification and the protocol freeze. Keeping the partition sealed would have preserved an unused test resource but left the claims supported only by tuning data. Releasing it tests the fixed design on previously unused images and schedules. These results are final observations for this protocol. Controller revisions informed by these outcomes require separate unused evaluation data.

Reserved DART preserved service in all three conditions. Its mean Jetson execution was 0.84% below local-only for TCP interruption and 2.53% below for healthy connectivity, with savings on each of the four seeds. Under delayed replies the mean was 0.34% below local-only, but two seed pairs cost more, so the frozen efficiency criterion failed. Reserved adaptive also passed service and efficiency for interruption and healthy connectivity, and cost less than reserved DART on every interruption seed. The experiment supports the shared reserved-recovery approach in those conditions; a unique execution advantage for the DART timer was not established.

## TCP interruption

| Treatment | Timely / submitted | Correct before deadline | Source ms/request | Every-seed service | Lower source than local on every seed and service preserved |
|---|---:|---:|---:|---|---|
| Local-only | 2400/2400 | 80.292% | 30.684 | Pass | Reference |
| Eager DART | 2400/2400 | 80.292% | 32.759 | Pass | Fail |
| Reserved DART | 2400/2400 | 80.292% | 30.426 | Pass | Pass |
| Reserved adaptive | 2400/2400 | 80.292% | 30.239 | Pass | Pass |

Reserved DART minus comparator, ms of Jetson execution per submission. Negative values favor reserved DART.

| Session / seed | Versus local | Versus eager | Versus adaptive | Reserved service |
|---|---:|---:|---:|---|
| A / 9511 | -0.606 | -2.687 | +0.086 | Pass |
| A / 9512 | -0.132 | -2.320 | +0.524 | Pass |
| A mean | -0.369 | -2.504 | +0.305 | |
| B / 9521 | -0.144 | -1.789 | +0.009 | Pass |
| B / 9522 | -0.149 | -2.533 | +0.131 | Pass |
| B mean | -0.146 | -2.161 | +0.070 | |

| Arrival phase / treatment | Timely | Correct before deadline | Source ms/request |
|---|---:|---:|---:|
| before / Local-only | 100.000% | 78.750% | 30.266 |
| before / Eager DART | 100.000% | 78.750% | 32.882 |
| before / Reserved DART | 100.000% | 78.750% | 29.647 |
| before / Reserved adaptive | 100.000% | 78.750% | 29.323 |
| during / Local-only | 100.000% | 81.333% | 30.560 |
| during / Eager DART | 100.000% | 81.333% | 31.081 |
| during / Reserved DART | 100.000% | 81.333% | 31.045 |
| during / Reserved adaptive | 100.000% | 81.333% | 31.076 |
| after / Local-only | 100.000% | 80.900% | 31.093 |
| after / Eager DART | 100.000% | 80.900% | 33.666 |
| after / Reserved DART | 100.000% | 80.900% | 30.679 |
| after / Reserved adaptive | 100.000% | 80.900% | 30.469 |

| Seed / policy | Interrupted | Recovered locally by deadline after cut | First fresh remote result after restore (ms) |
|---|---:|---:|---:|
| 9511 / Reserved DART | 4 | 4 | 397.6 |
| 9511 / Reserved adaptive | 4 | 4 | 389.6 |
| 9511 / Eager DART | 2 | 2 | 518.8 |
| 9511 / Local-only | 0 | 0 | None |
| 9512 / Reserved adaptive | 0 | 0 | 461.3 |
| 9512 / Local-only | 0 | 0 | None |
| 9512 / Reserved DART | 2 | 2 | 467.8 |
| 9512 / Eager DART | 2 | 0 | 496.4 |
| 9521 / Reserved adaptive | 4 | 4 | 342.4 |
| 9521 / Eager DART | 4 | 4 | 300.4 |
| 9521 / Local-only | 0 | 0 | None |
| 9521 / Reserved DART | 2 | 2 | 437.4 |
| 9522 / Local-only | 0 | 0 | None |
| 9522 / Reserved DART | 4 | 4 | 433.7 |
| 9522 / Eager DART | 4 | 4 | 327.5 |
| 9522 / Reserved adaptive | 3 | 3 | 442.8 |

## Healthy connectivity

| Treatment | Timely / submitted | Correct before deadline | Source ms/request | Every-seed service | Lower source than local on every seed and service preserved |
|---|---:|---:|---:|---|---|
| Local-only | 2400/2400 | 80.292% | 30.568 | Pass | Reference |
| Eager DART | 2400/2400 | 80.292% | 32.790 | Pass | Fail |
| Reserved DART | 2400/2400 | 80.292% | 29.795 | Pass | Pass |
| Reserved adaptive | 2400/2400 | 80.292% | 29.444 | Pass | Pass |

Reserved DART minus comparator, ms of Jetson execution per submission. Negative values favor reserved DART.

| Session / seed | Versus local | Versus eager | Versus adaptive | Reserved service |
|---|---:|---:|---:|---|
| A / 9511 | -0.924 | -3.197 | +0.224 | Pass |
| A / 9512 | -0.708 | -2.770 | +0.387 | Pass |
| A mean | -0.816 | -2.983 | +0.305 | |
| B / 9521 | -0.357 | -2.526 | +1.149 | Pass |
| B / 9522 | -1.101 | -3.485 | -0.355 | Pass |
| B mean | -0.729 | -3.005 | +0.397 | |

| Arrival phase / treatment | Timely | Correct before deadline | Source ms/request |
|---|---:|---:|---:|
| before / Local-only | 100.000% | 78.750% | 30.205 |
| before / Eager DART | 100.000% | 78.750% | 32.261 |
| before / Reserved DART | 100.000% | 78.750% | 29.243 |
| before / Reserved adaptive | 100.000% | 78.750% | 29.037 |
| during / Local-only | 100.000% | 81.333% | 30.478 |
| during / Eager DART | 100.000% | 81.333% | 32.774 |
| during / Reserved DART | 100.000% | 81.333% | 30.005 |
| during / Reserved adaptive | 100.000% | 81.333% | 29.097 |
| after / Local-only | 100.000% | 80.900% | 30.912 |
| after / Eager DART | 100.000% | 80.900% | 33.222 |
| after / Reserved DART | 100.000% | 80.900% | 30.111 |
| after / Reserved adaptive | 100.000% | 80.900% | 29.978 |

## Delayed replies

| Treatment | Timely / submitted | Correct before deadline | Source ms/request | Every-seed service | Lower source than local on every seed and service preserved |
|---|---:|---:|---:|---|---|
| Local-only | 2400/2400 | 80.292% | 30.474 | Pass | Reference |
| Eager DART | 2400/2400 | 80.292% | 32.838 | Pass | Fail |
| Reserved DART | 2400/2400 | 80.292% | 30.372 | Pass | Fail |
| Reserved adaptive | 2399/2400 | 80.250% | 30.186 | Fail | Fail |

Service failures retained in the decision:
- Seed 9512, Reserved adaptive, whole trial: timely 99.833% versus local 100.000%; J 80.167% versus local 80.333%; 1 rejected, 0 expired.

Reserved DART minus comparator, ms of Jetson execution per submission. Negative values favor reserved DART.

| Session / seed | Versus local | Versus eager | Versus adaptive | Reserved service |
|---|---:|---:|---:|---|
| A / 9511 | +0.118 | -2.607 | +0.324 | Pass |
| A / 9512 | -0.425 | -2.708 | -0.056 | Pass |
| A mean | -0.153 | -2.658 | +0.134 | |
| B / 9521 | +0.080 | -2.207 | +0.144 | Pass |
| B / 9522 | -0.182 | -2.340 | +0.333 | Pass |
| B mean | -0.051 | -2.274 | +0.238 | |

| Arrival phase / treatment | Timely | Correct before deadline | Source ms/request |
|---|---:|---:|---:|
| before / Local-only | 100.000% | 78.750% | 30.083 |
| before / Eager DART | 100.000% | 78.750% | 32.886 |
| before / Reserved DART | 100.000% | 78.750% | 29.329 |
| before / Reserved adaptive | 100.000% | 78.750% | 29.283 |
| during / Local-only | 100.000% | 81.333% | 30.394 |
| during / Eager DART | 100.000% | 81.333% | 31.466 |
| during / Reserved DART | 100.000% | 81.333% | 31.768 |
| during / Reserved adaptive | 99.833% | 81.167% | 32.042 |
| after / Local-only | 100.000% | 80.900% | 30.836 |
| after / Eager DART | 100.000% | 80.900% | 33.623 |
| after / Reserved DART | 100.000% | 80.900% | 30.369 |
| after / Reserved adaptive | 100.000% | 80.900% | 29.795 |

## Audit

Peaks were 8 pending requests, 5 actual remote attempts and 9,633,792 activation bytes. All trials drained retained activations, reservations and remote attempts. Comparable prediction disagreements with local-only: 0. Rejections: 1. Expirations: 0. Failed records: 0.

Session A initially stopped while loading the first case because selected evaluation images were absent on the Jetson. No request was measured. The failed plan, input and startup log are retained in results/final-v1-evidence/startup-failure. The exact frozen image union was copied from the prepared Mac dataset and verified against all manifest hashes. Session A restarted with the same plan and a fresh helper. Session B used another fresh helper. Both sessions ran in 25 W mode 1 with Wi-Fi power saving off. No measured outcome was replaced.

Session B initially timed out at helper readiness before its first trial. Its plan and input are retained in results/final-v1-evidence/B-readiness-failure. After the Mac was awakened, the unused helper was stopped and B restarted with a fresh helper and the same planned cases.

Archive SHA-256 digests:

- A: `945c2278a763de7abd0e7368cdf842a5d35d01dcf57a747e1aaad734db011ac5`
- B: `51cecd3abd6cccec19324acfedd561a1f352206d93ff6a8b03cfee1aff29415d`

See [per-seed scores and phase details](summary.json) and the [frozen protocol](../../docs/FINAL_EVALUATION_V1.md). TCP interruptions were imposed on the inference connection. Time to the first fresh remote result includes health detection, a new arrival, admission and inference. Source time measures host-return execution and includes losing work. Four paired seeds support a descriptive decision under the tested conditions.
