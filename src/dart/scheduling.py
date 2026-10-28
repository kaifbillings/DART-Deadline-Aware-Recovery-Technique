"""Nonpreemptive per-deadline completion forecasts on one local worker.

Prefix and suffix obligations share a request deadline; prefix precedes suffix.
All costs are empirical. A feasible forecast is not a hard real-time guarantee.
"""
from dataclasses import dataclass
from .policies import nonnegative


@dataclass(frozen=True)
class Operation:
    request_id: str
    stage: str
    cost: float
    deadline: float | None

    @property
    def key(self):
        return self.request_id, self.stage

    @property
    def order(self):
        return self.deadline, self.request_id, {'prefix': 0, 'suffix': 1, 'full': 0}[self.stage]


def forecast(now, operations, *, active=None, first=None, overhead=0, guard=0):
    """Check every completion, optionally dispatching a ready operation first.

    Active work cannot be preempted or reordered. Unconstrained active work is a
    late/losing attempt: it blocks the worker but no longer owns a service deadline.
    Waiting suffixes require their prefix to precede them in the same forecast.
    """
    nonnegative(now=now, overhead=overhead, guard=guard)
    operations = list(operations)
    keys = [op.key for op in operations]
    if len(keys) != len(set(keys)) or (active and active.key in keys):
        raise ValueError('Duplicate scheduled operation')
    for op in operations + ([active] if active else []):
        if op.stage not in ('prefix', 'suffix', 'full'):
            raise ValueError('Unknown operation stage')
        nonnegative(cost=op.cost)
        if op.deadline is not None:
            nonnegative(deadline=op.deadline)
        elif op is not active:
            raise ValueError('Waiting work needs a deadline')
    ordered = sorted(operations, key=lambda op: op.order)
    if first is not None:
        candidate = next((op for op in ordered if op.key == first), None)
        if candidate is None:
            raise ValueError('Dispatch candidate absent from forecast')
        if candidate.stage == 'suffix' and (candidate.request_id, 'prefix') in keys:
            raise ValueError('Suffix cannot precede its prefix')
        ordered.remove(candidate)
        ordered.insert(0, candidate)
    clock, steps = now, []
    for op in ([active] if active else []) + ordered:
        start = clock
        clock += op.cost + overhead + guard
        steps.append(dict(request_id=op.request_id, stage=op.stage, start=start,
                          finish=clock, cost=op.cost, deadline=op.deadline,
                          active=op is active,
                          slack=None if op.deadline is None else op.deadline-clock))
    violations = [step for step in steps if step['slack'] is not None and step['slack'] < 0]
    return dict(now=now, feasible=not violations, steps=steps,
                first_violation=violations[0] if violations else None,
                overhead=overhead, guard=guard)
