"""Shared, bounded capacity fallback rules; no policy gets extra resources."""
from .policies import POLICIES, nonnegative

RECOVERING_POLICIES = frozenset(('fixed', 'adaptive', 'immediate', 'deadline'))


def capacity_fallback_enabled(policy, mode):
    if policy not in POLICIES or mode not in ('reject', 'local'):
        raise ValueError('Unknown policy or capacity fallback mode')
    return mode == 'local' and policy in RECOVERING_POLICIES


def can_finish_local(*, now, deadline, queue, compute, overhead=0, guard=0):
    """Empirical admission budget, not a hard deadline guarantee."""
    nonnegative(now=now, deadline=deadline, queue=queue, compute=compute,
                overhead=overhead, guard=guard)
    return now < deadline and now + queue + compute + overhead + guard <= deadline
