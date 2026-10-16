"""Policy-independent liveness probes. Reentry applies to new requests only."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
import socket
import time
import uuid
import math

import torch

from . import protocol


def probe(host, port, timeout, identity, require_idle=False):
    nonce = str(uuid.uuid4())
    with socket.create_connection((host, port), timeout=timeout) as conn:
        conn.settimeout(timeout)
        protocol.send(conn, {"type": "health", "nonce": nonce, "identity": identity}, torch.zeros(1))
        response, tensor = protocol.receive(conn, timeout)
    if (response.get("type") != "health_result" or response.get("nonce") != nonce
            or response.get("identity") != identity or tuple(tensor.shape) != (1,)
            or not isinstance(response.get("instance_id"), str) or not response["instance_id"]):
        raise ValueError("Invalid helper health response")
    if require_idle and response.get("quiescent") is not True:
        raise ValueError("Helper still has active connections or work")
    return response["instance_id"]


class HelperHealth:
    def __init__(self, host, port, identity, interval=.25, timeout=.2):
        if any(not math.isfinite(v) or v <= 0 for v in (interval, timeout)):
            raise ValueError("Positive finite health intervals/timeouts required")
        self.host, self.port, self.identity = host, port, identity
        self.interval, self.timeout = interval, timeout
        self.available = False
        self.instance = None
        self.generation = 0
        self.events = []
        self.samples = []
        self.executor = ThreadPoolExecutor(max_workers=1)
        self.task = None

    def observe(self, instance, error=None):
        available = instance is not None
        if not self.events or available != self.available or instance != self.instance:
            self.generation += 1
            self.events.append({"time": time.perf_counter(), "available": available,
                                "instance_id": instance, "generation": self.generation, "error": error})
        self.available, self.instance = available, instance

    async def check(self):
        started = time.perf_counter()
        try:
            instance = await asyncio.get_running_loop().run_in_executor(
                self.executor, probe, self.host, self.port, self.timeout, self.identity)
            self.observe(instance)
            error = None
        except (OSError, EOFError, ValueError) as exc:
            error = str(exc)
            self.observe(None, error)
        self.samples.append({"started": started, "ended": time.perf_counter(),
                             "available": self.available, "error": error})

    async def monitor(self):
        while True:
            await asyncio.sleep(self.interval)
            await self.check()

    async def start(self):
        await self.check()
        self.task = asyncio.create_task(self.monitor())

    async def close(self):
        if self.task:
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
        self.executor.shutdown(wait=True)
