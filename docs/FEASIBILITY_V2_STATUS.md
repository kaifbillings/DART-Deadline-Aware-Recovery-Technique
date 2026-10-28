# Feasibility v2 execution status

Implementation and prospective plans are ready. No new valid device performance
trial has completed yet, and no held-out evaluation images have been used.

- 24 feasibility cases compare local-only with all three splits at 10/25/40
  arrivals per second and 150/500 ms deadlines.
- 24 healthy/stall tuning cases give fixed, adaptive and DART policies three
  candidates each, with local/no-recovery/immediate controls.
- Work accounting includes late prefix/local work, queue waits, cancelled jobs,
  reported helper execution, unknown helper attempts, and activation payload.
- Adaptive initialization tuning now learns observed successful late replies,
  including replies arriving after a local winner.
- Startup readiness uses the configured calibrated health timeout.

The first attempted screen stopped at helper preflight before any child trial
or workload was launched. Its index is retained on the Jetson under
`results/feasibility-v2-screen/`; it is infrastructure failure, not a policy score.
Use a NEW output directory for the corrected implementation, for example
`results/feasibility-v2-screen-r2`, because the source fingerprint changed before
any valid measurements. The plans were updated before any accepted trial.

Management access to the Jetson was recovered using `kaibillings.local`, checked
against its previously trusted SSH host key. Its Wi-Fi power saving was off and
power mode remained 25 W. The NetworkManager profile still reported its default
power-saving setting when last checked, so a persistent change was requested
from the user. The Mac then stopped responding at its known address and its
recorded hostname did not resolve. Both devices must be reachable before resuming;
update the helper source-IP allowlist to the current Jetson address.

A temporary helper was launched on the Mac with a 500 ms maximum response hold.
Its stop/start state must be checked on reconnection; do not launch duplicate
listeners. Run the feasibility screen first and inspect complete paired blocks,
then run the timeout/stall screen. Confirm any apparent benefit with longer,
fresh-seed paired runs before a final configuration or performance claim.
