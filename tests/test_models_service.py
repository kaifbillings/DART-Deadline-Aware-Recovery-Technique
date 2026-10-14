import socket
import threading
import unittest

import torch

from dart import protocol
from dart.models import SPLITS, SplitResNet
from dart.service import HelperServer


class ModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        torch.set_num_threads(1)
        cls.model = SplitResNet(weights="random")

    def test_complete_stages_match_full(self):
        for seed in (0, 1):
            x = self.model.input(seed=seed)
            expected = self.model.full(x)
            for split in SPLITS:
                with self.subTest(seed=seed, split=split):
                    activation = self.model.prefix(x, split)
                    self.assertEqual(tuple(activation.shape), self.model.shape(split))
                    torch.testing.assert_close(self.model.suffix(activation, split), expected)

    def test_invalid_split_and_shape(self):
        with self.assertRaises(ValueError):
            self.model.shape("conv1")
        with self.assertRaises(ValueError):
            self.model.suffix(torch.zeros(1, 3, 224, 224), "layer2")

    def test_resnet50_bottleneck_stages(self):
        model = SplitResNet(model="resnet50", weights="random")
        x = model.input(seed=7)
        expected = model.full(x)
        for split in SPLITS:
            activation = model.prefix(x, split)
            self.assertEqual(tuple(activation.shape), model.shape(split))
            torch.testing.assert_close(model.suffix(activation, split), expected)

    def test_checkpoint_hash_reproducible(self):
        self.assertEqual(self.model.identity, SplitResNet(weights="random").identity)

    def test_real_tcp_multiple_requests_and_mismatch(self):
        with HelperServer(("127.0.0.1", 0), self.model, timeout=2) as server:
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                with socket.create_connection(server.server_address, timeout=2) as client:
                    for i in range(3):
                        x = self.model.input(seed=i)
                        activation = self.model.prefix(x, "layer2")
                        metadata = {"type": "infer", "run_id": "test", "request_id": str(i),
                                    "identity": self.model.identity, "split": "layer2"}
                        protocol.send(client, metadata, activation)
                        response, logits = protocol.receive(client, timeout=2)
                        self.assertEqual(response["request_id"], str(i))
                        torch.testing.assert_close(logits, self.model.full(x))
                    metadata["identity"] = dict(self.model.identity, state_sha256="wrong")
                    protocol.send(client, metadata, activation)
                    response, _ = protocol.receive(client, timeout=2)
                    self.assertEqual(response["type"], "error")
            finally:
                server.shutdown()
                worker.join(timeout=3)
