# Admission v5 engineering checkpoint

Update: Mac connectivity was restored. All 24 corrected screen trials completed and were audited. DART prefix reserve 2 and fixed timeout 240 ms passed the service-first screen; adaptive 120 ms is retained as the best available nonqualifying baseline. The frozen 60-trial confirmation uses fresh seeds and common pressure reserve three. The earlier waiting-for-Mac notes below describe the prior interruption.

Implemented shared full-local/cached-suffix capacity fallback and early pending-pressure response, with unchanged request and retained-activation limits. Fixed completed-job closures, consumed result tensors and loop references retaining activation objects after their leases ended.

Validation: a clean full run passed all 63 tests. Real ResNet-50 CUDA checks on the Jetson confirmed prediction agreement and collection of layer-2 and layer-3 host activation objects while completed jobs remained referenced. Peak retained bytes in those single-activation checks were 1,605,632 and 802,816, respectively; both drained to zero. These are lifetime/correctness checks, not throughput or service-loss evidence.

The new calibration and balanced 24-trial screen are frozen under `configs/frozen/orin-loaded-v5/` and `configs/studies/admission-v5/`. The source fingerprint, exact checksums and validation status are in `reports/admission-v5/engineering-status.json`. No corrected v5 performance trials have started and no evaluation images have been used.

The v4 confirmation was stopped for the verified reference-retention defect after 46 indexed complete trials and one interrupted entry. Its raw archive, invalidation record and previous screens are preserved. Their bookkeeping checks are not evidence that actual activation lifetimes were bounded. Do not resume that confirmation or use it as validation of the corrected code.

Current operational blocker: the Mac stopped responding at 192.168.1.163 and MacBook-Pro-3.local; the Jetson also cannot reach its inference port. The user has been asked to keep the lid open and report `ipconfig getifaddr en0`. Jetson remains reachable at 192.168.1.182. No benchmark is running. The helper started on the Mac as PID 10107; inspect its command and listener before restarting or stopping it, since it could not be reached for cleanup.

Once the Mac is available, verify its SSH host identity using the existing alias, inspect the v5 helper log/readiness file, and bind a helper to its current address if necessary. Confirm the current Jetson peer allowlist, 25 W mode and Wi-Fi power saving off. Warm and verify layer-2 split inference, then run the frozen v5 screen with telemetry. Audit all 24 results before choosing candidates. Only if DART passes the service-first gate should `scripts/prepare_admission_v5.py confirmation` freeze the 60-trial fresh-seed confirmation. The method and selection rules are in [ADMISSION_V5.md](ADMISSION_V5.md).

No further research preference is needed for this stage: the user selected no planned service loss, with execution savings secondary. The stated device window ends approximately 1:16 p.m. Eastern on October 28, 2026. If resuming after that window, confirm device availability before starting a long run.
