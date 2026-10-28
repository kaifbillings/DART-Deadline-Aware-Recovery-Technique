# Feasibility and recovery-timing study v2

This is a tuning-only decision study following the unfavorable v1 calibration.
The 35,000 evaluation images and v1 artifacts remain unchanged. The historical
v1 settings bind to their original implementation: check out revision 4350f72 to
reproduce that freeze. They must not silently authorize this changed controller.

## Prospective screen

`configs/studies/feasibility-v2/feasibility.json` specifies 24 ten-second trials:
10, 25 and 40 arrivals/s; deadlines 150 and 500 ms; local-only and split-only
execution at each of layer1, layer2 and layer3. Split-only means no application
recovery. All variants within a condition share seed 3000, images and arrival
phase. Order is randomized. The source retains the existing 25 W mode, FP32
ResNet-50, FIFO worker, eight live-request limit and 16 MiB activation budget.
Larger activations can hit that common memory limit sooner; report this as a
resource constraint, not an implementation failure. No source throttling is used.

This short one-seed screen locates candidate operating regions; it does not
establish sustainable capacity or statistical superiority. A promising condition
must be confirmed with longer runs and at least five fresh paired seeds. A
compute-saving claim requires comparable timely-correct performance: fewer
executed jobs caused by rejection or expiry are not useful efficiency gains.
Report local-only dominance whenever present. Do not select the final test grid
using held-out outcomes.

## Equal-budget timeout and stall screen

`timeout-stalls.json` specifies 24 six-second trials at 10 requests/s and a
250 ms deadline, using calibration-selected layer3 and seed 4000. Healthy and
response-stall conditions each include local, no-recovery, immediate recovery,
three fixed timeouts (20/60/120 ms), three adaptive initial means (20/60/120 ms),
and three DART margins (0.18/5/15 ms). The adaptive alpha and multiplier remain
0.2 and 4; this searches initialization, not every possible adaptive algorithm.
Each tunable family receives the same number of candidate trials. Compare average
J across the two equally sized conditions first, then source execution per
submission as a secondary descriptive measure. A selection needs fresh-seed
confirmation before any performance claim or final freeze.

For arrivals in [1,4) seconds, the helper computes the suffix and holds its reply
for 500 ms. The selection uses each request's planned arrival offset, so all
policies target the same cohort. Sockets remain open and health requests are
answered normally. This is a response stall, not a helper GPU pause, radio outage,
packet blackhole or full DDIL model. Enabled holds are explicitly bounded by the
helper's `--max-response-hold-ms 500` option; the default rejects requested holds.
Fixed schedules and delays remain policy independent. Actual waiting connections
can consume the common limits and must remain in the accounting.

## Fairness and instrumentation

The adaptive baseline now learns every observed successful remote reply when it
arrives, including replies arriving after local completion. Previously those
late observations were omitted. Failed/no-response attempts do not get invented
latencies. No result arriving in the future is used to make an earlier decision.

Reports include all completed prefix/full/continuation durations, including
late/losing work, queue wait, cancelled local jobs, submitted activation payload
bytes, reported helper computation and counts of unknown helper attempts.
Execution durations include host returns: they are not pure GPU utilization or
energy. Payload excludes protocol framing and TCP retransmissions. A continuation
with an observed timely remote result is a hindsight redundancy diagnostic,
not proof that a causal controller could have avoided it. Compare source work
at matched timely-correct performance, not just a smaller raw work total.

## Execution and stop conditions

The study runner checks tuning-purpose manifests, content hashes, source hashes,
trial accounting, image provenance and activation cleanup. Each child has a hard
180-second limit. Infrastructure failures stop the screen and remain invalid,
never zero-scoring observations. Resume requires unchanged inputs, implementation
and configuration and verifies completed report hashes. Cases run sequentially;
never benchmark while another workload is using either device.

```sh
python -m dart.study run --profile configs/frozen/orin-mac-wifi-v1/profile.json --manifest configs/frozen/imagenet-partitions-v1/tuning.json --plan configs/studies/feasibility-v2/feasibility.json --host MAC_WIFI_IP --output-dir results/feasibility-v2-screen
python -m dart.study run --profile configs/frozen/orin-mac-wifi-v1/profile.json --manifest configs/frozen/imagenet-partitions-v1/tuning.json --plan configs/studies/feasibility-v2/timeout-stalls.json --host MAC_WIFI_IP --output-dir results/feasibility-v2-stalls
```

Use the Jetson's verified mDNS hostname for management SSH when DHCP changes.
The inference helper's source-IP allowlist still needs the current address.
Wi-Fi power saving must remain off; a persistent NetworkManager profile setting
avoids relying only on the temporary interface command. Changing address alone
does not prove DHCP caused the preceding link interruption. Preserve failed
runs and investigate reassociation separately.

Decision after screening: confirm any useful collaborative region with new seeds;
otherwise retain the deployment as a negative operating point and narrow claims
to recovery costs and limitations. Do not begin the 540-run held-out evaluation,
add early exits/detection, or purchase hardware to manufacture a favorable result.

## Prospective confirmation after the initial screen

The completed screen identified layer2 at 25 requests/s and a 500 ms deadline as
a candidate with equal observed timely/J performance and lower source execution
work. `confirmation.json` now specifies five fresh paired seeds (5000-5004),
30 seconds per trial, local-only versus split-only layer2, randomized order
within pairs. Each trial uses 750 distinct tuning images; the preloading cap is
800 to accommodate the longer duration. All other resource limits remain fixed.
This selection used only exploratory tuning results; the confirmation plan was
written before its trials. It does not confirm DART recovery-policy superiority.
