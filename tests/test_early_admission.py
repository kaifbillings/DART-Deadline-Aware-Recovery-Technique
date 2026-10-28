import asyncio
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
import time
import unittest
from unittest.mock import patch

import torch

from dart.admission import EarlyAdmission
from dart.lifecycle import ActivationStore
from dart.queued import _execute, execute


class DecisionTests(unittest.TestCase):
    def decide(self, controller, **changes):
        values = dict(pending=0, remote_committed=0, helper_available=True,
                      activation_fits=True, split_feasible=True, full_feasible=True)
        return controller.decide(**dict(values, **changes))

    def test_pressure_and_hysteresis_use_real_remote_leases(self):
        c = EarlyAdmission(8, 3, 1)
        self.assertEqual(self.decide(c, pending=4)['route'], 'split')
        self.assertEqual(self.decide(c, pending=5)['route'], 'local')
        self.assertEqual(self.decide(c, pending=0, remote_committed=2)['reasons'], ['draining_hysteresis'])
        self.assertEqual(self.decide(c, pending=1, remote_committed=1)['route'], 'split')
        self.assertEqual(self.decide(c, remote_committed=5)['route'], 'local')

    def test_each_constraint_enters_local_mode_and_budget_fails_closed(self):
        for field in ('helper_available', 'activation_fits', 'split_feasible'):
            c = EarlyAdmission(8, 3, 1)
            self.assertEqual(self.decide(c, **{field: False})['route'], 'local')
            self.assertEqual(self.decide(c, **{field: False, 'full_feasible': False})['route'], 'reject')
            self.assertEqual(self.decide(c)['route'], 'split')

    def test_invalid_thresholds(self):
        for reserve, resume in ((0, 1), (8, 1), (3, 5), (3, -1), (1.5, 0), (True, 0)):
            with self.assertRaises(ValueError):
                EarlyAdmission(8, reserve, resume)


class ReservationTests(unittest.TestCase):
    def test_atomic_reservations_share_cap_with_live_leases(self):
        store = ActivationStore(16)
        with ThreadPoolExecutor(max_workers=8) as pool:
            accepted = list(pool.map(lambda key: store.reserve(str(key), 8), range(20)))
        self.assertEqual(sum(accepted), 2)
        keys = list(store.reservations)
        self.assertTrue(store.retain(keys[0], torch.ones(2)))
        self.assertEqual(store.used + store.reserved, 16)
        store.acquire(keys[0])
        store.release(keys[0])
        self.assertFalse(store.reserve('new', 8))
        store.release(keys[0])
        self.assertTrue(store.reserve('new', 8))
        for key in list(store.reservations):
            store.cancel_reservation(key)
            store.cancel_reservation(key)
        self.assertEqual((store.used, store.reserved, store.committed_peak), (0, 0, 16))

    def test_size_mismatch_does_not_consume_or_expand_reservation(self):
        store = ActivationStore(32)
        self.assertTrue(store.reserve('x', 8))
        self.assertFalse(store.retain('x', torch.ones(4)))
        self.assertEqual((store.used, store.reserved), (0, 8))
        with self.assertRaises(ValueError):
            store.reserve('x', 8)
        store.cancel_reservation('x')
        self.assertTrue(store.retain('x', torch.ones(4)))
        store.release('x')


class Model:
    device = 'cpu'
    identity = {}

    def prefix(self, x, split):
        time.sleep(.04)
        return x.clone()

    def full(self, x):
        return x.clone()

    def suffix(self, x, split):
        return x.clone()


def remote(*args):
    start = time.perf_counter()
    time.sleep(.3)
    return dict(started=start, ended=time.perf_counter(), prediction=0, compute_ms=1)


