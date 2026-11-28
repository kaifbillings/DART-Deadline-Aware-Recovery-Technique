"""Open-loop source prototype with one serialized local execution worker.

Use for functional stress tests until hardware/data/fault calibration is frozen.
Deadlines include scheduled-arrival lag. Each request opens its own helper socket.
"""
import argparse
import asyncio
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import time
import uuid
import math
import json
from pathlib import Path
from .connectivity import HelperHealth
from .faults import DisconnectProxy

from .admission import EarlyAdmission, capacity_fallback_enabled, can_finish_local
from .scheduling import Operation, forecast
from .analysis import score
from .work_metrics import summarize as work_summary
from .lifecycle import Registry, ActivationStore
from .models import SplitResNet
from .planning import arrivals
from .policies import POLICIES, AdaptiveTimeout, queue_delay, trigger_at
from .profile import measure
from .recovery import remote_attempt
from .runtime import configure, device_for, manifest, sync, write_json, file_hash


@dataclass
class Job:
    future: object
    fn: object
    cost: float
    finalize: object = None
    cancelled: bool = False
    started: float | None = None
    submitted: float | None = None
    dispatched: float | None = None
    request_id: str | None = None
    stage: str | None = None
    deadline: float | None = None


class LocalQueue:
    def __init__(self):
        self.queue = asyncio.Queue()
        self.waiting = []
        self.active = None
        self.executor = ThreadPoolExecutor(max_workers=1)
        self.select_next = None

    def submit(self, fn, cost, finalize=None, *, request_id=None, stage=None, deadline=None):
        job = Job(asyncio.get_running_loop().create_future(), fn, cost, finalize,
                  submitted=time.perf_counter(), request_id=request_id, stage=stage, deadline=deadline)
        self.waiting.append(job)
        self.queue.put_nowait(job)
        return job

    def estimate(self):
        active = self.active
        return queue_delay(active.cost if active else 0,
                           max(0, time.perf_counter() - active.started) if active and active.started is not None else 0,
                           [j.cost for j in self.waiting if not j.cancelled])

    @staticmethod
    def execute(job):
        start = time.perf_counter()
        job.started = start
        value = job.fn()
        return {"value": value, "started": start, "ended": time.perf_counter(), "queued_at": job.submitted, "dispatched": job.dispatched,
                "dispatch_delay_ms": (start - job.dispatched) * 1000}

    async def worker(self):
        while True:
            job = await self.queue.get()
            if job is None:
                self.queue.task_done()
                return
            if self.select_next is not None:
                # Queue entries are one notification per submitted job. A scheduler
                # may choose a different waiting job; task_done still balances one.
                job = await self.select_next()
            self.waiting.remove(job)
            try:
                if job.cancelled:
                    job.future.set_result({"skipped": True})
                else:
                    job.dispatched = time.perf_counter()
                    self.active = job
                    result = await asyncio.get_running_loop().run_in_executor(self.executor, self.execute, job)
                    job.future.set_result(result)
            except Exception as exc:
                job.future.set_result({"error": str(exc)})
            finally:
                self.active = None
                # Completed/cancelled jobs stay in request records. Do not let their
                # closures retain activation storage after its lease is released.
                job.fn = None
                finalize, job.finalize = job.finalize, None
                try:
                    if finalize:
                        finalize()
                finally:
                    finalize = None
                    self.queue.task_done()

    def cancel_queued(self, job):
        if job is not None and job.dispatched is None:
            job.cancelled = True


