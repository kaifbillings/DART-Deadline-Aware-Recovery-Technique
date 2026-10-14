from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest

from dart.models import SplitResNet
from dart.recovery import run
from dart.service import HelperServer


class RecoveryIntegration(unittest.TestCase):
    def exercise(self, policy, delay=0, fault="none", byte_limit=16000000):
        with tempfile.TemporaryDirectory() as folder:
            model = SplitResNet(weights="random")
            with HelperServer(("127.0.0.1", 0), model, response_delay=delay, fault_mode=fault) as server:
                worker = threading.Thread(target=server.serve_forever, daemon=True)
                worker.start()
                args = SimpleNamespace(policy=policy, model="resnet18", weights="random", device="cpu",
                    cache_dir=folder, image=None, label=None, seed=0, split="layer2", requests=1,
                    host="127.0.0.1", port=server.server_address[1], deadline_ms=300,
                    fixed_ms=30, margin_ms=40, overhead_ms=0, guard_ms=2,
                    transport_timeout=2, activation_limit_bytes=byte_limit,
                    output=str(Path(folder) / "report.json"))
                try:
                    report = run(args)
                finally:
                    server.shutdown()
                    worker.join(timeout=3)
            self.assertEqual(report["activation_remaining_bytes"], 0)
            self.assertIsNone(report["summary"]["J"])
            return report["records"][0]

    def test_delayed_helper_local_continuation_and_duplicate(self):
        r = self.exercise("deadline", delay=.5)
        self.assertEqual(r["winner"], "local")
        self.assertTrue(r["reference_agrees"])
        self.assertEqual(r["duplicate_results"], 1)
        self.assertEqual(len(r["attempts"]), 2)

    def test_no_recovery_expires(self):
        r = self.exercise("no_recovery", delay=.5)
        self.assertEqual(r["status"], "expired")
        self.assertIsNone(r["winner"])

    def test_transport_failure_recovers(self):
        r = self.exercise("fixed", fault="disconnect-before")
        self.assertEqual(r["winner"], "local")
        self.assertTrue(r["reference_agrees"])
        self.assertTrue(next(a for a in r["attempts"] if a["path"] == "remote")["error"])

    def test_capacity_rejection_accounted(self):
        r = self.exercise("deadline", byte_limit=0)
        self.assertEqual(r["status"], "rejected")
