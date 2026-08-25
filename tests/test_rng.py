"""Seeded reproducibility and stream independence.

The paired per-seed detector comparison in the evaluation plan is only legitimate if
changing one factor does not perturb the others' random draws. That is the property tested
here, and it is the reason for independent substreams rather than one shared generator.
"""

from __future__ import annotations

import unittest

import numpy as np

from v2xguard.rng import STREAM_NAMES, RunRandom, split_seeds


class TestRunRandom(unittest.TestCase):
    def test_same_seed_reproduces_every_stream(self):
        a, b = RunRandom(42), RunRandom(42)
        for name in STREAM_NAMES:
            self.assertTrue(
                np.array_equal(a.stream(name).random(8), b.stream(name).random(8)),
                msg=f"stream {name} is not reproducible",
            )

    def test_different_seeds_give_different_draws(self):
        self.assertFalse(
            np.array_equal(RunRandom(1).gps_noise.random(8), RunRandom(2).gps_noise.random(8))
        )

    def test_streams_are_mutually_independent(self):
        """Draining one stream must not shift another."""
        reference = RunRandom(7).attack.random(5)
        perturbed = RunRandom(7)
        perturbed.channel_loss.random(1000)  # consume a different stream heavily
        perturbed.gps_noise.random(1000)
        self.assertTrue(np.array_equal(perturbed.attack.random(5), reference))

    def test_streams_are_distinct_from_each_other(self):
        rng = RunRandom(11)
        first = rng.gps_noise.random(5)
        second = RunRandom(11).channel_delay.random(5)
        self.assertFalse(np.array_equal(first, second))

    def test_unknown_stream_fails_loudly(self):
        with self.assertRaises(KeyError):
            RunRandom(0).stream("gps_nosie")

    def test_seed_type_and_range_are_enforced(self):
        with self.assertRaises(TypeError):
            RunRandom(1.5)  # type: ignore[arg-type]
        with self.assertRaises(TypeError):
            RunRandom(True)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            RunRandom(-1)

    def test_numpy_integers_are_accepted(self):
        self.assertEqual(RunRandom(np.int64(5)).seed, 5)

    def test_stream_order_is_frozen(self):
        """Reordering STREAM_NAMES would silently invalidate every archived seed."""
        self.assertEqual(
            STREAM_NAMES,
            ("gps_noise", "channel_delay", "channel_loss", "attack", "scenario", "reserved_1"),
        )


class TestSplitSeeds(unittest.TestCase):
    def test_split_is_disjoint_and_ordered(self):
        cal, test = split_seeds(range(1000, 1010), 4)
        self.assertEqual(cal, (1000, 1001, 1002, 1003))
        self.assertEqual(test, (1004, 1005, 1006, 1007, 1008, 1009))
        self.assertEqual(set(cal) & set(test), set())

    def test_test_seeds_are_reserved_before_calibration_runs(self):
        """The split is a pure function of the seed range, not of any run's outcome."""
        first = split_seeds(range(1000, 1010), 4)
        second = split_seeds(range(1000, 1010), 4)
        self.assertEqual(first, second)

    def test_rejects_duplicate_seeds(self):
        with self.assertRaises(ValueError):
            split_seeds([1, 1, 2], 1)

    def test_rejects_degenerate_splits(self):
        with self.assertRaises(ValueError):
            split_seeds(range(4), 0)
        with self.assertRaises(ValueError):
            split_seeds(range(4), 4)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