async def execute(args, model, costs, inputs, labels=None, image_ids=None):
    offsets = getattr(args, "arrival_offsets", None)
    if offsets is None:
        offsets = arrivals(args.rate, args.duration, args.seed, args.arrivals)
    if (not inputs or len(offsets) > 1_000_000
            or any(not math.isfinite(t) or t < 0 or t >= args.duration for t in offsets)
            or list(offsets) != sorted(offsets)
            or any(k not in costs or not math.isfinite(costs[k]) or costs[k] <= 0 for k in ("full", "prefix", "suffix"))
            or (labels is not None and len(labels) != len(inputs))
            or (image_ids is not None and len(image_ids) != len(inputs))):
        raise ValueError("Invalid trace, input lengths, or timing costs")
    reserve_slots = getattr(args, "pressure_reserve_slots", 0)
    if (not isinstance(reserve_slots, int) or reserve_slots < 0
            or (reserve_slots and (reserve_slots >= args.max_live
                or getattr(args, "capacity_fallback", "reject") != "local"))):
        raise ValueError("Pressure reserve must be an integer below max-live and requires local capacity fallback")
    early_slots = getattr(args, "early_admission_reserve_slots", 0)
    scheduling = getattr(args, 'admission_scheduling', 'aggregate')
    if scheduling not in ('aggregate', 'per_request') or (scheduling == 'per_request' and not early_slots):
        raise ValueError('Per-request scheduling requires early admission')
    recovery_dispatch = getattr(args, 'recovery_dispatch', 'eager')
    if recovery_dispatch not in ('eager', 'reserved') or (recovery_dispatch == 'reserved' and scheduling != 'per_request'):
        raise ValueError('Reserved recovery dispatch requires per-request scheduling')
    if type(early_slots) is not int or early_slots < 0:
        raise ValueError('Invalid early admission thresholds')
    if early_slots:
        EarlyAdmission(args.max_live, early_slots, getattr(args, 'admission_resume_pending', 1))
        if getattr(args, 'capacity_fallback', 'reject') != 'local':
            raise ValueError('Early admission requires local capacity fallback')
        if type(costs.get('activation_bytes')) is not int or costs['activation_bytes'] <= 0:
            raise ValueError('Early admission requires measured activation bytes')
    proxy = None
    host, port = args.host, args.port
    if getattr(args, "fault_intervals", None) is not None:
        proxy = DisconnectProxy(host, port, args.fault_intervals, args.transport_timeout)
        port = await proxy.start()
        host = "127.0.0.1"
    health = HelperHealth(host, port, model.identity,
                          getattr(args, "health_interval", .25), getattr(args, "health_timeout", .2))
    try:
        await health.start()
        if getattr(args, "trial", None) and not health.available:
            raise ValueError("Trial requires a successful initial helper probe before arrivals")
        return await _execute(args, model, costs, inputs, labels, image_ids, offsets, health, proxy, host, port)
    finally:
        await health.close()
        if proxy:
            await proxy.close()


