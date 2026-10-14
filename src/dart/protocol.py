"""Bounded JSON metadata + little-endian FP32 bytes; no pickle on the wire."""
import json
import math
import struct
import time

import numpy as np
import torch

VERSION = 1
MAX_HEADER = 16 * 1024
MAX_PAYLOAD = 16 * 1024 * 1024
PREFIX = struct.Struct("!II")


class ProtocolError(ValueError):
    pass


def _read(sock, count, deadline):
    chunks = bytearray()
    while len(chunks) < count:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("Frame receive deadline exceeded")
        sock.settimeout(remaining)
        chunk = sock.recv(min(count - len(chunks), 64 * 1024))
        if not chunk:
            raise EOFError("Connection closed during frame")
        chunks.extend(chunk)
    return bytes(chunks)


def send(sock, metadata, tensor):
    array = tensor.detach().cpu().contiguous().numpy().astype("<f4", copy=False)
    if not np.isfinite(array).all():
        raise ProtocolError("Tensor must be finite")
    payload = array.tobytes()
    header = dict(metadata, version=VERSION, dtype="float32", shape=list(array.shape))
    raw = json.dumps(header, allow_nan=False).encode("utf-8")
    if len(raw) > MAX_HEADER or len(payload) > MAX_PAYLOAD:
        raise ProtocolError("Frame exceeds limit")
    sock.sendall(PREFIX.pack(len(raw), len(payload)) + raw + payload)


def receive(sock, timeout=30):
    original_timeout = sock.gettimeout()
    deadline = time.monotonic() + timeout
    try:
        hsize, psize = PREFIX.unpack(_read(sock, PREFIX.size, deadline))
        if not 0 < hsize <= MAX_HEADER or not 0 < psize <= MAX_PAYLOAD:
            raise ProtocolError("Invalid frame sizes")
        try:
            header = json.loads(_read(sock, hsize, deadline))
        except (ValueError, UnicodeError) as exc:
            raise ProtocolError("Invalid JSON metadata") from exc
        if not isinstance(header, dict) or header.get("version") != VERSION:
            raise ProtocolError("Unsupported protocol version")
        shape = header.get("shape")
        if (header.get("dtype") != "float32" or not isinstance(shape, list)
                or not 1 <= len(shape) <= 4
                or any(type(x) is not int or x <= 0 or x > MAX_PAYLOAD for x in shape)
                or math.prod(shape) * 4 != psize):
            raise ProtocolError("Invalid tensor shape, dtype, or byte count")
        array = np.frombuffer(_read(sock, psize, deadline), dtype="<f4").copy().reshape(shape)
        if not np.isfinite(array).all():
            raise ProtocolError("Nonfinite tensor")
        return header, torch.from_numpy(array)
    finally:
        sock.settimeout(original_timeout)