class RunnerTests(unittest.TestCase):
    def args(self, **changes):
        return SimpleNamespace(**dict(dict(max_live=4, activation_limit_bytes=16,
            fixed_ms=0, deadline_ms=2000, duration=.65, label=0, policy='immediate',
            split='layer2', transport_timeout=2, margin_ms=2000, guard_ms=0,
            pressure_reserve_slots=0, capacity_fallback='local',
            early_admission_reserve_slots=2, admission_resume_pending=0), **changes))

    def run_trace(self, model=None, offsets=None, costs=None, **changes):
        health = SimpleNamespace(available=True, generation=0, events=[], samples=[])
        with patch('dart.queued.remote_attempt', remote), patch('dart.queued.manifest', return_value={}):
            return asyncio.run(_execute(self.args(**changes), model or Model(),
                costs or dict(full=.01, prefix=.06, suffix=.01, activation_bytes=8),
                [torch.tensor([1., 0.])], None, None,
                offsets or [0, .001, .002, .15, .6], health, None, 'unused', 0))

    def test_shared_wrapper_routes_before_prefix_and_resumes_after_drain(self):
        for policy in ('fixed', 'adaptive', 'immediate', 'deadline'):
            with self.subTest(policy=policy):
                r = self.run_trace(policy=policy)
                records = r['records']
                self.assertTrue(all(v['status'] == 'completed' for v in records))
                self.assertEqual([v['early_admission']['route'] for v in records], ['split', 'split', 'local', 'local', 'split'])
                self.assertNotIn('prefix_attempt', records[2])
                self.assertEqual(records[2]['early_admission']['activation_reserved'], 16)
                self.assertEqual(records[3]['early_admission']['remote_live'], 2)
                self.assertGreater(records[1]['early_admission']['recovery_debt_seconds'], 0)
                self.assertEqual(r['work']['admission_full_executions'], 2)
                # Adaptive learns from the first two replies; its final remote
                # reply may win before a local continuation is necessary.
                self.assertIn(r['work']['executed_local_continuations'], (2, 3) if policy == 'adaptive' else (3,))
                self.assertEqual(r['activation_committed_peak_bytes'], 16)
                self.assertEqual(r['activation_reserved_remaining_bytes'], 0)
                self.assertEqual(r['activation_remaining_bytes'], 0)
                self.assertEqual(r['remote_remaining_requests'], 0)
                self.assertLessEqual(r['pending_peak_requests'], 4)
                self.assertLessEqual(r['remote_peak_requests'], 4)
                self.assertEqual(sum(v['duplicate_results'] for v in records), r['work']['executed_local_continuations'])

    def test_infeasible_local_route_rejects_without_prefix(self):
        r = self.run_trace(costs=dict(full=3, prefix=.06, suffix=.01, activation_bytes=8))
        self.assertEqual(r['records'][2]['rejection_reason'], 'admission_completion_budget')
        self.assertNotIn('prefix_attempt', r['records'][2])
        self.assertEqual(r['activation_reserved_remaining_bytes'], 0)

    def test_new_local_work_must_fit_older_requests_budget(self):
        r = self.run_trace(policy='fixed', fixed_ms=1000, deadline_ms=500,
            early_admission_reserve_slots=3, offsets=[0, .15],
            costs=dict(full=.4, prefix=.06, suffix=.01, activation_bytes=8))
        decision = r['records'][1]['early_admission']
        budget = decision['budget_seconds']
        self.assertEqual(budget['deadline'], r['records'][0]['deadline'])
        self.assertEqual(decision['recovery_debt_request_ids'], ['0'])
        self.assertEqual(r['records'][1]['rejection_reason'], 'admission_completion_budget')
        self.assertLess(budget['now'] + budget['queue'] + .4, r['records'][1]['deadline'])

    def test_prefix_failure_and_size_mismatch_release_promises(self):
        class Broken(Model):
            def prefix(self, x, split):
                raise RuntimeError('prefix failed')
        class Oversized(Model):
            def prefix(self, x, split):
                return torch.ones(4)
        for model, status in ((Broken(), 'failed'), (Oversized(), 'rejected')):
            r = self.run_trace(model=model, offsets=[0])
            self.assertEqual(r['records'][0]['status'], status)
            self.assertEqual(r['activation_reserved_remaining_bytes'], 0)
            self.assertEqual(r['activation_remaining_bytes'], 0)

    def test_controls_do_not_gain_admission_wrapper(self):
        for policy in ('local', 'no_recovery'):
            r = self.run_trace(policy=policy, offsets=[0])
            self.assertNotIn('early_admission', r['records'][0])
            self.assertEqual(r['work']['admission_full_executions'], 0)

    def test_invalid_configuration_fails_before_network(self):
        for changes, costs in (({'early_admission_reserve_slots': 4}, {'activation_bytes': 8}),
                               ({'capacity_fallback': 'reject'}, {'activation_bytes': 8}),
                               ({}, {})):
            args = self.args(**changes)
            args.arrival_offsets = []
            with self.assertRaises(ValueError):
                asyncio.run(execute(args, Model(), dict(full=.1, prefix=.1, suffix=.1, **costs), [torch.ones(2)]))

    def test_cancelled_runner_drains_reserved_prefixes(self):
        stores = []
        class Store(ActivationStore):
            def __init__(self, limit):
                super().__init__(limit)
                stores.append(self)
        async def check():
            health = SimpleNamespace(available=True, generation=0, events=[], samples=[])
            task = asyncio.create_task(_execute(self.args(), Model(),
                dict(full=.01, prefix=.06, suffix=.01, activation_bytes=8),
                [torch.ones(2)], None, None, [0, .001], health, None, 'unused', 0))
            while not stores or stores[0].reserved != 16:
                await asyncio.sleep(.001)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            self.assertEqual((stores[0].used, stores[0].reserved), (0, 0))
        with patch('dart.queued.ActivationStore', Store), patch('dart.queued.manifest', return_value={}):
            asyncio.run(asyncio.wait_for(check(), 3))

    def test_cancellation_waits_for_live_remote_lease_and_releases_owner(self):
        stores = []
        class Store(ActivationStore):
            def __init__(self, limit):
                super().__init__(limit)
                stores.append(self)
        async def check():
            health = SimpleNamespace(available=True, generation=0, events=[], samples=[])
            task = asyncio.create_task(_execute(self.args(policy='deadline', margin_ms=0), Model(),
                dict(full=.01, prefix=.06, suffix=.01, activation_bytes=8),
                [torch.ones(2)], None, None, [0], health, None, 'unused', 0))
            while not stores or not stores[0].items:
                await asyncio.sleep(.001)
            self.assertEqual(stores[0].used, 8)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            self.assertEqual((stores[0].used, stores[0].reserved), (0, 0))
        with patch('dart.queued.ActivationStore', Store), patch('dart.queued.manifest', return_value={}), patch('dart.queued.remote_attempt', remote):
            asyncio.run(asyncio.wait_for(check(), 3))

    def test_remote_completion_while_another_prefix_is_queued(self):
        def fast_remote(*args):
            start = time.perf_counter()
            time.sleep(.005)
            return dict(started=start, ended=time.perf_counter(), prediction=0, compute_ms=1)
        health = SimpleNamespace(available=True, generation=0, events=[], samples=[])
        with patch('dart.queued.remote_attempt', fast_remote), patch('dart.queued.manifest', return_value={}):
            r = asyncio.run(_execute(self.args(), Model(),
                dict(full=.01, prefix=.06, suffix=.01, activation_bytes=8),
                [torch.tensor([1., 0.])], None, None, [0, .001, .2], health, None, 'unused', 0))
        self.assertTrue(all(v['status'] == 'completed' for v in r['records']))
        self.assertEqual(r['records'][-1]['early_admission']['route'], 'split')
        self.assertLessEqual(r['activation_committed_peak_bytes'], 16)
        self.assertEqual((r['activation_remaining_bytes'], r['activation_reserved_remaining_bytes']), (0, 0))

    def test_helper_loss_during_prefix_recovers_then_routes_new_work_locally(self):
        health = SimpleNamespace(available=True, generation=0, events=[], samples=[])
        class LosingHelperModel(Model):
            def prefix(self, x, split):
                health.available = False
                return x.clone()
        with patch('dart.queued.remote_attempt') as attempt, patch('dart.queued.manifest', return_value={}):
            r = asyncio.run(_execute(self.args(policy='fixed', fixed_ms=1000), LosingHelperModel(),
                dict(full=.01, prefix=.06, suffix=.01, activation_bytes=8),
                [torch.tensor([1., 0.])], None, None, [0, .15], health, None, 'unused', 0))
        attempt.assert_not_called()
        self.assertEqual(r['records'][0]['offload_skipped'], 'helper_unavailable_after_prefix')
        self.assertEqual(r['records'][1]['early_admission']['route'], 'local')
        self.assertTrue(all(v['status'] == 'completed' for v in r['records']))
        self.assertEqual((r['activation_remaining_bytes'], r['activation_reserved_remaining_bytes']), (0, 0))
