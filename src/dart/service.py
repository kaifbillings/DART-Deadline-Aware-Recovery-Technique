import socketserver
import time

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


class HelperServer(socketserver.TCPServer):
    # Serial single-client worker for milestone 1. No recovery/queue experiment yet.
    allow_reuse_address = True

    def __init__(self, address, model, timeout=30):
        self.model = model
        self.frame_timeout = timeout
        self.environment = manifest(model.device)
        super().__init__(address, Handler)


class Handler(socketserver.BaseRequestHandler):
    def handle(self):
        self.request.settimeout(self.server.frame_timeout)
        while True:
            try:
                header, tensor = protocol.receive(self.request, self.server.frame_timeout)
                validate_request(header, tensor, self.server.model)
                sync(self.server.model.device)
                start = time.perf_counter_ns()
                logits = self.server.model.suffix(tensor, header["split"])
                sync(self.server.model.device)
                finish = time.perf_counter_ns()
                protocol.send(self.request, {
                    "type": "result", "run_id": header["run_id"],
                    "request_id": header["request_id"], "split": header["split"],
                    "identity": self.server.model.identity,
                    "helper_execution_ns": finish - start,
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
