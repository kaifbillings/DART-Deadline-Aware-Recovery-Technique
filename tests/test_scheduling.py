import asyncio
import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import torch

from dart.admission import can_finish_local
from dart.lifecycle import ActivationStore
from dart.queued import LocalQueue, _execute, execute
from dart.scheduling import Operation as Op, forecast


class ForecastTests(unittest.TestCase):
    def test_new_work_uses_own_deadline_while_old_work_is_protected(self):
        plan = forecast(.1, [Op('old', 'suffix', .05, .2), Op('new', 'full', .35, .6)])
        self.assertTrue(plan['feasible'])
        self.assertFalse(can_finish_local(now=.1, deadline=.2, queue=.05, compute=.35))
        self.assertEqual([s['request_id'] for s in plan['steps']], ['old', 'new'])
        self.assertGreater(plan['steps'][1]['finish'], .2)

    def test_real_overload_still_fails(self):
        plan = forecast(.1, [Op('old', 'suffix', .15, .2), Op('new', 'full', .01, 1)])
        self.assertFalse(plan['feasible'])
        self.assertEqual(plan['first_violation']['request_id'], 'old')

    def test_prefix_precedence_and_stable_edf_order(self):
        plan = forecast(0, [Op('b', 'suffix', .1, 2), Op('a', 'suffix', .1, 1),
                            Op('b', 'prefix', .1, 2), Op('a', 'prefix', .1, 1)])
        self.assertEqual([(s['request_id'], s['stage']) for s in plan['steps']],
                         [('a', 'prefix'), ('a', 'suffix'), ('b', 'prefix'), ('b', 'suffix')])

    def test_active_loser_blocks_but_has_no_service_deadline(self):
        plan = forecast(0, [Op('new', 'full', .05, .12)], active=Op('old', 'full', .1, None))
        self.assertFalse(plan['feasible'])
        self.assertIsNone(plan['steps'][0]['slack'])
        self.assertEqual(plan['first_violation']['request_id'], 'new')

    def test_active_prefix_and_suffix_are_each_counted_once(self):
        plan = forecast(0, [Op('a', 'suffix', .1, .4)], active=Op('a', 'prefix', .2, .4))
        self.assertAlmostEqual(plan['steps'][-1]['finish'], .3)
        self.assertTrue(plan['steps'][0]['active'])

    def test_safe_backfill_and_unsafe_backfill(self):
        for cost, feasible in ((.04, True), (.15, False)):
            plan = forecast(0, [Op('a', 'suffix', .05, .15), Op('b', 'full', cost, .4)],
                            first=('b', 'full'))
            self.assertEqual(plan['feasible'], feasible)

    def test_dispatch_candidate_cannot_break_precedence(self):
        with self.assertRaises(ValueError):
            forecast(0, [Op('a', 'prefix', .1, 1), Op('a', 'suffix', .1, 1)], first=('a', 'suffix'))

    def test_overhead_and_guard_are_charged_per_operation(self):
        plan = forecast(0, [Op('a', 'prefix', .04, 1), Op('a', 'suffix', .04, 1)], overhead=.01, guard=.02)
        self.assertAlmostEqual(plan['steps'][-1]['finish'], .14)

    def test_invalid_and_duplicate_work_rejected(self):
        for cost in (-1, float('nan'), float('inf')):
            with self.assertRaises(ValueError):
                forecast(0, [Op('a', 'full', cost, 1)])
        for operations in ([Op('a', 'full', .1, None)], [Op('a', 'bad', .1, 1)],
                           [Op('a', 'full', .1, 1)] * 2):
            with self.assertRaises(ValueError):
                forecast(0, operations)
        with self.assertRaises(ValueError):
            forecast(0, [], first=('missing', 'full'))


