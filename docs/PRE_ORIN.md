# Implementation and remaining hardware gates

The Mac is available as an MPS helper, and the Orin CUDA source is installed.
See JETSON_SETUP.md and VALIDATION.md for hardware-stage evidence. Earlier Windows
CPU checks remain functional evidence only, not a proxy for Orin behavior.

## Implemented foundations

- ResNet18 and ResNet50 stage splits and checkpoint identity checks.
- Single-device warm profiling with raw samples and p50/p95 for full inference,
  prefix, resident suffix, host-to-device suffix, and activation copying/encoding.
- Pure local-only, no-recovery, fixed-timeout, EWMA adaptive-timeout, immediate,
  and deadline-budget trigger rules. Queue-delay estimation is independently tested.
- Thread-safe exactly-once request completion and an activation store with leases
  so terminal requests cannot release state still referenced by active attempts.
- Real isolated-request recovery harness: remote execution races continuation from
  a retained activation; completion/expiry is source-clock based; attempts drain
  for duplicate-work accounting. Helper hooks delay results or disconnect before/
  after execution. These hooks are not equivalent to packet-level outages.
- Metrics with all submissions in the denominator and run-level paired bootstrap.
  J is deliberately null without ground-truth labels; matching a local reference
  is a consistency result, not an accuracy label.
- Reproducible fixed/bursty arrival traces and a randomized 540-run paired core
  plan generator. Planning a run does not execute it.

## Commands

```sh
python -m dart.profile --model resnet50 --device mps --output results/mac-profile.json
python -m dart helper --model resnet50 --device mps --response-delay-ms 1500
python -m dart.recovery --model resnet50 --host 127.0.0.1 --policy deadline --deadline-ms 1000 --margin-ms 100 --image data/test.jpg --output results/recovery.json
```

For Windows-to-Mac tests, start an SSH tunnel and set the source `--port` to the
forwarded local port. Every source/helper pair must use the same model and weights.
Use `--fault-mode disconnect-before` or `disconnect-after` on a dedicated helper
to exercise explicit transport failure. The helper binds only to localhost by
default. Keep the Mac awake during a test with a process-scoped `caffeinate -i`
wrapper; stop it along with the helper afterward.

Run the planner only after appropriate profiling:

```sh
python -m dart.planning --local-rate MEASURED_REQUESTS_PER_SECOND --local-p95-ms MEASURED_MILLISECONDS
```

The values must come from the actual experimental source. Do not freeze the
proposal's load/deadline grid from Windows or Mac measurements.

## Exact limits of the current recovery harness

It runs one request at a time, so queue delay is zero in live tests. It uses a
measured development suffix p95 and explicit margin; none is a hard guarantee.
The separate `dart.queued` prototype implements open-loop arrivals, bounded admission,
a serialized FIFO source executor, queued-job cancellation, and queue-aware trigger
recomputation. It now supports common identity-checked reconnection probes, frozen host-return
profiles, and scheduled TCP outages. `dart.experiment` executes paired plans with
process timeouts, immutable resume checks, and invalid-trial exclusion. See
EXPERIMENT_RUNNER.md. Held-out trial partitions remain to be prepared. Manifest-based labeled development inputs are
available in `dart.queued`; see DATASET.md. No queue-aware performance improvement is claimed.

Cancellation is logical completion/expiry; running attempts are drained. Failed
remote responses leave remote compute unknown rather than counted as zero. The
remote response time is learned only after drain, making this an isolated-request
adaptive-baseline demonstration, not online overloaded serving. A socket timeout
bounds individual I/O phases, not a hard total GPU/driver deadline. Local-only
intentionally avoids offload buffers; all continuation policies share their limit.

## Next work and Orin dependent decisions

1. Initial Orin environment capture, CUDA setup, and local/cross-device correctness
   checks are complete. Verify sustained cooling and memory behavior before final runs.
2. Extend preliminary source profiles to representative inputs and the final Wi-Fi
   transport; choose split, queue limits, and
   justified timing percentiles. Do not intentionally slow local execution.
3. Prepare held-out manifest partitions and validate the integrated runner on the
   actual source GPU. TCP outage execution is implemented; packet-level verification
   remains a separate hardware-stage requirement.
4. Add scoped bidirectional Linux traffic control and verify observed impairment;
   preserve a management path. Application delay hooks do not substitute for it.
5. The labeled ILSVRC2012 validation set is installed on the Mac. Freeze disjoint image IDs and tuning/
   evaluation traces, tune all baselines fairly, and freeze the representative grid.
6. Run paired repetitions and held-out conditions, queue/overhead/margin ablations,
   restart-from-input comparison, and then the shared local-or-split selector.

The current work reduces implementation risk and establishes initial CUDA correctness; it does
not complete the proposal's evaluation or establish a performance advantage.
