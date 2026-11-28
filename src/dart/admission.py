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


class EarlyAdmission:
    """Observable-state hysteresis; forecasts are empirical, never guarantees."""
    def __init__(self, max_live, reserve_slots, resume_pending):
        if (type(reserve_slots) is not int or type(resume_pending) is not int
                or not 0 < reserve_slots < max_live
                or not 0 <= resume_pending < max_live - reserve_slots):
            raise ValueError('Invalid early admission thresholds')
        self.high = max_live - reserve_slots
        self.low = resume_pending
        self.local_mode = False

    def decide(self, *, pending, remote_committed, helper_available,
               activation_fits, split_feasible, full_feasible):
        before = self.local_mode
        reasons = []
        if pending >= self.high:
            reasons.append('pending_pressure')
        if remote_committed >= self.high:
            reasons.append('remote_pressure')
        if not helper_available:
            reasons.append('helper_unavailable')
        if not activation_fits:
            reasons.append('activation_capacity')
        if not split_feasible:
            reasons.append('completion_budget')
        if reasons:
            self.local_mode = True
        elif (self.local_mode and pending <= self.low
              and remote_committed <= self.low):
            self.local_mode = False
        elif self.local_mode:
            reasons.append('draining_hysteresis')
        route = 'local' if self.local_mode else 'split'
        if route == 'local' and not full_feasible:
            route = 'reject'
            reasons.append('local_completion_budget')
        return dict(route=route, reasons=reasons, local_mode_before=before,
                    local_mode_after=self.local_mode)