class DispatchTests(unittest.TestCase):
    def test_reordered_and_cancelled_jobs_balance_notifications_and_release(self):
        async def check():
            queue = LocalQueue()
            order, released = [], []
            async def select():
                return min(queue.waiting, key=lambda j: (not j.cancelled, j.deadline))
            queue.select_next = select
            queue.submit(lambda: order.append('later'), .1, request_id='later', stage='full', deadline=2)
            cancelled = queue.submit(lambda: order.append('cancelled'), .1, lambda: released.append('cancelled'),
                                     request_id='cancelled', stage='full', deadline=3)
            queue.submit(lambda: order.append('earlier'), .1, request_id='earlier', stage='full', deadline=1)
            queue.cancel_queued(cancelled)
            worker = asyncio.create_task(queue.worker())
            await asyncio.wait_for(queue.queue.join(), 2)
            queue.queue.put_nowait(None)
            await worker
            queue.executor.shutdown()
            self.assertEqual(order, ['earlier', 'later'])
            self.assertEqual(released, ['cancelled'])
            self.assertEqual(queue.waiting, [])
            self.assertTrue(cancelled.future.result()['skipped'])
        asyncio.run(check())


class Model:
    device = 'cpu'
    identity = {}

    def prefix(self, x, split):
        time.sleep(.01)
        return x.clone()

    def full(self, x):
        time.sleep(.01)
        return x.clone()

    def suffix(self, x, split):
        time.sleep(.01)
        return x.clone()


def remote(*args):
    start = time.perf_counter()
    time.sleep(.9)
    return dict(started=start, ended=time.perf_counter(), prediction=0, compute_ms=1)


