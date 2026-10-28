# Feasibility v2 execution status

Completed 28 October 2026: 24 feasibility trials, 24 timeout/stall trials and
10 fresh-seed confirmation trials. All 58 passed integrity checks, covering
14,940 submissions exclusively from the tuning partition. Held-out evaluation
has not started. See [results and next milestone](FEASIBILITY_V2_RESULTS.md).

The layer-2 confirmation reduced source execution work by about 32%, but
completion fell to 98.75% versus local 100%. Current DART settings also lost to
the tuned 120 ms fixed timeout in the stall screen. No configuration is being
promoted to final evaluation on these results. Next: load-aware timing and queue
validation, followed by fair tuning and fresh-seed confirmation.

The failed preflight attempt is preserved separately; it launched no workload
and is not counted as a policy result. Accepted reports, checksums and manifests
are retained on the Jetson and in local ignored raw-evidence archives. Portable
summaries are tracked under `reports/feasibility-v2/`.

Jetson management uses its verified `kaibillings.local` hostname. Wi-Fi power
saving was confirmed off, with the persistent NetworkManager setting disabled.
The temporary Mac helper is stopped after the completed study; restart it with
the current Jetson IP allowlist before another device experiment.
