import unittest

from dart.planning import arrivals, make_plan


class PlanningTests(unittest.TestCase):
    def test_fixed_and_reproducible_bursts(self):
        self.assertEqual(arrivals(2, 2, 0), [0, .5, 1, 1.5])
        self.assertEqual(arrivals(20, 10, 3, "bursty"), arrivals(20, 10, 3, "bursty"))
        self.assertNotEqual(arrivals(20, 10, 3, "bursty"), arrivals(20, 10, 4, "bursty"))

    def test_paired_matrix_shares_traces(self):
        plan = make_plan(10, 100, 1)
        self.assertEqual(len(plan["runs"]), 540)
        for start in range(0, 540, 6):
            block = plan["runs"][start:start + 6]
            self.assertEqual(len({r["policy"] for r in block}), 6)
            self.assertTrue(all(r["arrivals_seconds"] == block[0]["arrivals_seconds"] for r in block))
            self.assertTrue(all(r["outage_intervals_seconds"] == block[0]["outage_intervals_seconds"] for r in block))

    def test_invalid_profile_and_seed_count(self):
        with self.assertRaises(ValueError):
            make_plan(0, 10)
        with self.assertRaises(ValueError):
            make_plan(10, 10, seeds=1)
