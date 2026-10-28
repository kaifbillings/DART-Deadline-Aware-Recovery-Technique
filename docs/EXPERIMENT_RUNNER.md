# Reconnection and repeatable development experiments

For the measured Orin/Mac configuration, use the checksummed settings in
`configs/frozen/orin-mac-wifi-v1/` and follow [the frozen protocol](FROZEN_PROTOCOL.md).
The generic defaults and synthetic-profile examples below remain development tools.

`dart.experiment` runs the paired plans produced by `dart.planning`. Each trial
uses a fresh child process, one immutable timing profile, the exact planned
arrival offsets, and the same loopback TCP proxy. A healthy trial uses the proxy
with no outage intervals, so comparison paths have the same extra hop.

## Helper availability and reentry

The helper supports an identity-checked health message with a unique echoed nonce
and a process instance ID. The source probes independently of inference results
using the same interval and timeout for every policy (defaults 250 ms and 200 ms).
One failed probe marks the helper unavailable; one validated successful probe
reopens offloading. A new instance ID records helper restart. This tests service
reachability and matching weights, not GPU capacity or guaranteed completion.

Each arrival snapshots availability. Requests that arrive during unavailability
do not offload or replay on recovery. Recovery policies continue locally from
their prefix activation; no-recovery requests can expire. Existing remote
attempts retain their original identity and deadline. Late results cannot overwrite
a terminal request. A successful reconnect only affects future arrivals.

Probe events, generation numbers, probe timings, and per-arrival availability
snapshots are saved. Probe timeout adds detection delay. Fixed polling can miss
very short interruptions; explicit inference failures still trigger recovery for
that request. Health probes consume connection slots and network work. Do not
equate an availability event with the exact physical outage boundary.

## Frozen timing profiles

Generate a new profile on the actual source environment:

```sh
python -m dart.profile --model resnet50 --device cpu --output results/source-profile.json
```

Use `--device mps` on the Mac and, later, `--device cuda` on the Orin. The new
`host_return_v1` contract includes return-to-host in full/prefix/suffix costs,
matching the queued runner. It includes activation reload in host suffix timing.
Older profiles must be regenerated. Loading checks the checkpoint identity,
hostname, backend, platform/runtime versions, precision and CPU thread count.
The runner warms all paths without re-estimating costs inside individual trials.
Synthetic warm profiles support development; representative calibration and
thermal monitoring remain necessary before final research runs.

## Run a plan

Start the matching helper on the Mac (or locally for functional testing):

```sh
python -m dart helper --model resnet50 --device mps --port 50051
```

Generate the plan using the measured source service rate and local p95. For an
existing plan, execute one complete six-policy block first:

```sh
python -m dart.experiment --plan results/core-plan.json --profile results/source-profile.json --output-dir results/pilot-01 --model resnet50 --device cpu --host 127.0.0.1 --port 50052 --max-blocks 1
```

Here port 50052 assumes an existing SSH tunnel to the Mac. For labeled trials,
add `--manifest PATH/validation_manifest.json --dataset-root PATH/imagenet
--max-images 32`. All policies in a block use the same seed and image subset.
This subset cycles when there are more arrivals than selected images. Current
inputs preload before the arrival clock starts. Never interpret a small repeated
subset as full-corpus accuracy. Freeze disjoint development/evaluation subsets
before tuning or publishing results.

The planner's default grid remains 540 runs. `--max-blocks` restricts development
work without splitting paired blocks. It does not create five independent runs
when set to one. There is no automatic selection of scientifically sufficient
conditions. Baseline tuning budgets and final condition selection remain research
decisions.

## Faults and process boundaries

The proxy closes existing data connections and rejects new ones during planned
intervals. Both directions and health messages traverse it. Intervals use the
same source monotonic origin as scheduled arrivals. Overlapping intervals merge;
actual transition offsets are logged. This is real TCP interruption at an
application proxy, not packet-level loss, bandwidth restriction, radio denial,
or `tc netem`. No host firewall or management-network setting is changed.

Before every trial the runner waits for the helper to report no other active
connections/work. Use a dedicated helper; other users can prevent this gate.
The child normally drains local and remote attempts. `--trial-timeout` is a hard
process limit covering setup, warm-up, execution and drain. A child that exceeds
it is killed, marked invalid, and stops the experiment. It is never assigned a
scientific zero score. Missing remote replies still leave remote compute unknown.
An unavailable helper at trial startup also stops the experiment rather than
silently turning an intended healthy trial into a local-only run. The child also
requires its own initial probe through the trial proxy to succeed before starting
arrivals; a successful earlier parent preflight is insufficient.

## Outputs and resume

The output directory must be new. It contains configuration hashes, exact trial
inputs, per-attempt logs/reports, an atomic progress index, and a summary. Re-run
the same command with `--resume` to skip completed reports after checksum checks.
The plan, profile, manifest, source files, interpreter version and settings must
match. Changed inputs require a new output directory. Failed/interrupted attempts
keep their files and retries get a new attempt number. Do not run two writers
against the same output directory concurrently.

Summaries exclude incomplete paired blocks from confidence intervals and separate
conditions by scenario, offered-load fraction and deadline. They use independent
paired run scores, never individual requests as bootstrap units. Comparisons with
fewer than five paired runs are marked below the proposal's repetition minimum.
Unlabeled inputs leave J null. A completed development run establishes pipeline
behavior, not a performance advantage.

## Automated functional check

```sh
python scripts/experiment_smoke.py --profile results/source-profile.json --model resnet50 --weights pretrained --output-dir results/runner-smoke
```

This starts and cleans up a CPU helper, executes six policies in healthy and
interrupted conditions, checks accounting/reentry/activation release, and confirms
that resume leaves completed reports unchanged. It is a same-host test only.
