# Earlier admission v6: hardware results

Stage: **screen**. Audited trials: 24; submissions: 18,000. Only tuning images were used. The 35,000-image evaluation partition remains untouched.

DART matched or exceeded paired local correct-before-deadline rate and timely completion in every condition/seed: **False**.

The no-loss criterion failed. Preserve this valid negative result; do not retune this frozen plan, replace outcomes, or advance it to held-out evaluation.

| Condition | Policy | Runs | Correct before deadline (%) | Timely (%) | Source ms/submission | Rejected | Expired | Early full-local executions |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| healthy | adaptive | 2 | 79.267 | 98.667 | 24.859 | 20 | 0 | 84 |
| healthy | deadline | 2 | 79.067 | 97.933 | 24.377 | 31 | 0 | 78 |
| healthy | fixed | 2 | 79.400 | 98.333 | 25.253 | 25 | 0 | 117 |
| healthy | immediate | 2 | 80.400 | 100.000 | 33.004 | 0 | 0 | 90 |
| healthy | local | 2 | 80.400 | 100.000 | 30.698 | 0 | 0 | 0 |
| healthy | no_recovery | 2 | 80.400 | 100.000 | 21.132 | 0 | 0 | 0 |
| response_stall | adaptive | 2 | 59.867 | 75.000 | 23.187 | 287 | 88 | 263 |
| response_stall | deadline | 2 | 71.600 | 87.867 | 25.791 | 182 | 0 | 352 |
| response_stall | fixed | 2 | 75.867 | 93.933 | 26.986 | 91 | 0 | 462 |
| response_stall | immediate | 2 | 80.400 | 100.000 | 32.343 | 0 | 0 | 520 |
| response_stall | local | 2 | 80.400 | 100.000 | 30.720 | 0 | 0 | 0 |
| response_stall | no_recovery | 2 | 46.800 | 58.000 | 19.610 | 330 | 300 | 0 |

## Resource and correctness audit

No source execution errors; reservation/retained/remote cleanup passed. Prediction disagreements on comparable completed requests: 0. Helper-unavailable events: 0. Peaks: 8 pending, 8 remote, 12,845,056 combined reserved/retained bytes (limit 16,777,216). Transient workspace, preloaded inputs and allocator caching are outside the activation cap.

## Rejection evidence

- healthy/adaptive: {'admission_completion_budget': 20}
- healthy/deadline: {'admission_completion_budget': 31}
- healthy/fixed: {'admission_completion_budget': 25}
- response_stall/adaptive: {'admission_completion_budget': 287}
- response_stall/deadline: {'admission_completion_budget': 182}
- response_stall/fixed: {'admission_completion_budget': 91}
- response_stall/no_recovery: {'pending_limit': 137, 'remote_limit': 193}

A completion-budget rejection reports the configured forecast, not proof the counterfactual request would miss. All rejections stay in the service denominator. Decision inputs and failures are preserved in the detailed JSON evidence.

## Interpretation limits

Settings were prespecified, with identical admission/pressure thresholds for recovering policies and the prior fixed/adaptive/DART timer choices. The screen has two seeds; it cannot establish robust equivalence. Source execution is host-return duration, not energy. Reply holds are not physical disconnections or a complete DDIL model. These results concern FP32 PyTorch CUDA/MPS at 25 requests/s and a 500 ms deadline, not an optimized TensorRT local implementation.

[Prospective method](ADMISSION_V6.md) | [Detailed evidence](../reports/admission-v6/)

## Engineering interpretation and next correction

DART had 213 admission rejections; 69 occurred with an estimated idle local queue. The same aggregate cost forecast fit the new request's own deadline in 213 cases, but failed the earlier protected deadline. This does not prove those requests could safely have been accepted: the existing requests and subsequent arrivals still need protection.

The rule charges all pending recovery obligations plus new work against the earliest pending deadline, even though their deadlines differ and some recovery jobs are still waiting for their timers. This exposes a mismatch between the conservative budget check and actual recovery scheduling. The early-admission prototype has not met the service objective; reduced source work must not be presented as a no-loss benefit.

Next, define an executable local schedule that accounts for each request's deadline and prefix/suffix readiness, and check each completion reservation in that order. Align entry into local mode with draining admitted recovery obligations, so an idle worker does not wait while admission refuses new work. Keep the same caps and common treatment across policies. Validate the revised logic with adversarial transition tests, then a separately frozen new study. Do not simply remove the budget check, increase limits, or tune this completed plan after seeing its results.

No fresh-seed confirmation was started because the prospective gate failed. V5 and v6 are different sessions and seeds; their rates do not by themselves establish a causal before/after effect. Within v6, local-only and immediate recovery provide the paired service-preserving references.

![v6 validation comparison](figures/admission-v6/screen.png)
