# Admission v5 engineering checkpoint

The corrected 24-trial screen and 60-trial fresh-seed confirmation are complete and audited: 51,000 tuning submissions. DART **failed** the user's no-planned-service-loss criterion. This is a valid negative confirmation result; do not rerun or replace its unfavorable trials or promote the configuration to held-out evaluation.

DART completed 99.840% of healthy submissions and 98.960% during 500 ms reply stalls on time, versus 100% for local-only in both conditions. It rejected 45/7,500 submissions, with no expirations. During stalls it improved on the tuned fixed timer, but did not demonstrate source execution savings versus local-only. See the [full results](ADMISSION_V5_RESULTS.md) for correct-before-deadline rates and paired intervals.

Implemented shared full-local/cached-suffix capacity fallback and early pending-pressure response, with unchanged request and retained-activation limits. Fixed completed-job closures, consumed result tensors and loop references retaining activation objects after their leases ended.

Validation: 63 tests passed in a clean full run. Real ResNet-50 CUDA checks confirmed prediction agreement and collection of layer-2 and layer-3 host activation objects while completed jobs remained referenced. Confirmation recorded zero source errors, zero prediction disagreements on comparable completed requests, zero helper-unavailable events, and successful cleanup. Observed peaks were eight pending requests, eight outstanding remote attempts and 16,056,320 retained activation bytes. The byte bound excludes model workspace, preloaded inputs and allocator caching.

The v4 confirmation remains invalidated for its verified reference-retention defect, with 46 indexed complete trials and one interrupted entry preserved. Its artifacts and earlier screens are diagnostic evidence. Historical results have not been rewritten.

The frozen v5 configuration, profile and source hashes are in `reports/admission-v5/engineering-status.json`. Raw screen/confirmation archives are retained under `results/admission-v5-evidence/` and on the Jetson; their hashes are recorded in `reports/admission-v5/evidence-hashes.json`. Only calibration and tuning data were used. The 35,000-image held-out evaluation remains untouched.

Measurement finished at approximately 12:44 p.m. Eastern on October 28, 2026. The Mac helper PID 10107 and its keep-awake child PID 10110 were verified stopped. The last verified addresses were Jetson 192.168.1.182 and Mac 192.168.1.163; recheck after any reconnect. No benchmark remains running.

Next is [admission before saturation](ADMISSION_NEXT_STEPS.md), with common policy treatment and unchanged resource limits. This is proposed work, not a validated solution. No further research preference is needed: service preservation remains primary. The original device window ends at 1:16 p.m. Eastern; confirm availability before a later long campaign.

Results and reports were committed and pushed to GitHub and synchronized to the Jetson. The Mac initially became unreachable after helper cleanup. After connectivity was restored, its repository was fast-forwarded cleanly through f9a8184 and this status update, completing report/documentation synchronization. The completed experiment evidence was already retrieved; the interruption did not affect the audited results.
