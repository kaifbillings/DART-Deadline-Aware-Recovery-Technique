import socketserver
import time
from concurrent.futures import ThreadPoolExecutor
from threading import BoundedSemaphore

import torch

from . import protocol
from .runtime import manifest, sync


def validate_request(header, tensor, model):
    if header.get("type") != "infer" or header.get("identity") != model.identity:
        raise protocol.ProtocolError("Request type or checkpoint identity mismatch")
    for key in ("run_id", "request_id"):
        if not isinstance(header.get(key), str) or not 0 < len(header[key]) <= 128:
            raise protocol.ProtocolError("Invalid request identifier")
    if tuple(tensor.shape) != model.shape(header.get("split")):
        raise protocol.ProtocolError("Activation shape mismatch")


class HelperServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    # Bounded connections, one serialized accelerator owner.
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, address, model, timeout=30, response_delay=0, fault_mode="none"):
        if response_delay < 0 or fault_mode not in ("none", "disconnect-before", "disconnect-after"):
            raise ValueError("Invalid helper fault configuration")
        self.response_delay = response_delay
        self.fault_mode = fault_mode
        self.model = model
        self.frame_timeout = timeout
        self.environment = manifest(model.device)
        self.slots = BoundedSemaphore(16)
        self.executor = ThreadPoolExecutor(max_workers=1)
        super().__init__(address, Handler)

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()

    def infer(self, tensor, split):
        sync(self.model.device)
        start = time.perf_counter_ns()
        logits = self.model.suffix(tensor, split).cpu()
        sync(self.model.device)
        return logits, time.perf_counter_ns() - start

    def server_close(self):
        super().server_close()
        self.executor.shutdown(wait=True)


class Handler(socketserver.BaseRequestHandler):
    def handle(self):
        self.request.settimeout(self.server.frame_timeout)
        while True:
            try:
                header, tensor = protocol.receive(self.request, self.server.frame_timeout)
                validate_request(header, tensor, self.server.model)
                if self.server.fault_mode == "disconnect-before":
                    return
                logits, duration = self.server.executor.submit(
                    self.server.infer, tensor, header["split"]).result()
                if self.server.fault_mode == "disconnect-after":
                    return
                time.sleep(self.server.response_delay)
                protocol.send(self.request, {
                    "type": "result", "run_id": header["run_id"],
                    "request_id": header["request_id"], "split": header["split"],
                    "identity": self.server.model.identity,
                    "helper_execution_ns": duration,
                    "helper_environment": self.server.environment,
                }, logits)
            except (EOFError, OSError):
                return
            except ValueError as exc:
                try:
                    protocol.send(self.request, {"type": "error", "message": str(exc)}, torch.zeros(1))
                except OSError:
                    pass
                return
