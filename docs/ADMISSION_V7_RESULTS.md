# V7 paired tuning screen: service preserved, source execution not reduced

The frozen [v7 screen](ADMISSION_V7.md) completed and passed its audit: 24 trials, 36,000 tuning submissions, two fresh seeds, six policies, and healthy/reply-stall conditions. Each trial lasted 60 seconds. All valid outcomes are retained. No confirmation or held-out evaluation was started.

**DART matched local-only on both service metrics in all four paired cases, but used 6.61% more source execution per submission.** This is a positive service-screen result and a negative resource-saving result at the tested operating point. It does not establish a DART-specific timer advantage.

## Outcomes

The following values combine four equally sized trials per policy (6,000 submissions each). J is correct-before-deadline rate over every submission, including rejections and expirations. Source execution includes losing work and is not energy.

| Policy | Timely completion | J | Rejected | Expired | Source ms/submission |
|---|---:|---:|---:|---:|---:|
| Local-only | 100.000% | 80.333% | 0 | 0 | 31.738 |
| DART + common scheduler | 100.000% | 80.333% | 0 | 0 | 33.834 |
| Fixed 240 ms + common scheduler | 100.000% | 80.333% | 0 | 0 | 34.005 |
| Adaptive 120 ms + common scheduler | 99.950% | 80.283% | 3 | 0 | 34.121 |
| Immediate + common scheduler | 100.000% | 80.333% | 0 | 0 | 34.770 |
| No recovery | 46.750% | 37.283% | 2,093 | 1,102 | 19.040 |

No-recovery's low execution cost accompanies substantial service loss and is not an eligible efficiency result. Adaptive failed the every-pair criterion because of three rejections in the first stalled seed. Fixed and immediate matched local-only service but also consumed more source execution.

| DART pair | Difference in J | Difference in timely completion | Extra source ms/submission versus local |
|---|---:|---:|---:|
| Healthy, seed 7200 | 0 | 0 | 2.326 |
| Reply stalls, seed 7200 | 0 | 0 | 1.836 |
| Healthy, seed 7201 | 0 | 0 | 2.215 |
| Reply stalls, seed 7201 | 0 | 0 | 2.010 |

DART's mean source execution was 0.50% below fixed timeout, but this small observed difference across two seeds does not establish a timer-specific or general performance advantage.

![Audited service and execution comparison](figures/admission-v7/screen.png)

## Why the timer claim remains unproven

DART's recorded recovery triggers were 562 pending-pressure triggers and 1,302 local-mode drain triggers. There were zero policy-timer recovery triggers. Fixed also recorded no policy-timer triggers; the common safeguards dominated both configurations.

Of DART's 6,000 requests, 4,029 (67.15%) entered full-local admission directly. The other 1,971 executed prefixes, and 1,713 local continuations actually ran. This pattern provides an explanation for the extra source work: most work ultimately stays local, while split requests also incur partition/transfer and recovery work. It does not isolate a causal contribution from each mechanism.

There were 1,438 continuations with an observed timely remote result and 9,643.6 ms of nonwinning continuation execution. These are hindsight accounting measures, not proof that suppressing those continuations would preserve deadlines under changed queue dynamics. The controller cannot use future remote outcomes.

## Audit and provenance

- Paired image IDs, arrivals, and stall windows matched. Every trial used 1,500 distinct images from the tuning partition.
- All 36,000 outcomes and scores were recomputed. Exact run parameters, plan/profile/source hashes, and report checksums matched.
- Zero source execution errors, zero remote attempt errors, zero comparable prediction disagreements, and zero helper-unavailable events.
- Peaks: eight pending requests, eight actual remote attempts, and 12,845,056 combined reserved/retained activation bytes, below the unchanged 16,777,216-byte limit. One serialized local worker remained in use.
- Retained/reserved activations and remote attempts drained to zero after every trial. The Mac helper and its keep-awake child were verified stopped.
- Orin remained in 25 W mode 1 with Wi-Fi power saving off. Maximum sampled CPU temperature was 52.25 C and GPU temperature 52.125 C; five-second samples do not establish that no shorter transient occurred.

Source revision: `2fd92b5`. Controller fingerprint: `354ae355fa4f90540ec0f7cc7c7ce5034a8cbeeb42b241018a4bc526233fc84c`. Plan and profile hashes are recorded in [the decision](../reports/admission-v7/screen/decision.json), with raw archive hashes in [the evidence manifest](../reports/admission-v7/evidence-hashes.json). Raw evidence is preserved under `results/admission-v7-evidence` and on the Jetson. The 35,000-image held-out partition remains untouched.

## Interpretation and next engineering target

Keep local-only as the supported efficient mode at this operating point. Passing the observed service gate makes this configuration eligible for further validation, but does not establish the intended no-service-loss execution-saving benefit. Do not proceed to held-out testing or claim a successful resource-saving controller from this screen.

The next useful engineering comparison is to isolate eager pressure/local-mode draining from per-request deadline reservations. Test whether recovery can wait longer when a per-request schedule still protects all admitted deadlines, retaining the same caps and every-pair service requirement. This is a proposed ablation, not an implemented change or a claim that delaying recovery will work. Freeze any revised configuration prospectively and retain these results. Independent-session and fresh-seed confirmation remain necessary before making broader claims; application reply stalls do not substitute for physical DDIL disconnection/reconnection tests.