class ScheduledRunnerTests(unittest.TestCase):
    def args(self, **changes):
        return SimpleNamespace(**dict(dict(max_live=4, activation_limit_bytes=16,
            fixed_ms=1000, deadline_ms=500, duration=.8, label=0, policy='fixed',
            split='layer2', transport_timeout=2, margin_ms=0, guard_ms=10,
            pressure_reserve_slots=0, capacity_fallback='local', admission_scheduling='per_request',
            early_admission_reserve_slots=1, admission_resume_pending=0), **changes))

    def run_trace(self, model=None, offsets=None, costs=None, remote_fn=remote, **changes):
        health = SimpleNamespace(available=True, generation=0, events=[], samples=[])
        with patch('dart.queued.remote_attempt', remote_fn), patch('dart.queued.manifest', return_value={}):
            report = asyncio.run(asyncio.wait_for(_execute(self.args(**changes), model or Model(),
                costs or dict(full=.04, prefix=.06, suffix=.03, activation_bytes=8),
                [torch.tensor([1., 0.])], None, None,
                [0, .15] if offsets is None else offsets, health, None, 'unused', 0), 5))
        self.assertEqual((report['activation_remaining_bytes'], report['activation_reserved_remaining_bytes'],
                          report['remote_remaining_requests']), (0, 0, 0))
        self.assertLessEqual(report['activation_committed_peak_bytes'], 16)
        self.assertLessEqual(report['pending_peak_requests'], 4)
        self.assertLessEqual(report['remote_peak_requests'], 4)
        attempts = []
        for record in report['records']:
            attempts.extend(a for a in record['attempts'] if a['path'] == 'local' and 'started' in a)
            if 'started' in record.get('prefix_attempt', {}):
                attempts.append(record['prefix_attempt'])
        attempts.sort(key=lambda a: a['started'])
        self.assertTrue(all(a['ended'] <= b['started'] for a, b in zip(attempts, attempts[1:])))
        return report

    def assert_timely(self, report):
        self.assertTrue(all(r['status'] == 'completed' and r['completion'] <= r['deadline'] for r in report['records']))

    def test_idle_debt_regression_drains_old_work_and_accepts_new_full(self):
        class SlowFull(Model):
            def full(self, x):
                time.sleep(.36)
                return x.clone()
        report = self.run_trace(model=SlowFull(), early_admission_reserve_slots=3,
            costs=dict(full=.4, prefix=.06, suffix=.03, activation_bytes=8))
        self.assert_timely(report)
        old, new = report['records']
        decision = new['early_admission']
        self.assertEqual(decision['route'], 'local')
        self.assertTrue(decision['full_schedule']['feasible'])
        self.assertFalse(can_finish_local(**decision['budget_seconds'], compute=.4))
        self.assertEqual(old['recovery_trigger_reason'], 'scheduled_drain')
        old_local = next(a for a in old['attempts'] if a['path'] == 'local')
        self.assertLessEqual(old_local['ended'], new['attempts'][0]['started'])
        self.assertNotIn('prefix_attempt', new)

    def test_safe_prefix_backfills_before_deferred_continuation(self):
        report = self.run_trace()
        self.assert_timely(report)
        self.assertIn('fits_before_reserved_recovery', [s['reason'] for s in report['dispatch_schedule']])
        old = report['records'][0]
        self.assertEqual(old['recovery_trigger_reason'], 'deadline_reservation')
        self.assertLess(old['actual_trigger'], old['policy_trigger'])

    def test_unsafe_prefix_must_wait_for_earlier_continuation(self):
        report = self.run_trace(offsets=[0, .2],
            costs=dict(full=.4, prefix=.35, suffix=.03, activation_bytes=8))
        self.assert_timely(report)
        old, new = report['records']
        self.assertEqual(new['early_admission']['route'], 'split')
        self.assertEqual(old['recovery_trigger_reason'], 'deadline_reservation')
        old_local = next(a for a in old['attempts'] if a['path'] == 'local')
        self.assertLessEqual(old_local['ended'], new['prefix_attempt']['started'])

    def test_no_arrivals_or_ready_jobs_cannot_strand_recovery(self):
        report = self.run_trace(offsets=[0])
        self.assert_timely(report)
        record = report['records'][0]
        self.assertEqual(record['recovery_trigger_reason'], 'deadline_reservation')
        self.assertIn('reservation_trigger_schedule', record)

    def test_true_overload_remains_a_counted_rejection(self):
        report = self.run_trace(early_admission_reserve_slots=3,
            costs=dict(full=.7, prefix=.06, suffix=.03, activation_bytes=8))
        self.assertEqual(report['summary']['submitted'], 2)
        self.assertEqual(report['summary']['rejected'], 1)
        self.assertEqual(report['records'][1]['rejection_reason'], 'admission_completion_budget')
        self.assertNotIn('prefix_attempt', report['records'][1])

    def test_common_wrapper_applies_to_all_recovering_policies(self):
        for policy in ('fixed', 'adaptive', 'immediate', 'deadline'):
            with self.subTest(policy=policy):
                report = self.run_trace(policy=policy, offsets=[0, .001, .002, .15, .6], deadline_ms=2000,
                                        early_admission_reserve_slots=2)
                self.assert_timely(report)
                self.assertTrue(report['dispatch_schedule'])

    def test_controls_keep_the_original_worker(self):
        for policy in ('local', 'no_recovery'):
            report = self.run_trace(policy=policy, offsets=[0])
            self.assertEqual(report['dispatch_schedule'], [])
            self.assertNotIn('early_admission', report['records'][0])

    def test_transport_error_does_not_block_materialized_recovery(self):
        def failed_remote(*args):
            now = time.perf_counter()
            return dict(started=now, ended=now, error='offline')
        report = self.run_trace(offsets=[0, .02], remote_fn=failed_remote, early_admission_reserve_slots=3)
        self.assert_timely(report)

    def test_remote_win_removes_virtual_work_while_next_prefix_waits(self):
        def fast_remote(*args):
            now = time.perf_counter()
            return dict(started=now, ended=now, prediction=0, compute_ms=0)
        report = self.run_trace(offsets=[0, .001], remote_fn=fast_remote)
        self.assert_timely(report)
        self.assertTrue(all(r['winner'] == 'remote' for r in report['records']))
        self.assertTrue(all(s['stage'] == 'prefix' for s in report['dispatch_schedule']))

    def test_failed_or_oversized_prefix_releases_reservation(self):
        class Broken(Model):
            def prefix(self, x, split):
                raise RuntimeError('prefix failed')
        class Oversized(Model):
            def prefix(self, x, split):
                return torch.ones(4)
        for model, status in ((Broken(), 'failed'), (Oversized(), 'rejected')):
            report = self.run_trace(model=model, offsets=[0])
            self.assertEqual(report['records'][0]['status'], status)

    def test_remote_winner_cancels_queued_recovery_without_leaking_lease(self):
        queued, cancelled = threading.Event(), threading.Event()
        class ObservedQueue(LocalQueue):
            def submit(self, *args, **kwargs):
                job = super().submit(*args, **kwargs)
                if job.request_id == '0' and job.stage == 'suffix':
                    queued.set()
                return job
            def cancel_queued(self, job):
                super().cancel_queued(job)
                if job and job.request_id == '0' and job.stage == 'suffix' and job.cancelled:
                    cancelled.set()
        class SlowSecondPrefix(Model):
            calls = 0
            def prefix(self, x, split):
                self.calls += 1
                if self.calls == 2 and not cancelled.wait(2):
                    raise RuntimeError('Test recovery was not cancelled')
                return x.clone()
        def quick_remote(*args):
            start = time.perf_counter()
            if not queued.wait(2):
                return dict(started=start, ended=time.perf_counter(), error='Test recovery never queued')
            return dict(started=start, ended=time.perf_counter(), prediction=0, compute_ms=1)
        with patch('dart.queued.LocalQueue', ObservedQueue):
            report = self.run_trace(model=SlowSecondPrefix(), offsets=[0, .002, .3], remote_fn=quick_remote,
                deadline_ms=2000, costs=dict(full=.04, prefix=.4, suffix=.03, activation_bytes=8))
        self.assert_timely(report)
        first = report['records'][0]
        self.assertEqual(first['winner'], 'remote')
        self.assertEqual(first['recovery_trigger_reason'], 'scheduled_drain')
        self.assertTrue(next(a for a in first['attempts'] if a['path'] == 'local')['skipped'])

    def test_forecast_does_not_count_executor_dispatch_delay_as_progress(self):
        gate = threading.Event()
        class BlockedQueue(LocalQueue):
            def __init__(self):
                super().__init__()
                entered = threading.Event()
                def block():
                    entered.set()
                    gate.wait(2)
                self.executor.submit(block)
                if not entered.wait(1):
                    raise RuntimeError('Test executor did not start')
        async def check():
            async def release():
                await asyncio.sleep(.12)
                gate.set()
            health = SimpleNamespace(available=True, generation=0, events=[], samples=[])
            release_task = asyncio.create_task(release())
            try:
                report = await _execute(self.args(), Model(),
                    dict(full=.04, prefix=.06, suffix=.03, activation_bytes=8),
                    [torch.tensor([1., 0.])], None, None, [0, .02], health, None, 'unused', 0)
            finally:
                gate.set()
                await release_task
            plan = report['records'][1]['early_admission']['split_schedule']
            self.assertTrue(plan['steps'][0]['active'])
            self.assertEqual(plan['steps'][0]['cost'], .06)
            self.assertEqual(len(plan['steps']), 4)
            self.assertEqual(len({(s['request_id'], s['stage']) for s in plan['steps']}), 4)
            self.assertGreater(report['records'][0]['prefix_attempt']['dispatch_delay_ms'], 50)
            self.assert_timely(report)
        with patch('dart.queued.LocalQueue', BlockedQueue), patch('dart.queued.manifest', return_value={}), patch('dart.queued.remote_attempt', remote):
            asyncio.run(asyncio.wait_for(check(), 4))

    def test_invalid_opt_in_is_rejected_before_network(self):
        for changes in ({'early_admission_reserve_slots': 0}, {'admission_scheduling': 'unknown'},
                        {'capacity_fallback': 'reject'}):
            args = self.args(**changes)
            args.arrival_offsets = []
            with self.assertRaises(ValueError):
                asyncio.run(execute(args, Model(), dict(full=.1, prefix=.1, suffix=.1, activation_bytes=8), [torch.ones(2)]))

    def test_cancellation_drains_reserved_prefixes_and_live_leases(self):
        for wait_for_remote in (False, True):
            stores = []
            class Store(ActivationStore):
                def __init__(self, limit):
                    super().__init__(limit)
                    stores.append(self)
            async def check():
                health = SimpleNamespace(available=True, generation=0, events=[], samples=[])
                task = asyncio.create_task(_execute(self.args(), Model(),
                    dict(full=.04, prefix=.06, suffix=.03, activation_bytes=8),
                    [torch.ones(2)], None, None, [0, .001], health, None, 'unused', 0))
                while not stores or not (stores[0].used if wait_for_remote else stores[0].reserved):
                    await asyncio.sleep(.001)
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
                self.assertEqual((stores[0].used, stores[0].reserved), (0, 0))
            with patch('dart.queued.ActivationStore', Store), patch('dart.queued.manifest', return_value={}), patch('dart.queued.remote_attempt', remote):
                asyncio.run(asyncio.wait_for(check(), 3))
