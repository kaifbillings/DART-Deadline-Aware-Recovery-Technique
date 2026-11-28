# Independent boundary confirmation

240 audited trials. Four seeds across two sessions, 2880 unused held-out images. 153600 submissions. Peak pending, remote, bytes: [8, 5, 11239424].

| Rate | Deadline | Policy | Condition | Service | Both gates | Rejections | Mean Jetson ms |
|---:|---:|---|---|---|---|---:|---:|
| 25 | 500 | local | healthy | True | Reference | 0 | 30.644 |
| 25 | 500 | local | disconnect-long | True | Reference | 0 | 30.644 |
| 25 | 500 | local | disconnect-short | True | Reference | 0 | 30.686 |
| 25 | 500 | local | stall-long | True | Reference | 0 | 30.733 |
| 25 | 500 | local | stall-short | True | Reference | 0 | 30.541 |
| 25 | 500 | dart-reserved | healthy | True | True | 0 | 26.926 |
| 25 | 500 | dart-reserved | disconnect-long | True | True | 0 | 28.599 |
| 25 | 500 | dart-reserved | disconnect-short | True | True | 0 | 28.799 |
| 25 | 500 | dart-reserved | stall-long | False | False | 4 | 28.546 |
| 25 | 500 | dart-reserved | stall-short | False | False | 2 | 28.065 |
| 25 | 500 | adaptive-reserved | healthy | True | True | 0 | 27.052 |
| 25 | 500 | adaptive-reserved | disconnect-long | True | True | 0 | 28.802 |
| 25 | 500 | adaptive-reserved | disconnect-short | True | True | 0 | 28.458 |
| 25 | 500 | adaptive-reserved | stall-long | False | False | 4 | 28.166 |
| 25 | 500 | adaptive-reserved | stall-short | False | False | 1 | 28.565 |
| 25 | 500 | fixed-reserved | healthy | True | True | 0 | 26.878 |
| 25 | 500 | fixed-reserved | disconnect-long | True | True | 0 | 28.436 |
| 25 | 500 | fixed-reserved | disconnect-short | True | True | 0 | 28.225 |
| 25 | 500 | fixed-reserved | stall-long | True | True | 0 | 28.026 |
| 25 | 500 | fixed-reserved | stall-short | True | True | 0 | 28.253 |
| 30 | 500 | local | healthy | True | Reference | 0 | 26.207 |
| 30 | 500 | local | disconnect-long | True | Reference | 0 | 26.147 |
| 30 | 500 | local | disconnect-short | True | Reference | 0 | 26.217 |
| 30 | 500 | local | stall-long | True | Reference | 0 | 26.162 |
| 30 | 500 | local | stall-short | True | Reference | 0 | 26.142 |
| 30 | 500 | dart-reserved | healthy | True | False | 0 | 27.946 |
| 30 | 500 | dart-reserved | disconnect-long | True | False | 0 | 27.959 |
| 30 | 500 | dart-reserved | disconnect-short | True | False | 0 | 27.663 |
| 30 | 500 | dart-reserved | stall-long | False | False | 2 | 28.254 |
| 30 | 500 | dart-reserved | stall-short | True | False | 0 | 28.245 |
| 30 | 500 | adaptive-reserved | healthy | True | False | 0 | 27.947 |
| 30 | 500 | adaptive-reserved | disconnect-long | True | False | 0 | 27.578 |
| 30 | 500 | adaptive-reserved | disconnect-short | True | False | 0 | 27.797 |
| 30 | 500 | adaptive-reserved | stall-long | False | False | 4 | 28.060 |
| 30 | 500 | adaptive-reserved | stall-short | False | False | 2 | 28.207 |
| 30 | 500 | fixed-reserved | healthy | True | False | 0 | 27.699 |
| 30 | 500 | fixed-reserved | disconnect-long | True | False | 0 | 27.680 |
| 30 | 500 | fixed-reserved | disconnect-short | False | False | 1 | 27.899 |
| 30 | 500 | fixed-reserved | stall-long | True | False | 0 | 28.049 |
| 30 | 500 | fixed-reserved | stall-short | True | False | 0 | 28.324 |
| 25 | 400 | local | healthy | True | Reference | 0 | 30.747 |
| 25 | 400 | local | disconnect-long | True | Reference | 0 | 30.676 |
| 25 | 400 | local | disconnect-short | True | Reference | 0 | 30.700 |
| 25 | 400 | local | stall-long | True | Reference | 0 | 30.774 |
| 25 | 400 | local | stall-short | True | Reference | 0 | 30.646 |
| 25 | 400 | dart-reserved | healthy | True | True | 0 | 28.388 |
| 25 | 400 | dart-reserved | disconnect-long | True | True | 0 | 29.446 |
| 25 | 400 | dart-reserved | disconnect-short | True | True | 0 | 29.204 |
| 25 | 400 | dart-reserved | stall-long | False | False | 1 | 29.077 |
| 25 | 400 | dart-reserved | stall-short | False | False | 1 | 28.841 |
| 25 | 400 | adaptive-reserved | healthy | False | False | 3 | 28.190 |
| 25 | 400 | adaptive-reserved | disconnect-long | True | True | 0 | 29.415 |
| 25 | 400 | adaptive-reserved | disconnect-short | False | False | 2 | 29.526 |
| 25 | 400 | adaptive-reserved | stall-long | True | True | 0 | 28.331 |
| 25 | 400 | adaptive-reserved | stall-short | False | False | 1 | 28.811 |
| 25 | 400 | fixed-reserved | healthy | False | False | 1 | 27.990 |
| 25 | 400 | fixed-reserved | disconnect-long | False | False | 1 | 29.169 |
| 25 | 400 | fixed-reserved | disconnect-short | False | False | 1 | 29.193 |
| 25 | 400 | fixed-reserved | stall-long | False | False | 2 | 28.992 |
| 25 | 400 | fixed-reserved | stall-short | False | False | 1 | 28.387 |
