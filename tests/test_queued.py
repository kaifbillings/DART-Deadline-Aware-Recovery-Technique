import asyncio
import threading
from types import SimpleNamespace
import unittest

import torch

from dart.models import SplitResNet
from dart.queued import execute, LocalQueue
from dart.service import HelperServer


class QueueTests(unittest.TestCase):
    def test_fifo_and_cancel_before_execution(self):
        async def check():
            queue = LocalQueue()
            order = []
            released = []
            first = queue.submit(lambda: order.append(1), .1)
            cancelled = queue.submit(lambda: order.append(2), .1, lambda: released.append(2))
            queue.cancel_queued(cancelled)
            queue.submit(lambda: order.append(3), .1)
            self.assertAlmostEqual(queue.estimate(), .2)
            worker = asyncio.create_task(queue.worker())
            await queue.queue.join()
            queue.queue.put_nowait(None)
            await worker
            queue.executor.shutdown()
            self.assertEqual(order, [1, 3])
            self.assertEqual(released, [2])
            self.assertTrue(cancelled.future.result()["skipped"])
        asyncio.run(check())

    def test_open_loop_accounts_for_all_submissions(self):
        torch.set_num_threads(1)
        model = SplitResNet(weights="random")
        with HelperServer(("127.0.0.1", 0), model, response_delay=.25) as helper:
            thread = threading.Thread(target=helper.serve_forever, daemon=True)
            thread.start()
            args = SimpleNamespace(max_live=2, activation_limit_bytes=1000000,
                fixed_ms=10, rate=100, duration=.1, seed=0, arrivals="fixed", deadline_ms=150,
                label=None, policy="immediate", split="layer2", host="127.0.0.1",
                port=helper.server_address[1], transport_timeout=2, margin_ms=10)
            try:
                report = asyncio.run(execute(args, model, {"full": .02, "prefix": .01, "suffix": .01},
                                            [model.input(seed=0)]))
            finally:
                helper.shutdown()
                thread.join(timeout=3)
        # Floating point stepping may include a final offset just below duration;
        # account for the actual generated trace rather than assuming a count.
        from dart.planning import arrivals
        self.assertEqual(report["summary"]["submitted"], len(arrivals(100, .1, 0)))
        self.assertGreater(report["summary"]["rejected"], 0)
        self.assertEqual(report["activation_remaining_bytes"], 0)
        self.assertTrue(all(r["status"] in ("completed", "rejected", "expired") for r in report["records"]))
