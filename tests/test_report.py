"""Report rendering: the claims the Markdown is allowed to make.

A report is where a study either states its uncertainty or quietly hides it, so the parts
that decide *what gets tabulated* are tested here rather than left to the end-to-end smoke
test. Three claims:

* a criterion on which no detector pair differed is stated in a sentence, not tabulated as
  a column of zeros that reads as "the detectors are interchangeable";
* a ranking flip is labelled as beyond noise only when a paired interval excludes zero, and
  a single seed is never enough;
* the detectability table pairs the *best* detection with the *worst* harm, so an attack
  cannot look benign because one detector happened to handle it.
"""

from __future__ import annotations

import unittest

from v2xguard.experiment.report import (
    _detectability_lines,
    _excludes_zero,
    _fmt_interval,
    _is_informative,
    _paired_entries,
)
from v2xguard.safety.metrics import Interval


def _row(
    *,
    detector_id="plausibility",
    attack_level="spoof_lateral_large",
    disturbance_level="nominal",
    seed=1000,
    f1=0.9,
    gap=10.0,
    drac=4.0,
    missed=False,
):
    return {
        "detector_id": detector_id,
        "attack_level": attack_level,
        "disturbance_level": disturbance_level,
        "seed": seed,
        "cls_f1": f1,
        "safe_collision": False,
        "safe_min_gap_m": gap,
        "safe_max_drac_mps2": drac,
        "safe_missed_warning": missed,
    }


class TestFormatInterval(unittest.TestCase):
    def test_an_undefined_difference_is_not_a_zero(self):
        self.assertEqual(_fmt_interval(Interval(None, None, None, 0)), "n/a")

    def test_a_single_seed_gets_no_interval(self):
        """One run has no spread, and printing [x, x] would imply it had been measured."""
        self.assertEqual(_fmt_interval(Interval(1.5, 1.5, 1.5, 1)), "+1.500")

    def test_the_sign_is_always_explicit(self):
        self.assertEqual(
            _fmt_interval(Interval(0.25, -0.1, 0.6, 8)), "+0.250 [-0.100, +0.600]"
        )
        self.assertTrue(_fmt_interval(Interval(-2.0, -3.0, -1.0, 8)).startswith("-2.000"))


class TestExcludesZero(unittest.TestCase):
    def test_an_interval_clear_of_zero_counts(self):
        self.assertTrue(_excludes_zero(Interval(3.1, 3.0, 3.2, 12)))
        self.assertTrue(_excludes_zero(Interval(-0.7, -0.8, -0.6, 12)))

    def test_an_interval_straddling_zero_does_not(self):
        self.assertFalse(_excludes_zero(Interval(1.63, -0.56, 3.83, 12)))

    def test_an_interval_touching_zero_does_not(self):
        """A boundary case is not evidence; the inclusive test is the conservative one."""
        self.assertFalse(_excludes_zero(Interval(0.09, 0.0, 0.28, 12)))

    def test_one_seed_is_never_beyond_noise(self):
        self.assertFalse(_excludes_zero(Interval(5.0, 5.0, 5.0, 1)))

    def test_an_undefined_difference_is_never_beyond_noise(self):
        self.assertFalse(_excludes_zero(Interval(None, None, None, 0)))


class TestIsInformative(unittest.TestCase):
    """The guard that keeps the vacuous zeros table from coming back.

    The first campaign paired every detector on collision rate, which the fallback policy
    held at zero in all 1080 runs, and printed eighteen rows of ``+0.000`` -- inviting the
    conclusion that detector choice does not matter, while the distance criteria differed by
    three metres with intervals well clear of zero.
    """

    def _entries(self, points):
        return [("attack", "a", "b", Interval(p, p, p, 12)) for p in points]

    def test_all_zero_differences_are_not_informative(self):
        self.assertFalse(_is_informative(self._entries([0.0, 0.0, 0.0])))

    def test_one_real_difference_is_enough(self):
        self.assertTrue(_is_informative(self._entries([0.0, 0.0, -3.1])))

    def test_undefined_differences_are_not_informative(self):
        self.assertFalse(
            _is_informative([("attack", "a", "b", Interval(None, None, None, 0))])
        )

    def test_floating_point_dust_is_not_a_difference(self):
        self.assertFalse(_is_informative(self._entries([1e-15, -1e-15])))

    def test_no_entries_at_all_is_not_informative(self):
        self.assertFalse(_is_informative([]))


