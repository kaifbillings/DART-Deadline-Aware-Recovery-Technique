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

class QueueDispatchRegressionTests(unittest.TestCase):
    def test_executor_delay_is_not_execution_progress(self):
        async def check():
            queue=LocalQueue();gate=threading.Event();entered=threading.Event()
            def block():
                entered.set();gate.wait(3)
            blocker=queue.executor.submit(block)
            self.assertTrue(entered.wait(1))
            job=queue.submit(lambda:42,.1)
            worker=asyncio.create_task(queue.worker())
            try:
                await asyncio.sleep(.03)
                self.assertIsNotNone(job.dispatched)
                self.assertIsNone(job.started)
                self.assertAlmostEqual(queue.estimate(),.1)
                queue.submit(lambda:7,.04)
                self.assertAlmostEqual(queue.estimate(),.14)
                # Dispatched jobs own their lifetime even before the thread begins.
                queue.cancel_queued(job)
                self.assertFalse(job.cancelled)
                gate.set();result=await job.future
                self.assertEqual(result['value'],42)
                self.assertGreaterEqual(result['dispatch_delay_ms'],20)
                self.assertGreaterEqual(result['started'],result['dispatched'])
            finally:
                gate.set();await queue.queue.join();queue.queue.put_nowait(None)
                await worker;queue.executor.shutdown()
        asyncio.run(check())

    def test_arrival_reserve_advances_deadline_trigger_only(self):
        from dart.policies import trigger_at
        common=dict(offload=0,deadline=.25,queue=0,suffix=.02)
        normal=trigger_at('deadline',**common)
        reserved=trigger_at('deadline',**common,arrival_reserve=.04)
        self.assertAlmostEqual(normal-reserved,.04)
        # A new 40 ms prefix after the reserved trigger cannot jump ahead of
        # an already queued continuation; budgeting does not inspect the trace.
        self.assertLess(reserved,.2)
        self.assertGreater(normal,.2)
        self.assertEqual(trigger_at('fixed',**common,arrival_reserve=.04),.1)
        with self.assertRaises(ValueError):trigger_at('deadline',**common,arrival_reserve=-1)


class QueueReferenceLifetimeTests(unittest.TestCase):
    def test_completed_cancelled_and_failed_jobs_release_closure_payloads(self):
        import gc
        import weakref
        class Payload:
            pass
        async def check():
            queue = LocalQueue()
            worker = asyncio.create_task(queue.worker())
            retained_jobs = []
            for mode in ('completed', 'cancelled', 'failed'):
                payload = Payload()
                reference = weakref.ref(payload)
                def run(payload=payload, mode=mode):
                    if mode == 'failed':
                        raise RuntimeError('expected failure')
                    return 0
                job = queue.submit(run, .001, lambda payload=payload: None)
                retained_jobs.append(job)
                del payload, run
                if mode == 'cancelled':
                    queue.cancel_queued(job)
                await queue.queue.join()
                gc.collect()
                self.assertIsNone(reference(), mode)
                self.assertIsNone(job.fn)
                self.assertIsNone(job.finalize)
                if mode == 'failed':
                    self.assertIn('error', job.future.result())
            queue.queue.put_nowait(None)
            await worker
            queue.executor.shutdown()
        asyncio.run(check())
