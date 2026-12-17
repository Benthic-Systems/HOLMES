"""Hard-limit integrity tests (pure, no frozen data needed)."""

import unittest

from holmes.hardlimits import (
    FAIL,
    HARD_LIMITS,
    UNKNOWN,
    o1_hard_limit_block,
    run_all_probes,
)


class TestHardLimits(unittest.TestCase):
    def test_all_eight_declared(self):
        self.assertEqual(sorted(HARD_LIMITS), ["L-%d" % i for i in range(1, 9)])

    def test_probes_never_return_a_number(self):
        probes = run_all_probes()
        self.assertEqual(len(probes), 8)
        self.assertEqual([p["limit"] for p in probes], ["L-%d" % i for i in range(1, 9)])
        for probe in probes:
            self.assertIn(probe["verdict"], (UNKNOWN, FAIL), probe)
            self.assertIsNone(probe["value"], probe)

    def test_double_count_probe_fails(self):
        from holmes.hardlimits import probe_displayed_atk_plus_fou

        probe = probe_displayed_atk_plus_fou()
        self.assertEqual(probe["verdict"], FAIL)
        self.assertIsNone(probe["value"])

    def test_o1_block_declares_every_limit(self):
        block = o1_hard_limit_block()
        self.assertEqual(sorted(block), ["L-%d" % i for i in range(1, 9)])
        for entry in block.values():
            self.assertIn("status", entry)
            self.assertIn("note", entry)

    def test_every_probe_is_documented_and_unique(self):
        probes = run_all_probes()
        limits = [p["limit"] for p in probes]
        self.assertEqual(len(limits), len(set(limits)))
        for probe in probes:
            self.assertIn(probe["limit"], HARD_LIMITS)
            self.assertTrue(probe["probe"])
            self.assertTrue(probe["reason"])
            self.assertIsInstance(probe["request"], dict)


if __name__ == "__main__":
    unittest.main()
