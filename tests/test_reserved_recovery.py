"""Functional comparisons, not evidence of hardware service preservation."""
import asyncio
import time
import unittest
from unittest.mock import patch
import torch
import test_scheduling as fixtures
from dart.queued import execute


def timely_remote(*args):
    start = time.perf_counter()
    time.sleep(.3)
    return dict(started=start, ended=time.perf_counter(), prediction=0, compute_ms=1)


class ReservedRecoveryTests(unittest.TestCase):
    def run_trace(self, **kwargs):
        return fixtures.ScheduledRunnerTests().run_trace(recovery_dispatch='reserved', **kwargs)

    def assert_timely(self, report):
        fixtures.ScheduledRunnerTests().assert_timely(report)

    def test_local_mode_preserves_slack_and_avoids_eager_continuation(self):
        options = dict(remote_fn=timely_remote, early_admission_reserve_slots=3, offsets=[0, .1])
        eager = fixtures.ScheduledRunnerTests().run_trace(**options)
        reserved = self.run_trace(**options)
        self.assert_timely(eager)
        self.assert_timely(reserved)
        self.assertEqual(eager['work']['executed_local_continuations'], 1)
        self.assertEqual(reserved['work']['executed_local_continuations'], 0)
        self.assertEqual(reserved['records'][1]['early_admission']['route'], 'local')
        self.assertEqual(reserved['records'][0]['winner'], 'remote')
        self.assertIn('fits_before_reserved_recovery', [s['reason'] for s in reserved['dispatch_schedule']])

    def test_pressure_alone_does_not_force_recovery(self):
        report = self.run_trace(remote_fn=timely_remote, early_admission_reserve_slots=3,
                                pressure_reserve_slots=3, offsets=[0, .1])
        self.assert_timely(report)
        self.assertEqual(report['work']['executed_local_continuations'], 0)

    def test_stall_still_recovers_even_with_idle_worker_and_local_mode(self):
        report = self.run_trace(early_admission_reserve_slots=3, offsets=[0, .1])
        self.assert_timely(report)
        self.assertEqual(report['records'][0]['recovery_trigger_reason'], 'deadline_reservation')
        self.assertEqual(report['records'][0]['winner'], 'local')

    def test_unsafe_full_work_cannot_jump_ahead_of_old_recovery(self):
        report = self.run_trace(early_admission_reserve_slots=3, offsets=[0, .15],
            costs=dict(full=.4, prefix=.06, suffix=.03, activation_bytes=8))
        self.assert_timely(report)
        old, new = report['records']
        attempt = next(a for a in old['attempts'] if a['path'] == 'local')
        self.assertEqual(old['recovery_trigger_reason'], 'deadline_reservation')
        self.assertLessEqual(attempt['ended'], new['attempts'][0]['started'])

    def test_policy_timers_remain_enabled_for_all_recovering_policies(self):
        for policy in ('fixed', 'adaptive', 'immediate', 'deadline'):
            with self.subTest(policy=policy):
                report = self.run_trace(policy=policy, fixed_ms=20, offsets=[0], margin_ms=100)
                self.assert_timely(report)
                self.assertEqual(report['records'][0]['recovery_trigger_reason'], 'policy_timer')

    def test_real_overload_still_rejects_and_is_counted(self):
        report = self.run_trace(early_admission_reserve_slots=3,
            costs=dict(full=.7, prefix=.06, suffix=.03, activation_bytes=8))
        self.assertEqual(report['summary']['submitted'], 2)
        self.assertEqual(report['summary']['rejected'], 1)

    def test_controls_remain_unchanged(self):
        for policy in ('local', 'no_recovery'):
            report = self.run_trace(policy=policy, offsets=[0])
            self.assertEqual(report['dispatch_schedule'], [])
            self.assertNotIn('early_admission', report['records'][0])

    def test_transport_failure_recovers_without_waiting_for_timer(self):
        def failed(*args):
            now = time.perf_counter()
            return dict(started=now, ended=now, error='offline')
        report = self.run_trace(remote_fn=failed, offsets=[0])
        self.assert_timely(report)
        self.assertEqual(report['records'][0]['winner'], 'local')
        self.assertLess(report['records'][0]['actual_trigger']-report['source_start'], .3)

    def test_invalid_combination_fails_before_network(self):
        args = fixtures.ScheduledRunnerTests().args(admission_scheduling='aggregate', recovery_dispatch='reserved')
        args.arrival_offsets = []
        with self.assertRaises(ValueError):
            asyncio.run(execute(args, fixtures.Model(), dict(full=.1, prefix=.1, suffix=.1, activation_bytes=8), [torch.ones(2)]))

    def test_cancellation_and_remote_winner_lifetimes_in_reserved_mode(self):
        # Reuse the existing lifetime scenarios with only the dispatch treatment
        # changed, preserving their event synchronization and resource assertions.
        original = fixtures.ScheduledRunnerTests.args
        def args(case, **changes):
            return original(case, **dict(changes, recovery_dispatch='reserved'))
        with patch.object(fixtures.ScheduledRunnerTests, 'args', args):
            case = fixtures.ScheduledRunnerTests()
            case.test_cancellation_drains_reserved_prefixes_and_live_leases()
            case.test_remote_win_removes_virtual_work_while_next_prefix_waits()
            case.test_failed_or_oversized_prefix_releases_reservation()
