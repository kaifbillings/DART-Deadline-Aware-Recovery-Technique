import asyncio
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import torch

from dart.admission import capacity_fallback_enabled, can_finish_local
from dart.queued import _execute, execute


class TinyModel:
    device = 'cpu'
    identity = {}

    def prefix(self, tensor, split):
        time.sleep(.04)
        return tensor

    def suffix(self, tensor, split):
        time.sleep(.002)
        return tensor

    def full(self, tensor):
        time.sleep(.002)
        return tensor


def delayed_remote(*args):
    started = time.perf_counter()
    time.sleep(.8)
    return dict(started=started, ended=time.perf_counter(), prediction=0, compute_ms=1)


class AdmissionTests(unittest.TestCase):
    def test_shared_rules_and_unchanged_controls(self):
        for policy in ('fixed', 'adaptive', 'immediate', 'deadline'):
            self.assertTrue(capacity_fallback_enabled(policy, 'local'))
            self.assertFalse(capacity_fallback_enabled(policy, 'reject'))
        for policy in ('local', 'no_recovery'):
            self.assertFalse(capacity_fallback_enabled(policy, 'local'))
        with self.assertRaises(ValueError):
            capacity_fallback_enabled('deadline', 'unbounded')

    def test_budget_includes_queue_compute_overhead_guard(self):
        budget = dict(now=1, deadline=2, queue=.5, compute=.25, overhead=.125, guard=.125)
        self.assertTrue(can_finish_local(**budget))
        self.assertFalse(can_finish_local(**dict(budget, guard=.126)))
        self.assertFalse(can_finish_local(now=2, deadline=2, queue=0, compute=0))
        with self.assertRaises(ValueError):
            can_finish_local(**dict(budget, queue=float('nan')))

    def run_trace(self, policy='immediate', mode='local', byte_limit=64, full_cost=.003, reserve_slots=0, margin_ms=500, model=None):
        args = SimpleNamespace(max_live=2, activation_limit_bytes=byte_limit,
            fixed_ms=0, deadline_ms=500, duration=.35, label=0, policy=policy,
            split='layer2', transport_timeout=2, margin_ms=margin_ms, guard_ms=0,
            pressure_reserve_slots=reserve_slots,
            capacity_fallback=mode)
        health = SimpleNamespace(available=True, generation=0, events=[], samples=[])
        with patch('dart.queued.remote_attempt', delayed_remote), patch('dart.queued.manifest', return_value={}):
            return asyncio.run(_execute(args, model or TinyModel(),
                dict(full=full_cost, prefix=.05, suffix=.003), [torch.tensor([1., 0.])],
                None, None, [0, .15, .151, .30], health, None, 'unused', 0))

    def test_both_fallback_paths_keep_remote_leases_and_count_work(self):
        for policy in ('immediate', 'fixed', 'adaptive', 'deadline'):
            with self.subTest(policy=policy):
                report = self.run_trace(policy)
                records = report['records']
                self.assertTrue(all(r['status'] == 'completed' and r['prediction'] == 0 for r in records))
                self.assertEqual(records[2]['offload_skipped'], 'remote_capacity_after_prefix')
                self.assertEqual(records[3]['offload_skipped'], 'remote_capacity_at_arrival')
                self.assertEqual(records[3]['remote_live_at_arrival'], 2)
                self.assertTrue(records[2]['capacity_budget_seconds']['feasible'])
                self.assertTrue(records[3]['capacity_budget_seconds']['feasible'])
                self.assertEqual(report['remote_peak_requests'], 2)
                self.assertEqual(report['remote_remaining_requests'], 0)
                self.assertEqual(sum(a['path'] == 'remote' for r in records for a in r['attempts']), 2)
                self.assertEqual(report['activation_remaining_bytes'], 0)
                self.assertLessEqual(report['activation_peak_bytes'], 64)
                self.assertEqual(report['work']['capacity_full_executions'], 1)
                self.assertEqual(report['work']['capacity_suffix_executions'], 1)
                self.assertEqual(report['work']['executed_local_continuations'], 3)
                self.assertGreater(report['work']['local_execution_ms'], 0)
                self.assertEqual(sum(r['duplicate_results'] for r in records), 2)

    def test_legacy_mode_still_rejects_remote_capacity(self):
        report = self.run_trace(mode='reject')
        self.assertEqual(sum(r.get('rejection_reason') == 'remote_limit' for r in report['records']), 2)
        self.assertEqual(report['work']['capacity_full_executions'], 0)
        self.assertEqual(report['work']['capacity_suffix_executions'], 0)

    def test_no_recovery_does_not_gain_local_fallback(self):
        report = self.run_trace(policy='no_recovery', reserve_slots=1)
        self.assertFalse(any(a['path'] == 'local' for r in report['records'] for a in r['attempts']))
        self.assertTrue(any(r.get('rejection_reason') == 'pending_limit' for r in report['records']))
        self.assertEqual(report['activation_remaining_bytes'], 0)

    def test_activation_limit_stays_enforced(self):
        report = self.run_trace(byte_limit=8)
        self.assertTrue(any(r.get('rejection_reason') == 'activation_limit' for r in report['records']))
        self.assertLessEqual(report['activation_peak_bytes'], 8)
        self.assertEqual(report['activation_remaining_bytes'], 0)

    def test_infeasible_full_fallback_is_rejected(self):
        report = self.run_trace(full_cost=1)
        self.assertEqual(report['records'][3]['rejection_reason'], 'capacity_deadline_budget')
        self.assertEqual(report['work']['capacity_full_executions'], 0)
        self.assertFalse(report['records'][3]['capacity_budget_seconds']['feasible'])
        self.assertEqual(report['activation_remaining_bytes'], 0)

    def test_pressure_response_precedes_timer_without_extra_capacity(self):
        report = self.run_trace(policy='deadline', reserve_slots=1, margin_ms=0)
        records = report['records']
        accelerated = [r for r in records if r.get('recovery_trigger_reason') == 'pending_pressure']
        self.assertTrue(accelerated)
        self.assertTrue(all(r['status'] == 'completed' for r in records))
        self.assertLessEqual(report['pending_peak_requests'], 2)
        self.assertEqual(report['remote_peak_requests'], 2)
        self.assertEqual(report['remote_remaining_requests'], 0)
        self.assertEqual(report['activation_remaining_bytes'], 0)
        for record in accelerated:
            self.assertLess(record['actual_trigger'], record['policy_trigger'])
            self.assertGreaterEqual(record['pending_at_recovery'], 1)
            for other in records:
                if other is record:
                    continue
                for attempt in other['attempts']:
                    if attempt['path'] == 'local' and 'ended' in attempt:
                        self.assertFalse(attempt['queued_at'] <= record['actual_trigger'] < attempt['ended'])

    def test_invalid_pressure_settings_fail_before_network_access(self):
        for reserve, mode in ((-1, 'local'), (2, 'local'), (.5, 'local'), (1, 'reject')):
            with self.subTest(reserve=reserve, mode=mode):
                args = SimpleNamespace(arrival_offsets=[], duration=1, max_live=2,
                    pressure_reserve_slots=reserve, capacity_fallback=mode)
                with self.assertRaisesRegex(ValueError, 'Pressure reserve'):
                    asyncio.run(execute(args, TinyModel(), dict(full=.1, prefix=.1, suffix=.1), [torch.tensor([1., 0.])]))

    def test_finished_continuation_does_not_retain_an_unleased_activation(self):
        import weakref
        class TrackingModel(TinyModel):
            def __init__(self):
                self.activations = []
                self.alive_at_full = []
            def prefix(self, tensor, split):
                time.sleep(.04)
                activation = tensor.clone()
                self.activations.append(weakref.ref(activation))
                return activation
            def suffix(self, tensor, split):
                time.sleep(.002)
                return tensor.clone()
            def full(self, tensor):
                self.alive_at_full.append(sum(ref() is not None for ref in self.activations))
                return tensor.clone()
        model = TrackingModel()
        report = self.run_trace(model=model)
        self.assertTrue(all(r['status'] == 'completed' for r in report['records']))
        # Two real network attempts still own tensors; the completed capacity
        # continuation must not be held by job closures, futures, or loop locals.
        self.assertEqual(model.alive_at_full, [2])
        self.assertFalse(any(ref() is not None for ref in model.activations))