class TestPairedEntries(unittest.TestCase):
    def setUp(self) -> None:
        self.rows = [
            _row(detector_id="plausibility", seed=s, gap=10.0) for s in (1000, 1001)
        ] + [_row(detector_id="combined", seed=s, gap=13.0) for s in (1000, 1001)]

    def test_every_attack_and_pair_gets_an_entry_in_a_stable_order(self):
        entries = _paired_entries(
            self.rows,
            "safe_min_gap_m",
            "nominal",
            [("combined", "plausibility")],
            ["spoof_lateral_large", "replay_short"],
        )
        self.assertEqual(
            [(e[0], e[1], e[2]) for e in entries],
            [
                ("spoof_lateral_large", "combined", "plausibility"),
                ("replay_short", "combined", "plausibility"),
            ],
        )

    def test_the_difference_is_first_minus_second(self):
        entries = _paired_entries(
            self.rows,
            "safe_min_gap_m",
            "nominal",
            [("combined", "plausibility")],
            ["spoof_lateral_large"],
        )
        self.assertAlmostEqual(entries[0][3].point, 3.0)

    def test_a_condition_nobody_ran_yields_an_undefined_difference(self):
        entries = _paired_entries(
            self.rows,
            "safe_min_gap_m",
            "nominal",
            [("combined", "plausibility")],
            ["replay_long"],
        )
        self.assertIsNone(entries[0][3].point)


class TestDetectabilityLines(unittest.TestCase):
    def _table(self, rows, attacks):
        lines = _detectability_lines(rows, "nominal", attacks)
        return [line.split("|")[1:-1] for line in lines[2:]]

    def test_the_best_detector_sets_the_f1_and_the_worst_run_sets_the_harm(self):
        """Otherwise an attack looks survivable because one detector coped with it."""
        rows = [
            _row(detector_id="plausibility", f1=0.95, gap=12.0, drac=3.0),
            _row(detector_id="trajectory", f1=0.20, gap=0.4, drac=32.0, missed=True),
        ]
        cells = self._table(rows, ["spoof_lateral_large"])[0]
        self.assertEqual(cells[1].strip(), "0.950")
        self.assertEqual(cells[2].strip(), "0.40")
        self.assertEqual(cells[3].strip(), "32.00")
        self.assertEqual(cells[4].strip(), "0.50")

    def test_an_attack_no_detector_scored_reports_no_f1_rather_than_zero(self):
        """F1 is undefined on a benign run; printing 0.000 would invent a measurement."""
        rows = [_row(attack_level="benign", f1=None)]
        cells = self._table(rows, ["benign"])[0]
        self.assertEqual(cells[1].strip(), "n/a")

    def test_only_the_requested_disturbance_level_contributes(self):
        rows = [
            _row(disturbance_level="nominal", gap=12.0),
            _row(disturbance_level="degraded", gap=0.5),
        ]
        cells = self._table(rows, ["spoof_lateral_large"])[0]
        self.assertEqual(cells[2].strip(), "12.00")

    def test_an_attack_with_no_runs_is_skipped_not_rendered_empty(self):
        self.assertEqual(self._table([_row()], ["replay_long"]), [])

    def test_the_rows_follow_the_requested_attack_order(self):
        rows = [_row(attack_level="benign"), _row(attack_level="replay_short")]
        table = self._table(rows, ["replay_short", "benign"])
        self.assertEqual([cells[0].strip() for cells in table], ["replay_short", "benign"])


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
