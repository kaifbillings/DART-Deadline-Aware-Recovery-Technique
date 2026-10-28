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
        self.reservations = {}
        self.reserved = 0
        self.committed_peak = 0
        self.lock = Lock()

    def reserve(self, key, size):
        """Reserve before queuing a prefix; reservations share the byte cap."""
        if not isinstance(size, int) or size <= 0:
            raise ValueError("Reservation size must be a positive integer")
        with self.lock:
            if key in self.items or key in self.reservations:
                raise ValueError("Duplicate activation key")
            if self.used + self.reserved + size > self.limit:
                return False
            self.reservations[key] = size
            self.reserved += size
            self.committed_peak = max(self.committed_peak, self.used + self.reserved)
            return True

    def cancel_reservation(self, key):
        with self.lock:
            self.reserved -= self.reservations.pop(key, 0)

    def retain(self, key, tensor):
        with self.lock:
            if key in self.items:
                raise ValueError("Duplicate activation key")
            size = tensor.numel() * tensor.element_size()
            reservation = self.reservations.get(key)
            if reservation is not None and size > reservation:
                return False
            if self.used + self.reserved - (reservation or 0) + size > self.limit:
                return False
            self.reserved -= self.reservations.pop(key, 0)
            self.items[key] = [tensor, size, 1]
            self.used += size
            self.peak = max(self.peak, self.used)
            self.committed_peak = max(self.committed_peak, self.used + self.reserved)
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
