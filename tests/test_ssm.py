"""Surrogate safety measures: gap, closing speed, TTC, DRAC, PET, collision course.

The `on_collision_course` tests are the regression tests for the last defect found in this
module: `missed_warning` was firing on runs that ended with a ten-metre gap, because TTC
below the braking horizon was being read as "a crash is imminent". It is not.
"""

from __future__ import annotations

import math
import unittest

from tests._util import make_state
from v2xguard.safety.ssm import (
    INF,
    closing_speed,
    drac,
    gap_between,
    on_collision_course,
    post_encroachment_time,
    time_to_collision,
)


class TestGap(unittest.TestCase):
    def test_gap_excludes_the_footprints(self):
        # Two eastbound cars 10 m apart centre-to-centre, each 4.5 m long.
        a = make_state("a", x_m=0.0, y_m=0.0, heading_deg=0.0)
        b = make_state("b", x_m=10.0, y_m=0.0, heading_deg=0.0)
        self.assertAlmostEqual(gap_between(a, b), 10.0 - 4.5)

    def test_overlapping_footprints_have_zero_gap(self):
        a = make_state("a", x_m=0.0, y_m=0.0, heading_deg=0.0)
        b = make_state("b", x_m=1.0, y_m=0.0, heading_deg=0.0)
        self.assertEqual(gap_between(a, b), 0.0)

    def test_gap_is_symmetric(self):
        a = make_state("a", x_m=0.0, y_m=-8.0, heading_deg=90.0)
        b = make_state("b", x_m=-12.0, y_m=0.0, heading_deg=0.0)
        self.assertAlmostEqual(gap_between(a, b), gap_between(b, a))

    def test_crossing_pair_measures_both_axes(self):
        a = make_state("a", x_m=0.0, y_m=-10.0, heading_deg=90.0)  # half extents (0.9, 2.25)
        b = make_state("b", x_m=-10.0, y_m=0.0, heading_deg=0.0)  # half extents (2.25, 0.9)
        dx = 10.0 - (0.9 + 2.25)
        dy = 10.0 - (2.25 + 0.9)
        self.assertAlmostEqual(gap_between(a, b), math.hypot(dx, dy))


class TestClosingSpeed(unittest.TestCase):
    def test_head_on_approach_closes_at_the_sum_of_speeds(self):
        a = make_state("a", x_m=0.0, y_m=0.0, speed_mps=10.0, heading_deg=0.0)
        b = make_state("b", x_m=100.0, y_m=0.0, speed_mps=8.0, heading_deg=180.0)
        self.assertAlmostEqual(closing_speed(a, b), 18.0)

    def test_receding_pair_has_negative_closing_speed(self):
        a = make_state("a", x_m=0.0, y_m=0.0, speed_mps=10.0, heading_deg=180.0)
        b = make_state("b", x_m=100.0, y_m=0.0, speed_mps=8.0, heading_deg=0.0)
        self.assertAlmostEqual(closing_speed(a, b), -18.0)

    def test_convoy_at_equal_speed_is_not_closing(self):
        a = make_state("a", x_m=0.0, y_m=0.0, speed_mps=10.0, heading_deg=0.0)
        b = make_state("b", x_m=30.0, y_m=0.0, speed_mps=10.0, heading_deg=0.0)
        self.assertAlmostEqual(closing_speed(a, b), 0.0)

    def test_coincident_centres_are_defined_as_not_closing(self):
        a = make_state("a", x_m=5.0, y_m=5.0, speed_mps=10.0, heading_deg=0.0)
        b = make_state("b", x_m=5.0, y_m=5.0, speed_mps=10.0, heading_deg=180.0)
        self.assertEqual(closing_speed(a, b), 0.0)

    def test_only_the_component_along_the_separation_counts(self):
        """Parallel lanes: lateral motion does not close the along-track separation."""
        a = make_state("a", x_m=0.0, y_m=0.0, speed_mps=10.0, heading_deg=90.0)
        b = make_state("b", x_m=50.0, y_m=0.0, speed_mps=10.0, heading_deg=90.0)
        self.assertAlmostEqual(closing_speed(a, b), 0.0)


