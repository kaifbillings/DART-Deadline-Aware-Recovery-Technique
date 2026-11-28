# Local validation record

Validated on 2026-11-26. No new hardware measurements were launched.

- The three frozen measurement runners and source implementation matched their
  recorded digests. Existing protocol and image-manifest files were preserved.
- The analysis regenerated Tables I–III, all 180 paired seed differences, the
  portrait and landscape versions of Figure 1, and the request-195 timeline.
- The reproduced pass matrix was 3/3/5, 0/0/0 and 3/2/0 for DART/adaptive/fixed
  at the three published operating points.
- The raw audit processed all 368 trials: 48 initial, 80 timer-confirmation,
  and 240 boundary-confirmation trials. All archive checksums matched.
- Raw service scores, phase scores, source work, frozen settings, image/label
  order, trial hashes and drained resource counters matched the decision records.
- Maximum pending requests, actual remote requests and committed activation
  bytes were 8, 5 and 11,239,424, within 8, 8 and 16,777,216 respectively.
- The request-195 excerpt matched its original complete report and report digest.
- Four analysis tests passed, including phase-specific loss, favorable execution
  with failed service, and rejection of missing seed coverage.
- The source ZIP was unpacked into a separate directory and the hardware-free
  table regeneration passed without relying on the original ignored results tree.

The analysis was tested with Python 3.12.14 from the local authoring runtime,
NumPy 2.5.5 and Matplotlib 3.11.2. A fresh pip installation of the analysis
dependencies was not provisioned by this packaging pass. Device framework
versions are historical records, not newly reinstalled or retested here.

See `manifest.json` for exact packaged file and raw archive checksums. This
validation establishes consistency of the packaged evidence, not independent
hardware replication, statistical population guarantees or public availability.