async def _execute(args, model, costs, inputs, labels, image_ids, offsets, health, proxy, host, port):
    # Git/environment collection must not block the event loop servicing the proxy.
    environment = await asyncio.to_thread(manifest, model.device)
    capacity_fallback = capacity_fallback_enabled(args.policy, getattr(args, "capacity_fallback", "reject"))
    early = (EarlyAdmission(args.max_live, args.early_admission_reserve_slots,
                           getattr(args, 'admission_resume_pending', 1))
             if capacity_fallback and getattr(args, 'early_admission_reserve_slots', 0) else None)
    scheduled = early is not None and getattr(args, 'admission_scheduling', 'aggregate') == 'per_request'
    reserved_recovery = scheduled and getattr(args, 'recovery_dispatch', 'eager') == 'reserved'
    local = LocalQueue()
    worker = asyncio.create_task(local.worker())
    net_pool = ThreadPoolExecutor(max_workers=args.max_live)
    try:
        registry = Registry()
        store = ActivationStore(args.activation_limit_bytes)
        estimator = AdaptiveTimeout(mean=args.fixed_ms / 1000, deviation=0)
        adaptive_observations = 0
        states = []
        live_states = {}
        pending = 0
        pending_peak = 0
        start = time.perf_counter()
        run_id = str(uuid.uuid4())
        if proxy:
            proxy.arm(start)
        # Network jobs may outlive requests. Their leases continue counting toward limits.
        remote_tasks = []
        remote_live = 0
        remote_peak = 0
        dispatch_history = []

        async def remote_call(key, tensor, metadata):
            nonlocal remote_live, adaptive_observations
            try:
                result = await asyncio.get_running_loop().run_in_executor(
                    net_pool, remote_attempt, host, port, args.transport_timeout, metadata, tensor)
                # A late successful reply is observed evidence even if local won.
                if result.get("prediction") is not None and not result.get("error"):
                    estimator.observe(result["ended"] - states[int(key)]["offload"])
                    adaptive_observations += 1
                return result
            finally:
                remote_live -= 1
                store.release(key)

        def local_budget(deadline, compute):
            budget = dict(now=time.perf_counter(), deadline=deadline,
                queue=local.estimate(), compute=compute,
                overhead=getattr(args, "overhead_ms", 0) / 1000,
                guard=getattr(args, "guard_ms", 2) / 1000)
            return dict(budget, feasible=can_finish_local(**budget))

        def schedule_snapshot(extra=(), first=None):
            now = time.perf_counter()
            operations = []
            for state in live_states.values():
                if state['terminal']:
                    continue
                for path in ('prefix', 'local'):
                    job = state[path]
                    if job and not job.future.done() and not job.cancelled and job is not local.active:
                        operations.append(Operation(state['key'], job.stage, job.cost, state['record']['deadline']))
                # Reserve a continuation even while its prefix is queued/running.
                # The EDF order puts that prefix before its same-deadline suffix.
                if state['local'] is None and (state['prefix'] is not None or state['owner']):
                    operations.append(Operation(state['key'], 'suffix', costs['suffix'], state['record']['deadline']))
            active = None
            overrun = False
            if local.active is not None:
                job = local.active
                elapsed = 0 if job.started is None else max(0, now-job.started)
                overrun = elapsed > job.cost
                state = states[int(job.request_id)]
                deadline = None if state['terminal'] else job.deadline
                active = Operation(job.request_id, job.stage, max(0, job.cost-elapsed), deadline)
            result = forecast(now, operations + list(extra), active=active, first=first,
                              overhead=getattr(args, 'overhead_ms', 0)/1000,
                              guard=getattr(args, 'guard_ms', 2)/1000)
            result['active_budget_overrun'] = overrun
            return result

        def policy_when(state):
            return trigger_at(args.policy, offload=state['offload'], deadline=state['record']['deadline'],
                queue=local.estimate(), suffix=costs['suffix'], margin=args.margin_ms/1000,
                arrival_reserve=getattr(args, 'arrival_reserve_prefixes', 0)*costs['prefix'],
                fixed=args.fixed_ms/1000, adaptive=estimator.timeout,
                overhead=getattr(args, 'overhead_ms', 0)/1000,
                guard=getattr(args, 'guard_ms', 2)/1000, transport_failed=state['failed'])

        def materialize_recovery(state, reason):
            if (not state['owner'] or state['local'] is not None or state['terminal']
                    or registry.requests[state['key']].status != 'pending'
                    or (state['remote'] is not None and state['remote'].done() and 'remote' not in state['consumed'])):
                return False
            key, record = state['key'], state['record']
            now, when = time.perf_counter(), policy_when(state)
            planned = when if reason == 'policy_timer' else now
            record.update(recovery_trigger_reason=reason, policy_trigger=when,
                          pending_at_recovery=pending, planned_trigger=planned,
                          actual_trigger=now, trigger_lateness_ms=max(0, now-planned)*1000)
            record['queue_samples'].append(dict(time=now, estimate=local.estimate(),
                arrival_reserve_seconds=getattr(args, 'arrival_reserve_prefixes', 0)*costs['prefix']))
            state['local_kind'] = 'suffix_recovery'
            tensor = store.acquire(key)
            state['local'] = local.submit(lambda tensor=tensor: model.suffix(tensor, args.split).cpu(),
                costs['suffix'], lambda key=key: store.release(key),
                request_id=key, stage='suffix', deadline=record['deadline'])
            return True

        async def select_scheduled_job():
            while True:
                cancelled = next((job for job in local.waiting if job.cancelled), None)
                if cancelled is not None:
                    return cancelled
                plan = schedule_snapshot()
                if not plan['steps']:
                    raise RuntimeError('Waiting job missing from completion schedule')
                first = plan['steps'][0]
                key = (first['request_id'], first['stage'])
                job = next((j for j in local.waiting if (j.request_id, j.stage) == key), None)
                reason = 'earliest_deadline'
                if job is None:
                    state = states[int(first['request_id'])]
                    # A prefix result may be awaiting consumption by the main loop.
                    if state['owner'] and state['local'] is None:
                        if (early.local_mode and not reserved_recovery) or time.perf_counter() >= policy_when(state):
                            if materialize_recovery(state, 'scheduled_drain' if early.local_mode and not reserved_recovery else 'policy_timer'):
                                continue
                        candidates = sorted((j for j in local.waiting if not j.cancelled),
                            key=lambda j: (j.deadline, j.request_id, j.stage))
                        if candidates:
                            candidate = candidates[0]
                            proposed = schedule_snapshot(first=(candidate.request_id, candidate.stage))
                            if proposed['feasible']:
                                job, plan, reason = candidate, proposed, 'fits_before_reserved_recovery'
                            elif materialize_recovery(state, 'deadline_reservation'):
                                continue
                    if job is None:
                        await asyncio.sleep(.001)
                        continue
                step = next(s for s in plan['steps'] if (s['request_id'], s['stage']) == (job.request_id, job.stage))
                dispatch_history.append(dict(step, decision_time=plan['now'],
                    forecast_feasible=plan['feasible'], reason=reason,
                    active_budget_overrun=plan['active_budget_overrun']))
                return job

        if scheduled:
            local.select_next = select_scheduled_job

        async def generate():
            nonlocal pending, pending_peak
            for i, offset in enumerate(offsets):
                await asyncio.sleep(max(0, start + offset - time.perf_counter()))
                key = str(i)
                arrival = start + offset
                deadline = arrival + args.deadline_ms / 1000
                full_capacity = capacity_fallback and remote_live >= args.max_live
                rejection = "pending_limit" if pending >= args.max_live else None
                admission = None
                if early and rejection is None:
                    # No await between this snapshot, reservation, and queue submission.
                    # Prefix jobs already count in queue; add only their future suffix.
                    debt_states = [s for s in states if not s['terminal'] and s['local'] is None
                                   and (s['prefix'] is not None or s['owner'])]
                    debt = len(debt_states) * costs['suffix']
                    protect_deadline = min([deadline] + [s['record']['deadline'] for s in states if not s['terminal']])
                    budget = dict(now=time.perf_counter(), deadline=protect_deadline,
                                  queue=local.estimate() + debt,
                                  overhead=getattr(args, 'overhead_ms', 0) / 1000,
                                  guard=getattr(args, 'guard_ms', 2) / 1000)
                    split_ok = can_finish_local(**budget, compute=costs['prefix'] + costs['suffix'])
                    full_ok = can_finish_local(**budget, compute=costs['full'])
                    split_schedule = full_schedule = None
                    if scheduled:
                        split_schedule = schedule_snapshot((Operation(key, 'prefix', costs['prefix'], deadline),
                                                            Operation(key, 'suffix', costs['suffix'], deadline)))
                        full_schedule = schedule_snapshot((Operation(key, 'full', costs['full'], deadline),))
                        split_ok, full_ok = split_schedule['feasible'], full_schedule['feasible']
                    remote_committed = remote_live + len(store.reservations)
                    fits = store.used + store.reserved + costs['activation_bytes'] <= store.limit
                    admission = early.decide(pending=pending, remote_committed=remote_committed,
                        helper_available=health.available, activation_fits=fits,
                        split_feasible=split_ok, full_feasible=full_ok)
                    admission.update(time=budget['now'], pending=pending, remote_live=remote_live,
                        remote_committed=remote_committed, activation_used=store.used,
                        activation_reserved=store.reserved, activation_required=costs['activation_bytes'],
                        activation_limit=store.limit, helper_available=health.available,
                        queue_seconds=budget['queue'] - debt, recovery_debt_seconds=debt,
                        recovery_debt_request_ids=[s['key'] for s in debt_states],
                        budget_seconds=budget, split_feasible=split_ok, full_feasible=full_ok,
                        split_compute_seconds=costs['prefix'] + costs['suffix'], full_compute_seconds=costs['full'])
                    if scheduled:
                        # Keep the old aggregate calculation as diagnostic data only.
                        admission.update(scheduling='per_request', aggregate_budget_diagnostic_only=True,
                                         split_schedule=split_schedule, full_schedule=full_schedule)
                    full_capacity = admission['route'] == 'local'
                    if admission['route'] == 'reject':
                        rejection = 'admission_completion_budget'
                    elif admission['route'] == 'split':
                        if not store.reserve(key, costs['activation_bytes']):
                            raise RuntimeError('Atomic admission reservation failed')
                capacity_budget = local_budget(deadline, costs["full"]) if rejection is None and full_capacity and not scheduled else None
                if capacity_budget is not None and not capacity_budget["feasible"]:
                    rejection = "capacity_deadline_budget"
                admitted = rejection is None
                registry.submit(key, deadline, admitted)
                record = {"request_id": key, "arrival": arrival, "actual_submission": time.perf_counter(),
                          "deadline": deadline,
                          "label": labels[i % len(inputs)] if labels is not None else args.label,
                          "image_id": image_ids[i % len(inputs)] if image_ids is not None else args.image if hasattr(args, "image") else None,
                          "pending_at_arrival": pending, "remote_live_at_arrival": remote_live,
                          "activation_bytes_at_arrival": store.used,
                          "helper_available_at_arrival": health.available, "helper_generation": health.generation,
                          "attempts": [], "queue_samples": []}
                state = {"key": key, "record": record, "prefix": None, "local": None,
                         "remote": None, "owner": False, "terminal": not admitted, "local_kind": None,
                         "consumed": set(), "failed": False}
                if capacity_budget is not None:
                    record["capacity_budget_seconds"] = capacity_budget
                states.append(state)
                if admission is not None:
                    record['early_admission'] = admission
                if not admitted:
                    record["rejection_reason"] = rejection
                    continue
                pending += 1
                live_states[key] = state
                pending_peak = max(pending_peak, pending)
                x = inputs[i % len(inputs)]
                if args.policy == "local" or full_capacity:
                    state["local_kind"] = ('full_admission' if early and full_capacity else
                                           'full_capacity' if full_capacity else 'full_primary')
                    if full_capacity:
                        record["offload_skipped"] = 'early_admission' if early else "remote_capacity_at_arrival"
                    state["local"] = local.submit(lambda x=x: model.full(x).cpu(), costs["full"],
                        request_id=key, stage='full', deadline=deadline)
                else:
                    # Host activation retained: its reload is included in measured suffix cost.
                    state["prefix"] = local.submit(lambda x=x: model.prefix(x, args.split).cpu(), costs["prefix"],
                        request_id=key, stage='prefix', deadline=deadline)

        generator = asyncio.create_task(generate())
        while not generator.done() or pending or time.perf_counter() < start + args.duration:
            for state in states:
                if state["terminal"]:
                    continue
                key, record = state["key"], state["record"]
                now = time.perf_counter()
                prefix = state["prefix"]
                if prefix and prefix.future.done() and "prefix" not in state["consumed"]:
                    state["consumed"].add("prefix")
                    result = prefix.future.result()
                    if "error" in result:
                        record["error"] = result["error"]
                        registry.requests[key].status = "failed"
                    activation = result.pop("value", None)
                    record["prefix_attempt"] = dict(result)
                    if activation is not None and now < record["deadline"]:
                        record["prefix_start"], record["prefix_end"] = result["started"], result["ended"]
                        remote_full = record["helper_available_at_arrival"] and remote_live >= args.max_live
                        rejection = None
                        if remote_full and capacity_fallback and not scheduled:
                            record["capacity_budget_seconds"] = local_budget(record["deadline"], costs["suffix"])
                        if remote_full and not capacity_fallback:
                            rejection = "remote_limit"
                        elif remote_full and not scheduled and not record["capacity_budget_seconds"]["feasible"]:
                            rejection = "capacity_deadline_budget"
                        elif not store.retain(key, activation):
                            rejection = 'activation_reservation_mismatch' if early else "activation_limit"
                        if rejection is not None:
                            record["rejection_reason"] = rejection
                            registry.requests[key].status = "rejected"
                        else:
                            state["owner"] = True
                            state["offload"] = time.perf_counter()
                            metadata = {"type": "infer", "run_id": run_id, "request_id": key,
                                        "identity": model.identity, "split": args.split}
                            hold = getattr(args, "response_hold_ms", 0) if any(a <= offsets[int(key)] < b for a, b in getattr(args, "stall_intervals", [])) else 0
                            metadata["response_hold_ms"] = hold
                            record["injected_response_hold_ms"] = hold
                            if remote_full:
                                record["offload_skipped"] = "remote_capacity_after_prefix"
                                state["local_kind"] = "suffix_capacity"
                                tensor = store.acquire(key)
                                state["local"] = local.submit(lambda tensor=tensor: model.suffix(tensor, args.split).cpu(),
                                    costs["suffix"], lambda key=key: store.release(key),
                                    request_id=key, stage='suffix', deadline=record['deadline'])
                                tensor = None
                            elif record["helper_available_at_arrival"] and (not early or health.available):
                                record["activation_payload_bytes"] = activation.numel() * activation.element_size()
                                remote_live += 1
                                remote_peak = max(remote_peak, remote_live)
                                state["remote"] = asyncio.create_task(remote_call(key, store.acquire(key), metadata))
                                remote_tasks.append(state["remote"])
                            else:
                                state["failed"] = True
                                record["offload_skipped"] = ('helper_unavailable_after_prefix'
                                    if record['helper_available_at_arrival'] else 'helper_unavailable_at_arrival')
                    store.cancel_reservation(key)
                    activation = None
                results = []
                for path in ("remote", "local"):
                    task = state[path].future if path == "local" and state[path] else state[path]
                    if task and task.done() and path not in state["consumed"]:
                        state["consumed"].add(path)
                        result = task.result()
                        if path == "local" and "value" in result:
                            result["prediction"] = int(result.pop("value").argmax())
                            result["compute_ms"] = (result["ended"] - result["started"]) * 1000
                        result["path"] = path
                        if path == "local":
                            result["execution_kind"] = state["local_kind"]
                        results.append(result)
                for result in sorted(results, key=lambda r: r.get("ended", now)):
                    record["attempts"].append(result)
                    if result.get("error"):
                        state["failed"] = True
                    elif not result.get("skipped"):
                        registry.complete(key, result["path"], result["ended"], result["prediction"])
                registry.expire(key, now)
                if registry.requests[key].status == "pending" and state["owner"] and state["local"] is None:
                    queue_cost = local.estimate()
                    when = trigger_at(args.policy, offload=state["offload"], deadline=record["deadline"],
                        queue=queue_cost, suffix=costs["suffix"], margin=args.margin_ms / 1000,
                        arrival_reserve=getattr(args, "arrival_reserve_prefixes", 0) * costs["prefix"],
                        fixed=args.fixed_ms / 1000, adaptive=estimator.timeout,
                        overhead=getattr(args, "overhead_ms", 0) / 1000,
                        guard=getattr(args, "guard_ms", 2) / 1000,
                        transport_failed=state["failed"])
                    reserve_slots = getattr(args, "pressure_reserve_slots", 0)
                    pressure_due = (not reserved_recovery and capacity_fallback and reserve_slots > 0
                        and pending >= args.max_live - reserve_slots
                        and not any(s["local"] and not s["local"].future.done() for s in states)
                        and local_budget(record["deadline"], costs["suffix"])["feasible"])
                    drain_due = scheduled and early.local_mode and not reserved_recovery
                    if drain_due:
                        materialize_recovery(state, 'scheduled_drain')
                    elif now >= when or pressure_due:
                        pressure_only = now < when
                        record["recovery_trigger_reason"] = "pending_pressure" if pressure_only else "policy_timer"
                        record["policy_trigger"] = when
                        record["pending_at_recovery"] = pending
                        if pressure_only:
                            when = now
                        record["queue_samples"].append({"time": now, "estimate": queue_cost,
                            "arrival_reserve_seconds": getattr(args, "arrival_reserve_prefixes", 0) * costs["prefix"]})
                        record["trigger_lateness_ms"] = (now - when) * 1000
                        record["planned_trigger"], record["actual_trigger"] = when, now
                        state["local_kind"] = "suffix_recovery"
                        tensor = store.acquire(key)
                        state["local"] = local.submit(lambda tensor=tensor: model.suffix(tensor, args.split).cpu(),
                                                      costs["suffix"], lambda key=key: store.release(key),
                                                      request_id=key, stage='suffix', deadline=record['deadline'])
                        tensor = None
                if registry.requests[key].status != "pending":
                    state["terminal"] = True
                    live_states.pop(key, None)
                    pending -= 1
                    local.cancel_queued(state["prefix"])
                    local.cancel_queued(state["local"])
                    if state["owner"]:
                        store.release(key)
                        state['owner'] = False
            if scheduled:
                # Enforce reservations even with no new arrivals/ready jobs. A long
                # adaptive/fixed timer must not strand an idle worker past the
                # latest forecast start of the earliest outstanding obligation.
                plan = schedule_snapshot()
                slacks = [s['slack'] for s in plan['steps'] if s['slack'] is not None]
                lead = .001 + plan['overhead'] + plan['guard']
                if slacks and min(slacks) <= lead:
                    first = next((s for s in plan['steps'] if not s['active']), None)
                    if first and first['stage'] == 'suffix':
                        state = states[int(first['request_id'])]
                        if materialize_recovery(state, 'deadline_reservation'):
                            state['record']['reservation_trigger_schedule'] = plan
            await asyncio.sleep(.001)
        await generator
        await local.queue.join()
        await asyncio.gather(*remote_tasks)
        # Include every late/losing completed attempt without accepting another result.
        for state in states:
            if state["prefix"]:
                result = state["prefix"].future.result()
                result.pop("value", None)
                store.cancel_reservation(state['key'])
                state["record"]["prefix_attempt"] = dict(result)
            for path in ("remote", "local"):
                task = state[path].future if path == "local" and state[path] else state[path]
                if task and path not in state["consumed"]:
                    result = task.result()
                    if "value" in result:
                        result["prediction"] = int(result.pop("value").argmax())
                        result["compute_ms"] = (result["ended"] - result["started"]) * 1000
                    result["path"] = path
                    if path == "local":
                        result["execution_kind"] = state["local_kind"]
                    state["record"]["attempts"].append(result)
                    if "prediction" in result and result["prediction"] is not None:
                        registry.complete(state["key"], path, result["ended"], result["prediction"])
            r = registry.requests[state["key"]]
            state["record"].update(status=r.status, prediction=r.prediction, completion=r.completion,
                                   winner=r.winner, duplicate_results=r.duplicate_results)
        records = [s["record"] for s in states]
        return {"run_id": run_id, "kind": "open_loop_development_trial", "source_start": start,
                "arrival_offsets": offsets, "health_events": health.events, "health_probes": health.samples,
                "fault_mode": "tcp_disconnect_proxy" if proxy else "none",
                "fault_events": proxy.events if proxy else [],
                "configuration": vars(args), "identity": model.identity,
                "environment": environment, "costs_seconds": costs,
                "records": records, "summary": score(records),
                "adaptive_success_observations": adaptive_observations,
                "work": work_summary(records, args.policy, args.duration),
                "activation_peak_bytes": store.peak, "activation_remaining_bytes": store.used,
                "activation_committed_peak_bytes": store.committed_peak,
                "activation_reserved_remaining_bytes": store.reserved,
                "remote_peak_requests": remote_peak, "remote_remaining_requests": remote_live,
                "pending_peak_requests": pending_peak,
                "dispatch_schedule": dispatch_history,
                "limitation": "Health probes verify process reachability, not GPU capacity; proxy is not netem; missing-response compute unknown; drain awaits actual compute."}
    finally:
        if "generator" in locals() and not generator.done():
            generator.cancel()
            await asyncio.gather(generator, return_exceptions=True)
        for job in list(local.waiting):
            local.cancel_queued(job)
        await local.queue.join()
        if "remote_tasks" in locals():
            await asyncio.gather(*remote_tasks, return_exceptions=True)
        if 'store' in locals():
            # A cancelled generator/runner still drains prefix jobs before freeing promises.
            for state in states:
                for path in ('prefix', 'local'):
                    job = state[path]
                    if job and job.future.done():
                        job.future.result().pop('value', None)
                if state['owner']:
                    store.release(state['key'])
                    state['owner'] = False
            for key in list(store.reservations):
                store.cancel_reservation(key)
        local.queue.put_nowait(None)
        await worker
        local.executor.shutdown()
        net_pool.shutdown()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--purpose", choices=["development", "tuning", "evaluation"], default="development")
    p.add_argument("--policy", choices=POLICIES, default="deadline")
    p.add_argument("--capacity-fallback", choices=["reject", "local"], default="reject",
                   help="Shared capacity fallback for recovering policies; resource caps stay unchanged")
    p.add_argument("--pressure-reserve-slots", type=int, default=0,
                   help="Expedite at most one local recovery under pending pressure; requires local capacity fallback")
    p.add_argument('--early-admission-reserve-slots', type=int, default=0,
                   help='Opt-in pre-prefix admission headroom; requires local capacity fallback')
    p.add_argument('--admission-scheduling', choices=['aggregate', 'per_request'], default='aggregate',
                   help='Per-request forecast and dispatch ordering; requires early admission')
    p.add_argument('--recovery-dispatch', choices=['eager', 'reserved'], default='eager',
                   help='Reserved mode suppresses pressure/mode-only recovery; preserves timers and deadline reservations')
    p.add_argument('--admission-resume-pending', type=int, default=1,
                   help='Resume offload only when pending and committed remote slots drain to this level')
    p.add_argument("--model", choices=["resnet18", "resnet50"], default="resnet18")
    p.add_argument("--weights", choices=["random", "pretrained"], default="pretrained")
    p.add_argument("--device", choices=["cpu", "cuda", "mps"], default="cpu")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=50051)
    p.add_argument("--rate", type=float, default=5)
    p.add_argument("--duration", type=float, default=3)
    p.add_argument("--deadline-ms", type=float, default=500)
    p.add_argument("--fixed-ms", type=float, default=50)
    p.add_argument("--margin-ms", type=float, default=50)
    p.add_argument("--max-live", type=int, default=8)
    p.add_argument("--activation-limit-bytes", type=int, default=16 * 1024 * 1024)
    p.add_argument("--transport-timeout", type=float, default=3)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--arrivals", choices=["fixed", "bursty"], default="fixed")
    p.add_argument("--split", choices=["layer1", "layer2", "layer3"], default="layer2")
    p.add_argument("--image")
    p.add_argument("--label", type=int)
    p.add_argument("--manifest", help="Prepared ImageNet manifest; development subset only")
    p.add_argument("--dataset-root", help="Override manifest parent for relocated data")
    p.add_argument("--max-images", type=int, default=32)
    p.add_argument("--trial", help="Validated experiment trial JSON")
    p.add_argument("--profile", help="Frozen host-return timing profile")
    p.add_argument("--health-interval", type=float, default=.25)
    p.add_argument("--health-timeout", type=float, default=.2)
    p.add_argument("--overhead-ms", type=float, default=0)
    p.add_argument("--guard-ms", type=float, default=2)
    p.add_argument("--arrival-reserve-prefixes", type=float, default=0,
                   help="DART-only extra prefix-cost budget; no future arrival trace is consulted")
    p.add_argument("--output", default="results/queued.json")
    args = p.parse_args()
    if args.trial:
        from .experiment import validate_trial
        trial = json.loads(Path(args.trial).read_text(encoding="utf-8"))
        validate_trial(trial, trial["duration_seconds"])
        args.policy, args.seed = trial["policy"], trial["seed"]
        args.deadline_ms, args.duration = trial["deadline_ms"], trial["duration_seconds"]
        args.arrival_offsets = trial["arrivals_seconds"]
        args.fault_intervals = trial["outage_intervals_seconds"]
        args.stall_intervals = trial.get("stall_intervals_seconds", [])
        args.response_hold_ms = trial.get("response_hold_ms", 0)
    if (args.max_live < 1 or args.max_live > 16 or args.deadline_ms <= 0
            or any(not math.isfinite(v) or v < 0 for v in (args.rate, args.duration, args.deadline_ms,
                     args.fixed_ms, args.margin_ms, args.transport_timeout, args.health_interval,
                     args.health_timeout, args.overhead_ms, args.guard_ms, args.arrival_reserve_prefixes))
            or args.health_interval == 0 or args.health_timeout == 0 or args.rate == 0 or args.duration == 0 or args.transport_timeout == 0
            or args.activation_limit_bytes < 0 or args.max_images < 1
            or (args.manifest and (args.image or args.label is not None))
            or (args.label is not None and (not args.image or not 0 <= args.label < 1000))):
        p.error("max-live must be 1..16 and deadline positive")
    if args.purpose != "development" and (not args.manifest or not args.profile):
        raise ValueError("Frozen runs require a partition manifest and frozen profile")
    configure(".cache/torch")
    model = SplitResNet(args.model, args.weights, device_for(args.device))
    labels, image_ids = None, None
    if args.manifest:
        from .dataset import load_records, validate_partition
        validate_partition(args.manifest, args.purpose)
        limit = args.max_images
        if args.purpose != "development":
            needed = len(args.arrival_offsets) if args.trial else len(arrivals(args.rate, args.duration, args.seed, args.arrivals))
            if needed > limit:
                raise ValueError("Frozen runs require one distinct image per request; increase max-images")
            limit = needed
        records = load_records(args.manifest, args.dataset_root, limit, args.seed)
        if args.purpose != "development" and len(records) != limit:
            raise ValueError("Partition has fewer distinct images than trial requests")
        inputs = [model.input(path, args.seed) for path, _, _ in records]
        labels = [label for _, label, _ in records]
        image_ids = [image_id for _, _, image_id in records]
    else:
        inputs = [model.input(args.image, args.seed + i) for i in range(8)]
    x = inputs[0]
    activation = model.prefix(x, args.split).cpu()
    if args.profile:
        from .profile import load_costs
        costs = load_costs(args.profile, model, args.split)
        # Warm every path before the timed arrival origin, without retuning costs.
        for _ in range(3):
            model.full(x).cpu()
            model.prefix(x, args.split).cpu()
            model.suffix(activation, args.split).cpu()
    else:
        costs = {name: measure(fn, model.device, 3, 10)["p95_ms"] / 1000 for name, fn in (
            ("full", lambda: model.full(x).cpu()),
            ("prefix", lambda: model.prefix(x, args.split).cpu()),
            ("suffix", lambda: model.suffix(activation, args.split).cpu()))}
    costs['activation_bytes'] = activation.numel() * activation.element_size()
    activation = None
    report = asyncio.run(execute(args, model, costs, inputs, labels, image_ids))
    report["profile_sha256"] = file_hash(args.profile) if args.profile else None
    report["trial_sha256"] = file_hash(args.trial) if args.trial else None
    report["input_manifest_sha256"] = file_hash(args.manifest) if args.manifest else None
    report["preprocessing"] = str(model.weight_spec.transforms()) if args.manifest or args.image else "seeded synthetic tensors"
    write_json(args.output, report)
    print(report["summary"])


if __name__ == "__main__":
    main()