class TestTimeToCollision(unittest.TestCase):
    def test_ttc_is_gap_over_closing_speed(self):
        a = make_state("a", x_m=0.0, y_m=0.0, speed_mps=10.0, heading_deg=0.0)
        b = make_state("b", x_m=24.5, y_m=0.0, speed_mps=0.0, heading_deg=0.0)
        self.assertAlmostEqual(time_to_collision(a, b), 2.0)  # gap 20 m / 10 m/s

    def test_non_closing_pair_has_undefined_ttc(self):
        a = make_state("a", x_m=0.0, y_m=0.0, speed_mps=10.0, heading_deg=180.0)
        b = make_state("b", x_m=50.0, y_m=0.0, speed_mps=10.0, heading_deg=0.0)
        self.assertEqual(time_to_collision(a, b), INF)

    def test_stationary_pair_has_undefined_ttc(self):
        a = make_state("a", x_m=0.0, y_m=0.0, speed_mps=0.0)
        b = make_state("b", x_m=10.0, y_m=0.0, speed_mps=0.0)
        self.assertEqual(time_to_collision(a, b), INF)

    def test_contact_is_zero_not_a_small_positive_number(self):
        """Using centre distance instead of footprint gap would report a crash as safe."""
        a = make_state("a", x_m=0.0, y_m=0.0, speed_mps=10.0, heading_deg=0.0)
        b = make_state("b", x_m=2.0, y_m=0.0, speed_mps=0.0, heading_deg=0.0)
        self.assertEqual(time_to_collision(a, b), 0.0)


class TestDrac(unittest.TestCase):
    def test_drac_is_dv_squared_over_twice_the_gap(self):
        a = make_state("a", x_m=0.0, y_m=0.0, speed_mps=10.0, heading_deg=0.0)
        b = make_state("b", x_m=24.5, y_m=0.0, speed_mps=0.0, heading_deg=0.0)
        self.assertAlmostEqual(drac(a, b), 100.0 / 40.0)

    def test_not_closing_requires_no_deceleration(self):
        a = make_state("a", x_m=0.0, y_m=0.0, speed_mps=10.0, heading_deg=180.0)
        b = make_state("b", x_m=50.0, y_m=0.0, speed_mps=10.0, heading_deg=0.0)
        self.assertEqual(drac(a, b), 0.0)

    def test_zero_gap_while_closing_saturates(self):
        """No finite deceleration avoids a crash that has already happened."""
        a = make_state("a", x_m=0.0, y_m=0.0, speed_mps=10.0, heading_deg=0.0)
        b = make_state("b", x_m=2.0, y_m=0.0, speed_mps=0.0, heading_deg=0.0)
        self.assertEqual(drac(a, b), INF)

    def test_drac_rises_as_the_gap_closes(self):
        values = []
        for x in (60.0, 40.0, 20.0, 10.0):
            a = make_state("a", x_m=0.0, y_m=0.0, speed_mps=10.0, heading_deg=0.0)
            b = make_state("b", x_m=x, y_m=0.0, speed_mps=0.0, heading_deg=0.0)
            values.append(drac(a, b))
        self.assertEqual(values, sorted(values))


