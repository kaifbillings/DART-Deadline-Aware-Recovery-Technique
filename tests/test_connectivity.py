import asyncio
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import torch

from dart.connectivity import HelperHealth, probe
from dart.faults import normalize_intervals
from dart.models import SplitResNet
from dart.queued import execute
from dart.service import HelperServer


class ConnectivityTests(unittest.TestCase):
    def test_generations_change_only_on_state_or_instance(self):
        h = HelperHealth("localhost", 1, {})
        try:
            h.observe("one")
            h.observe("one")
            self.assertEqual(h.generation, 1)
            h.observe(None, "down")
            h.observe(None, "still down")
            h.observe("two")
            self.assertEqual(h.generation, 3)
            self.assertEqual([e["available"] for e in h.events], [True, False, True])
        finally:
            h.executor.shutdown()

    def test_nonce_and_identity_are_checked(self):
        torch.set_num_threads(1)
        model = SplitResNet(weights="random")
        with HelperServer(("127.0.0.1", 0), model) as helper:
            thread = threading.Thread(target=helper.serve_forever, daemon=True)
            thread.start()
            try:
                self.assertEqual(probe("127.0.0.1", helper.server_address[1], 1, model.identity), helper.instance_id)
                with self.assertRaises(ValueError):
                    probe("127.0.0.1", helper.server_address[1], 1, {"wrong": "weights"})
                from dart import protocol
                original = protocol.receive

                def stale(sock, timeout):
                    header, tensor = original(sock, timeout)
                    if header.get("type") == "health_result":
                        header["nonce"] = "stale"
                    return header, tensor
                with patch("dart.connectivity.protocol.receive", side_effect=stale):
                    with self.assertRaises(ValueError):
                        probe("127.0.0.1", helper.server_address[1], 1, model.identity)
            finally:
                helper.shutdown()
                thread.join()

    def test_overlapping_outages_merge_and_invalid_rejected(self):
        self.assertEqual(normalize_intervals([[.4, .7], [.2, .5]]), [[.2, .7]])
        for intervals in ([[1, 0]], [[0, float("nan")]], [[-1, 1]]):
            with self.assertRaises(ValueError):
                normalize_intervals(intervals)

    def test_planned_trial_rejects_failed_initial_probe(self):
        args = SimpleNamespace(arrival_offsets=[0], duration=1, host="localhost", port=1,
                               trial="planned.json")
        model = SimpleNamespace(identity={})
        with patch("dart.connectivity.probe", side_effect=TimeoutError("startup jitter")), \
                patch("dart.queued._execute") as run:
            with self.assertRaisesRegex(ValueError, "successful initial helper probe"):
                asyncio.run(execute(args, model, {"full": .1, "prefix": .1, "suffix": .1}, [object()]))
            run.assert_not_called()

    def test_outage_reentry_does_not_replay_existing_requests(self):
        torch.set_num_threads(1)
        model = SplitResNet(weights="random")
        with HelperServer(("127.0.0.1", 0), model, response_delay=.25) as helper:
            thread = threading.Thread(target=helper.serve_forever, daemon=True)
            thread.start()
            args = SimpleNamespace(max_live=4, activation_limit_bytes=4000000,
                fixed_ms=50, rate=2, duration=1.6, seed=0, arrivals="fixed", deadline_ms=600,
                label=None, policy="immediate", split="layer2", host="127.0.0.1",
                port=helper.server_address[1], transport_timeout=.3, margin_ms=20,
                health_interval=.05, health_timeout=.1,
                arrival_offsets=[0, .45, .75, 1.3], fault_intervals=[[.15, 1.0]])
            try:
                import time
                from dart import queued
                original_manifest = queued.manifest

                def slow_bookkeeping(device):
                    time.sleep(.3)
                    return original_manifest(device)

                with patch("dart.queued.manifest", side_effect=slow_bookkeeping):
                    report = asyncio.run(execute(args, model, {"full": .1, "prefix": .05, "suffix": .05},
                                                [model.input(seed=0)]))
            finally:
                helper.shutdown()
                thread.join()
        self.assertEqual(report["summary"]["submitted"], 4)
        self.assertEqual(report["activation_remaining_bytes"], 0)
        self.assertEqual([e["available"] for e in report["health_events"]], [True, False, True])
        for record in report["records"][1:3]:
            self.assertEqual(record["offload_skipped"], "helper_unavailable_at_arrival")
            self.assertFalse(any(a["path"] == "remote" for a in record["attempts"]))
        self.assertTrue(report["records"][3]["helper_available_at_arrival"])
        self.assertTrue(any(a["path"] == "remote" for a in report["records"][3]["attempts"]))
        self.assertEqual([e["unavailable"] for e in report["fault_events"]], [True, False])
