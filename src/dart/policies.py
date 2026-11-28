"""Pure timing rules. Times are seconds on the source clock, never wall time."""
from dataclasses import dataclass
import math

POLICIES = ("local", "no_recovery", "fixed", "adaptive", "immediate", "deadline")


def nonnegative(**values):
    for name, value in values.items():
        if not math.isfinite(value) or value < 0:
            raise ValueError(f"{name} must be finite and nonnegative")


@dataclass
class AdaptiveTimeout:
    mean: float = .1
    deviation: float = .025
    alpha: float = .2
    multiplier: float = 4

    def __post_init__(self):
        nonnegative(mean=self.mean, deviation=self.deviation, multiplier=self.multiplier)
        if not 0 < self.alpha <= 1:
            raise ValueError("alpha must be in (0, 1]")

    @property
    def timeout(self):
        return self.mean + self.multiplier * self.deviation

    def observe(self, elapsed):
        # None denotes a censored/failed response: no invented completion duration.
        if elapsed is None:
            return
        nonnegative(elapsed=elapsed)
        error = abs(elapsed - self.mean)
        self.mean = (1 - self.alpha) * self.mean + self.alpha * elapsed
        self.deviation = (1 - self.alpha) * self.deviation + self.alpha * error


def trigger_at(policy, *, offload, deadline, queue=0, suffix=0, overhead=0,
               margin=0, guard=0, arrival_reserve=0, fixed=.1, adaptive=.1, transport_failed=False):
    if policy not in POLICIES:
        raise ValueError("Unknown policy")
    nonnegative(offload=offload, deadline=deadline, queue=queue, suffix=suffix,
                overhead=overhead, margin=margin, guard=guard, arrival_reserve=arrival_reserve, fixed=fixed, adaptive=adaptive)
    if policy == "no_recovery":
        return math.inf
    if policy in ("local", "immediate") or transport_failed:
        return offload
    if policy == "fixed":
        return offload + fixed
    if policy == "adaptive":
        return offload + adaptive
    return max(offload, deadline - queue - suffix - overhead - margin - guard - arrival_reserve)


def queue_delay(active_cost, active_elapsed, waiting_costs):
    """FIFO estimate excluding the candidate continuation's own compute cost."""
    nonnegative(active_cost=active_cost, active_elapsed=active_elapsed)
    values = list(waiting_costs)
    for cost in values:
        nonnegative(cost=cost)
    return max(0, active_cost - active_elapsed) + sum(values)