class TestOnCollisionCourse(unittest.TestCase):
    """Regression tests for the imminence criterion in `safety_metrics`."""

    def test_crossing_pair_that_will_meet_is_on_a_collision_course(self):
        # Both reach the origin at t = 1.0 s.
        ego = make_state("ego", x_m=0.0, y_m=-10.0, speed_mps=10.0, heading_deg=90.0)
        remote = make_state("rem", x_m=-10.0, y_m=0.0, speed_mps=10.0, heading_deg=0.0)
        self.assertTrue(on_collision_course(ego, remote, horizon_s=2.5))

    def test_a_collision_beyond_the_horizon_is_not_yet_imminent(self):
        ego = make_state("ego", x_m=0.0, y_m=-10.0, speed_mps=10.0, heading_deg=90.0)
        remote = make_state("rem", x_m=-10.0, y_m=0.0, speed_mps=10.0, heading_deg=0.0)
        self.assertFalse(on_collision_course(ego, remote, horizon_s=0.5))

    def test_low_ttc_alone_does_not_mean_a_crash_is_coming(self):
        """The exact defect this function was written to fix.

        These two vehicles pass each other with metres to spare, yet TTC is well inside the
        braking horizon because the footprint gap is closing. Reading that as imminence made
        `missed_warning` fire on runs that ended entirely safely -- reporting a detector as
        having failed precisely where it succeeded.
        """
        ego = make_state("ego", x_m=0.0, y_m=-10.0, speed_mps=10.0, heading_deg=90.0)
        remote = make_state("rem", x_m=-25.0, y_m=0.0, speed_mps=10.0, heading_deg=0.0)

        self.assertLessEqual(time_to_collision(ego, remote), 2.5)
        self.assertFalse(on_collision_course(ego, remote, horizon_s=2.5))

    def test_a_pair_already_in_contact_is_on_a_collision_course(self):
        a = make_state("a", x_m=0.0, y_m=0.0, speed_mps=1.0, heading_deg=0.0)
        b = make_state("b", x_m=1.0, y_m=0.0, speed_mps=1.0, heading_deg=0.0)
        self.assertTrue(on_collision_course(a, b, horizon_s=1.0))

    def test_parallel_lanes_never_collide(self):
        a = make_state("a", x_m=0.0, y_m=0.0, speed_mps=20.0, heading_deg=0.0)
        b = make_state("b", x_m=0.0, y_m=8.0, speed_mps=5.0, heading_deg=0.0)
        self.assertFalse(on_collision_course(a, b, horizon_s=10.0))

    def test_a_stopped_ego_is_not_on_a_collision_course_with_crossing_traffic(self):
        """Which is the whole point of stopping at the line."""
        ego = make_state("ego", x_m=0.0, y_m=-8.0, speed_mps=0.0, heading_deg=90.0)
        remote = make_state("rem", x_m=-30.0, y_m=0.0, speed_mps=13.9, heading_deg=0.0)
        self.assertFalse(on_collision_course(ego, remote, horizon_s=3.0))

    def test_non_positive_horizon_asks_nothing(self):
        a = make_state("a", x_m=0.0, y_m=0.0, speed_mps=10.0, heading_deg=0.0)
        b = make_state("b", x_m=1.0, y_m=0.0, speed_mps=0.0, heading_deg=0.0)
        self.assertFalse(on_collision_course(a, b, horizon_s=0.0))
        self.assertFalse(on_collision_course(a, b, horizon_s=1.0, step_s=0.0))

    def test_finer_steps_can_only_find_more_collisions(self):
        ego = make_state("ego", x_m=0.0, y_m=-10.0, speed_mps=10.0, heading_deg=90.0)
        remote = make_state("rem", x_m=-10.2, y_m=0.0, speed_mps=10.0, heading_deg=0.0)
        coarse = on_collision_course(ego, remote, horizon_s=2.5, step_s=0.5)
        fine = on_collision_course(ego, remote, horizon_s=2.5, step_s=0.01)
        self.assertTrue(fine or not coarse)

    def test_the_test_is_symmetric(self):
        ego = make_state("ego", x_m=0.0, y_m=-10.0, speed_mps=10.0, heading_deg=90.0)
        remote = make_state("rem", x_m=-10.0, y_m=0.0, speed_mps=10.0, heading_deg=0.0)
        self.assertEqual(
            on_collision_course(ego, remote, 2.5), on_collision_course(remote, ego, 2.5)
        )


class TestPostEncroachmentTime(unittest.TestCase):
    def test_pet_is_second_entry_minus_first_exit(self):
        result = post_encroachment_time(
            {"a": 10.0, "b": 13.0}, {"a": 11.0, "b": 14.0}
        )
        self.assertAlmostEqual(result.pet_s, 2.0)
        self.assertEqual(result.first_vehicle, "a")
        self.assertEqual(result.second_vehicle, "b")
        self.assertTrue(result.both_entered)
        self.assertFalse(result.simultaneous)

    def test_a_single_entrant_yields_no_measurement_not_a_safe_one(self):
        """None and "comfortably large" must not be averaged together."""
        result = post_encroachment_time({"a": 10.0, "b": None}, {"a": 11.0, "b": None})
        self.assertIsNone(result.pet_s)
        self.assertFalse(result.both_entered)

    def test_nobody_entering_yields_no_measurement(self):
        result = post_encroachment_time({"a": None, "b": None}, {"a": None, "b": None})
        self.assertIsNone(result.pet_s)

    def test_overlapping_occupancy_collapses_pet_to_zero(self):
        result = post_encroachment_time({"a": 10.0, "b": 10.5}, {"a": 12.0, "b": 12.5})
        self.assertEqual(result.pet_s, 0.0)
        self.assertTrue(result.simultaneous)

    def test_first_user_never_clearing_is_a_simultaneous_conflict(self):
        result = post_encroachment_time({"a": 10.0, "b": 12.0}, {"a": None, "b": None})
        self.assertEqual(result.pet_s, 0.0)
        self.assertTrue(result.simultaneous)
        self.assertEqual(result.first_vehicle, "a")

    def test_ordering_is_by_entry_time_not_dict_order(self):
        result = post_encroachment_time({"b": 5.0, "a": 9.0}, {"b": 6.0, "a": 10.0})
        self.assertEqual(result.first_vehicle, "b")
        self.assertAlmostEqual(result.pet_s, 3.0)

    def test_as_dict_exposes_the_censoring_flag(self):
        payload = post_encroachment_time({"a": 1.0}, {"a": 2.0}).as_dict()
        self.assertIsNone(payload["pet_s"])
        self.assertFalse(payload["pet_both_entered"])
        self.assertIn("pet_simultaneous", payload)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
