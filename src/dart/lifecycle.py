"""Exactly-once completion and bounded retained-state accounting."""
from dataclasses import dataclass
from threading import Lock


@dataclass
class Request:
    deadline: float
    status: str = "pending"
    winner: str | None = None
    completion: float | None = None
    prediction: int | None = None
    duplicate_results: int = 0


class Registry:
    def __init__(self):
        self.requests = {}
        self.lock = Lock()

    def submit(self, request_id, deadline, admitted=True):
        with self.lock:
            if request_id in self.requests:
                raise ValueError("Duplicate submission ID")
            self.requests[request_id] = Request(deadline, "pending" if admitted else "rejected")

    def complete(self, request_id, path, timestamp, prediction):
        with self.lock:
            r = self.requests[request_id]
            if r.status != "pending":
                r.duplicate_results += 1
                return False
            if timestamp > r.deadline:
                r.status = "expired"
                return False
            r.status, r.winner = "completed", path
            r.completion, r.prediction = timestamp, prediction
            return True

    def expire(self, request_id, now):
        with self.lock:
            r = self.requests[request_id]
            if r.status == "pending" and now >= r.deadline:
                r.status = "expired"


class ActivationStore:
    """Owner releases at terminal state; active attempts hold independent leases."""
    def __init__(self, byte_limit):
        if byte_limit < 0:
            raise ValueError("Negative byte limit")
        self.limit, self.used, self.peak = byte_limit, 0, 0
        self.items = {}
        self.lock = Lock()

    def retain(self, key, tensor):
        with self.lock:
            if key in self.items:
                raise ValueError("Duplicate activation key")
            size = tensor.numel() * tensor.element_size()
            if self.used + size > self.limit:
                return False
            self.items[key] = [tensor, size, 1]
            self.used += size
            self.peak = max(self.peak, self.used)
            return True

    def acquire(self, key):
        with self.lock:
            self.items[key][2] += 1
            return self.items[key][0]

    def release(self, key):
        with self.lock:
            item = self.items[key]
            item[2] -= 1
            if item[2] == 0:
                self.used -= item[1]
                del self.items[key]
