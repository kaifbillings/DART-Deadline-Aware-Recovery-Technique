from concurrent.futures import ThreadPoolExecutor
import unittest
import torch

from dart.analysis import score, paired_interval
from dart.lifecycle import Registry, ActivationStore
from dart.policies import trigger_at, queue_delay, AdaptiveTimeout


class PolicyTests(unittest.TestCase):
    def test_deadline_example_and_queue_change(self):
        values = dict(offload=.02, deadline=.1, suffix=.04, overhead=.005)
        self.assertAlmostEqual(trigger_at("deadline", **values), .055)
        self.assertAlmostEqual(trigger_at("deadline", queue=.01, **values), .045)
        self.assertAlmostEqual(trigger_at("deadline", margin=.01, guard=.001, **values), .044)
        self.assertEqual(trigger_at("deadline", queue=1, **values), .02)

    def test_baselines_and_explicit_failure(self):
        values = dict(offload=1, deadline=2, fixed=.1, adaptive=.2)
        self.assertEqual(trigger_at("immediate", **values), 1)
        self.assertAlmostEqual(trigger_at("fixed", **values), 1.1)
        self.assertAlmostEqual(trigger_at("adaptive", **values), 1.2)
        self.assertEqual(trigger_at("no_recovery", transport_failed=True, **values), float("inf"))
        self.assertEqual(trigger_at("fixed", transport_failed=True, **values), 1)

    def test_queue_residual_and_invalid_cost(self):
        self.assertAlmostEqual(queue_delay(.1, .04, [.02, .03]), .11)
        self.assertEqual(queue_delay(.1, .2, []), 0)
        with self.assertRaises(ValueError):
            queue_delay(.1, 0, [-1])

    def test_adaptive_observation_and_censoring(self):
        estimator = AdaptiveTimeout(mean=.1, deviation=.02, alpha=.5, multiplier=2)
        estimator.observe(None)
        self.assertAlmostEqual(estimator.timeout, .14)
        estimator.observe(.2)
        self.assertAlmostEqual(estimator.mean, .15)
        self.assertAlmostEqual(estimator.deviation, .06)


class LifecycleTests(unittest.TestCase):
    def test_concurrent_exactly_once(self):
        r = Registry()
        r.submit("a", 10)
        with ThreadPoolExecutor(2) as pool:
            outcomes = list(pool.map(lambda name: r.complete("a", name, 5, 2), ["local", "remote"]))
        self.assertEqual(sum(outcomes), 1)
        self.assertEqual(r.requests["a"].duplicate_results, 1)

    def test_expiry_and_rejection_cannot_complete(self):
        r = Registry()
        r.submit("a", 2)
        r.expire("a", 2)
        self.assertFalse(r.complete("a", "remote", 3, 0))
        r.submit("b", 2, admitted=False)
        self.assertFalse(r.complete("b", "local", 1, 0))
        self.assertEqual(r.requests["b"].status, "rejected")
        with self.assertRaises(ValueError):
            r.submit("a", 3)

    def test_activation_survives_terminal_until_attempt_releases(self):
        store = ActivationStore(16)
        self.assertTrue(store.retain("a", torch.zeros(4)))
        store.acquire("a")
        store.release("a")
        self.assertEqual(store.used, 16)
        self.assertFalse(store.retain("b", torch.zeros(1)))
        store.release("a")
        self.assertEqual(store.used, 0)
        self.assertEqual(store.peak, 16)


class AnalysisTests(unittest.TestCase):
    def test_all_submissions_in_denominator(self):
        records = [dict(request_id=str(i), arrival=0, deadline=1, completion=.5,
                        prediction=2, label=2, status="completed") for i in range(4)]
        records[1]["prediction"] = 3
        records[2]["status"] = "expired"
        records[3]["status"] = "rejected"
        result = score(records)
        self.assertEqual(result["J"], .25)
        self.assertEqual(result["deadline_completion_rate"], .5)
        records[0]["label"] = None
        self.assertIsNone(score(records)["J"])
        with self.assertRaises(ValueError):
            score([records[0], records[0]])

    def test_paired_bootstrap_and_missing_pairs(self):
        result = paired_interval({"a": .4, "b": .5}, {"a": .2, "b": .3})
        self.assertAlmostEqual(result["lower_95"], .2)
        self.assertAlmostEqual(result["upper_95"], .2)
        with self.assertRaises(ValueError):
            paired_interval({"a": .1}, {"b": .2})
