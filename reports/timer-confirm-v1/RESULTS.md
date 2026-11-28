# Held-out confirmation of reserved recovery timers

Two sessions, four fresh seeds, 2,400 distinct previously unused images, 80 trials, 48,000 submissions. The healthy control and both patterns of disconnects and reply holds use 25 requests/s, 24 seconds, and a 500 ms deadline. Long windows span [8,14) seconds; short windows span [4,6), [10,12), [16,18). Reply holds last 500 ms. Fixed timeout is 264 ms. All arms share the resource caps and all split arms use the reserved dispatcher.

## Per-condition results

Each row pools 2,400 submissions. Efficiency requires preserved service and less Jetson time on every seed. Service compares both timely completions and correct-by-deadline against local-only by seed, including every contiguous phase of TCP interruptions.

| Condition | Policy | Timely | Correct by deadline | Jetson ms/request | Service | Efficiency | Remote wins | Nonwinning suffix ms |
|---|---|---:|---:|---:|---|---|---:|---:|
| healthy | local | 2400 | 1941 | 30.611 | Pass | Reference | 0 | 0.0 |
| healthy | dart-reserved | 2400 | 1941 | 28.294 | Pass | Pass | 1497 | 134.7 |
| healthy | adaptive-reserved | 2400 | 1941 | 28.277 | Pass | Pass | 1507 | 390.8 |
| healthy | fixed-reserved | 2400 | 1941 | 28.250 | Pass | Pass | 1492 | 241.7 |
| disconnect-long | local | 2400 | 1941 | 30.711 | Pass | Reference | 0 | 0.0 |
| disconnect-long | dart-reserved | 2400 | 1941 | 29.280 | Pass | Pass | 1085 | 202.1 |
| disconnect-long | adaptive-reserved | 2400 | 1941 | 29.279 | Pass | Pass | 1103 | 410.0 |
| disconnect-long | fixed-reserved | 2400 | 1941 | 29.491 | Pass | Pass | 1059 | 198.2 |
| disconnect-short | local | 2400 | 1941 | 30.603 | Pass | Reference | 0 | 0.0 |
| disconnect-short | dart-reserved | 2400 | 1941 | 29.263 | Pass | Pass | 1063 | 103.7 |
| disconnect-short | adaptive-reserved | 2400 | 1941 | 29.501 | Pass | Pass | 1042 | 416.7 |
| disconnect-short | fixed-reserved | 2400 | 1941 | 29.324 | Pass | Pass | 1050 | 244.0 |
| stall-long | local | 2400 | 1941 | 30.507 | Pass | Reference | 0 | 0.0 |
| stall-long | dart-reserved | 2399 | 1940 | 29.109 | Fail | Fail | 1138 | 71.6 |
| stall-long | adaptive-reserved | 2399 | 1940 | 29.507 | Fail | Fail | 1102 | 372.8 |
| stall-long | fixed-reserved | 2400 | 1941 | 29.218 | Pass | Pass | 1084 | 288.2 |
| stall-short | local | 2400 | 1941 | 30.725 | Pass | Reference | 0 | 0.0 |
| stall-short | dart-reserved | 2399 | 1940 | 29.668 | Fail | Fail | 1014 | 151.3 |
| stall-short | adaptive-reserved | 2399 | 1940 | 29.469 | Fail | Fail | 1044 | 441.3 |
| stall-short | fixed-reserved | 2400 | 1941 | 29.349 | Pass | Pass | 995 | 273.8 |

## Per-seed differences

Differences from matched local-only in Jetson ms/request. Negative values favor the split policy.

| Condition | Policy | A / 9711 | A / 9712 | B / 9721 | B / 9722 |
|---|---|---:|---:|---:|---:|
| healthy | dart-reserved | -2.161 | -2.372 | -2.031 | -2.704 |
| healthy | adaptive-reserved | -2.200 | -2.177 | -2.479 | -2.480 |
| healthy | fixed-reserved | -1.944 | -2.409 | -2.728 | -2.362 |
| disconnect-long | dart-reserved | -1.191 | -1.635 | -1.573 | -1.326 |
| disconnect-long | adaptive-reserved | -1.603 | -1.444 | -1.536 | -1.143 |
| disconnect-long | fixed-reserved | -1.156 | -0.891 | -1.545 | -1.285 |
| disconnect-short | dart-reserved | -1.267 | -1.742 | -0.952 | -1.397 |
| disconnect-short | adaptive-reserved | -1.158 | -1.319 | -0.717 | -1.211 |
| disconnect-short | fixed-reserved | -1.194 | -1.325 | -1.062 | -1.535 |
| stall-long | dart-reserved | -1.182 | -1.509 | -1.621 | -1.277 |
| stall-long | adaptive-reserved | -0.856 | -1.084 | -0.793 | -1.267 |
| stall-long | fixed-reserved | -1.088 | -1.398 | -1.235 | -1.434 |
| stall-short | dart-reserved | -0.662 | -0.858 | -1.133 | -1.576 |
| stall-short | adaptive-reserved | -0.664 | -1.216 | -1.627 | -1.516 |
| stall-short | fixed-reserved | -2.260 | -0.822 | -0.902 | -1.522 |

## Recovery after TCP interruptions

| Condition | Policy | On-time recoveries / interrupted attempts | Restores with a fresh result | Restoration to first fresh result, ms |
|---|---|---:|---:|---:|
| disconnect-long | dart-reserved | 12/12 | 4/4 | 290.4 to 417.7 |
| disconnect-long | adaptive-reserved | 14/14 | 4/4 | 302.7 to 412.1 |
| disconnect-long | fixed-reserved | 5/6 | 4/4 | 236.2 to 504.5 |
| disconnect-short | dart-reserved | 29/30 | 12/12 | 205.3 to 495.5 |
| disconnect-short | adaptive-reserved | 31/31 | 12/12 | 260.8 to 520.6 |
| disconnect-short | fixed-reserved | 29/29 | 12/12 | 195.4 to 435.6 |

## Audit

All 80 case reports verified against the frozen case plans, ordered image labels, resource checks, raw outcomes, and source execution accounting. Peak usage: 8 pending, 5 actual remote attempts and 11,239,424 activation bytes (10.72 MiB). All audited trials drained reservations and outstanding attempts.

Comparisons missing either gate (phase names are seconds from trial start):
- 9712, stall-long, dart-reserved: service failed in whole; source delta -1.509 ms, 1 rejected, 0 expired.
- 9711, stall-long, adaptive-reserved: service failed in whole; source delta -0.856 ms, 1 rejected, 0 expired.
- 9711, stall-short, dart-reserved: service failed in whole; source delta -0.662 ms, 1 rejected, 0 expired.
- 9722, stall-short, adaptive-reserved: service failed in whole; source delta -1.516 ms, 1 rejected, 0 expired.
