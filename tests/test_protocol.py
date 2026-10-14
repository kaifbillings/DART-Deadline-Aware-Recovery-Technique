import json
import socket
import struct
import unittest

import torch

from dart import protocol


class ProtocolTests(unittest.TestCase):
    def pair(self):
        a, b = socket.socketpair()
        self.addCleanup(a.close)
        self.addCleanup(b.close)
        return a, b

    def test_round_trip(self):
        a, b = self.pair()
        x = torch.arange(12).reshape(1, 3, 2, 2).float()
        protocol.send(a, {"request_id": "abc"}, x)
        meta, actual = protocol.receive(b)
        self.assertEqual(meta["request_id"], "abc")
        torch.testing.assert_close(actual, x)

    def test_rejects_oversized_header_before_read(self):
        a, b = self.pair()
        a.sendall(struct.pack("!II", protocol.MAX_HEADER + 1, 4))
        with self.assertRaises(protocol.ProtocolError):
            protocol.receive(b)

    def test_rejects_mismatched_shape_before_payload(self):
        a, b = self.pair()
        raw = json.dumps({"version": 1, "shape": [1000], "dtype": "float32"}).encode()
        a.sendall(struct.pack("!II", len(raw), 4) + raw)
        with self.assertRaises(protocol.ProtocolError):
            protocol.receive(b)

    def test_incomplete_frame_and_timeout(self):
        a, b = self.pair()
        a.sendall(b"\x00")
        with self.assertRaises(TimeoutError):
            protocol.receive(b, timeout=.02)
        a.close()
        with self.assertRaises(EOFError):
            protocol.receive(b)

    def test_rejects_nan(self):
        a, _ = self.pair()
        with self.assertRaises(protocol.ProtocolError):
            protocol.send(a, {}, torch.tensor([float("nan")]))
