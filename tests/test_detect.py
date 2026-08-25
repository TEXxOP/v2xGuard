"""Detectors: plausibility, trajectory/freshness, the union, and reference bookkeeping.

The reference-tracking tests are regression tests for three bugs that each distorted the
headline result, and each one is named after the failure it prevents. They are the reason
this file is longer than the module it tests.
"""

from __future__ import annotations

import unittest

from tests._util import make_event
from v2xguard.detect import DETECTOR_IDS, build_detector
from v2xguard.detect.base import (
    REF_BOOTSTRAP,
    REF_OK,
    REF_REACQUIRE,
    REF_UNTRUSTED,
    SCORE_CAP,
)
from v2xguard.detect.combined import CombinedDetector
from v2xguard.detect.plausibility import PlausibilityConfig, PlausibilityDetector
from v2xguard.detect.trajectory import TrajectoryConfig, TrajectoryFreshnessDetector
from v2xguard.schemas import ReasonCode
from v2xguard.sim.geometry import blind_intersection


# ======================================================================================
# Kinematic plausibility -- equation (2)
# ======================================================================================


class TestPlausibilityDetector(unittest.TestCase):
    def setUp(self) -> None:
        self.net = blind_intersection()
        self.det = PlausibilityDetector(self.net, PlausibilityConfig(eps_road_m=3.0))

    def test_clean_on_road_message_is_not_flagged(self):
        decision = self.det.evaluate(make_event(x_m=-50.0, y_m=0.0, speed_mps=13.9))
        self.assertFalse(decision.flag)
        self.assertEqual(decision.score, 0.0)
        self.assertEqual(decision.reasons, [])

    def test_off_road_position_is_flagged_with_a_ratio(self):
        decision = self.det.evaluate(make_event(x_m=-50.0, y_m=9.2))
        self.assertTrue(decision.flag)
        self.assertIn(ReasonCode.OFF_ROAD, decision.reasons)
        # 9.2 m from the centreline is 6.0 m off-road; 6.0 / 3.0 = 2.0.
        self.assertAlmostEqual(decision.score, 2.0)

    def test_noise_inside_the_tolerance_is_not_flagged(self):
        decision = self.det.evaluate(make_event(x_m=-50.0, y_m=4.5))
        self.assertFalse(decision.flag)

    def test_longitudinal_spoof_is_structurally_invisible(self):
        """A 40 m along-road offset scores exactly zero, however large it gets."""
        for offset in (5.0, 15.0, 40.0, 150.0):
            decision = self.det.evaluate(make_event(x_m=-50.0 + offset, y_m=0.0))
            self.assertEqual(decision.score, 0.0, msg=f"offset {offset} m leaked a signal")

    def test_speed_and_acceleration_bounds_are_hard_limits(self):
        over_speed = self.det.evaluate(make_event(x_m=0.0, y_m=0.0, speed_mps=42.0))
        self.assertIn(ReasonCode.SPEED_RANGE, over_speed.reasons)
        negative_speed = self.det.evaluate(make_event(x_m=0.0, y_m=0.0, speed_mps=-2.0))
        self.assertIn(ReasonCode.SPEED_RANGE, negative_speed.reasons)
        over_accel = self.det.evaluate(make_event(x_m=0.0, y_m=0.0, accel_mps2=6.0))
        self.assertIn(ReasonCode.ACCEL_RANGE, over_accel.reasons)
        over_decel = self.det.evaluate(make_event(x_m=0.0, y_m=0.0, accel_mps2=-11.0))
        self.assertIn(ReasonCode.ACCEL_RANGE, over_decel.reasons)

    def test_multiple_violations_report_every_reason(self):
        decision = self.det.evaluate(make_event(x_m=-50.0, y_m=20.0, speed_mps=60.0))
        self.assertIn(ReasonCode.OFF_ROAD, decision.reasons)
        self.assertIn(ReasonCode.SPEED_RANGE, decision.reasons)

    def test_score_is_the_worst_component_not_a_sum(self):
        decision = self.det.evaluate(make_event(x_m=-50.0, y_m=9.2, speed_mps=41.5))
        self.assertAlmostEqual(decision.score, 2.0)  # off-road 2.0 beats speed 1.5

    def test_raw_components_are_threshold_free(self):
        raw = self.det.raw_components(make_event(x_m=-50.0, y_m=9.2))
        self.assertAlmostEqual(raw["offroad_m"], 6.0)
        self.assertEqual(raw["speed_excess_mps"], 0.0)

    def test_config_validation(self):
        with self.assertRaises(ValueError):
            PlausibilityConfig(v_max_mps=0.0).validate()
        with self.assertRaises(ValueError):
            PlausibilityConfig(a_min_mps2=1.0).validate()
        with self.assertRaises(ValueError):
            PlausibilityConfig(eps_road_m=0.0).validate()


# ======================================================================================
# Reference bookkeeping -- the three regression tests
# ======================================================================================


class TestReferenceTracking(unittest.TestCase):
    def setUp(self) -> None:
        self.det = TrajectoryFreshnessDetector(TrajectoryConfig(max_dt_ms=2000.0))

    def test_no_history_reports_bootstrap(self):
        ref, status = self.det.reference_for(make_event(sim_time_ms=0))
        self.assertIsNone(ref)
        self.assertEqual(status, REF_BOOTSTRAP)

    def test_trusted_history_is_preferred(self):
        first = make_event(sim_time_ms=0, sequence_no=1)
        self.det.observe(first, trusted=True)
        ref, status = self.det.reference_for(make_event(sim_time_ms=100, sequence_no=2))
        self.assertIs(ref, first)
        self.assertEqual(status, REF_OK)

    def test_rejected_message_never_becomes_the_trusted_reference(self):
        """Regression: otherwise a spoofer re-baselines onto its own falsified history."""
        good = make_event(sim_time_ms=0, x_m=0.0, sequence_no=1)
        bad = make_event(sim_time_ms=100, x_m=500.0, sequence_no=2)
        self.det.observe(good, trusted=True)
        self.det.observe(bad, trusted=False)
        ref, status = self.det.reference_for(make_event(sim_time_ms=200, sequence_no=3))
        self.assertIs(ref, good)
        self.assertEqual(status, REF_OK)

    def test_falls_back_to_unverified_history_once_the_horizon_expires(self):
        self.det.observe(make_event(sim_time_ms=0, sequence_no=1), trusted=True)
        # Keep the link alive with rejected traffic so this is not read as silence.
        self.det.observe(make_event(sim_time_ms=1000, sequence_no=2), trusted=False)
        recent = make_event(sim_time_ms=1900, sequence_no=3)
        self.det.observe(recent, trusted=False)

        ref, status = self.det.reference_for(
            make_event(sim_time_ms=2500, sequence_no=4), max_age_ms=2000.0
        )
        self.assertIs(ref, recent)
        self.assertEqual(status, REF_UNTRUSTED)

    def test_horizon_is_the_callers_choice_not_a_default(self):
        """The prediction horizon belongs to whoever extrapolates, so the default is unbounded.

        `_residual` passes `max_dt_ms`; a caller that only wants to know *whether* a sender
        has been trusted before should not silently inherit a trajectory-specific cutoff.
        """
        old = make_event(sim_time_ms=0, receive_time_ms=0, sequence_no=1)
        self.det.observe(old, trusted=True)
        for i in range(1, 30):  # keep the link alive so this is not silence
            self.det.observe(
                make_event(sim_time_ms=i * 100, receive_time_ms=i * 100, sequence_no=i + 1),
                trusted=False,
            )
        late = make_event(sim_time_ms=3000, receive_time_ms=3000, sequence_no=99)

        unbounded, status = self.det.reference_for(late)
        self.assertIs(unbounded, old)
        self.assertEqual(status, REF_OK)

        bounded, status = self.det.reference_for(late, max_age_ms=2000.0)
        self.assertIsNot(bounded, old)
        self.assertEqual(status, REF_UNTRUSTED)

    def test_silence_licenses_re_acquisition_and_clears_the_track(self):
        self.det.observe(make_event(sim_time_ms=0, receive_time_ms=0, sequence_no=1), trusted=True)
        later = make_event(sim_time_ms=1500, receive_time_ms=1500, sequence_no=2)
        ref, status = self.det.reference_for(later)
        self.assertIsNone(ref)
        self.assertEqual(status, REF_REACQUIRE)
        track = self.det.track(later.sender_id)
        self.assertIsNone(track.last_trusted)
        self.assertIsNone(track.last_received)

    def test_sustained_rejection_is_not_silence(self):
        """Regression: expiring on rejection reopened the re-baselining door."""
        self.det.observe(make_event(sim_time_ms=0, receive_time_ms=0, sequence_no=1), trusted=True)
        for i in range(1, 20):
            self.det.observe(
                make_event(sim_time_ms=i * 100, receive_time_ms=i * 100, sequence_no=i + 1),
                trusted=False,
            )
        _, status = self.det.reference_for(
            make_event(sim_time_ms=2000, receive_time_ms=2000, sequence_no=99)
        )
        self.assertNotEqual(status, REF_REACQUIRE)

    def test_references_only_advance_forwards_in_sender_time(self):
        """A late-arriving reordered message must not drag the reference backwards."""
        newer = make_event(sim_time_ms=500, receive_time_ms=560, sequence_no=6)
        older = make_event(sim_time_ms=400, receive_time_ms=600, sequence_no=5)
        self.det.observe(newer, trusted=True)
        self.det.observe(older, trusted=True)
        ref, _ = self.det.reference_for(make_event(sim_time_ms=600, receive_time_ms=640, sequence_no=7))
        self.assertIs(ref, newer)

    def test_observe_counts_and_registers_sequence_numbers(self):
        self.det.observe(make_event(sim_time_ms=0, sequence_no=4), trusted=True)
        self.det.observe(make_event(sim_time_ms=100, sequence_no=9), trusted=False)
        track = self.det.track("veh_07")
        self.assertEqual(track.n_observed, 2)
        self.assertEqual(track.n_trusted, 1)
        self.assertEqual(track.max_seq, 9)
        self.assertEqual(track.seen_seq, {4, 9})

    def test_reset_clears_all_state_between_runs(self):
        self.det.observe(make_event(sim_time_ms=0, sequence_no=1), trusted=True)
        self.det.reset()
        self.assertEqual(self.det.tracks, {})

    def test_tracks_are_per_sender(self):
        self.det.observe(make_event(sender_id="a", sim_time_ms=0, sequence_no=1), trusted=True)
        ref, status = self.det.reference_for(
            make_event(sender_id="b", sim_time_ms=100, sequence_no=1)
        )
        self.assertIsNone(ref)
        self.assertEqual(status, REF_BOOTSTRAP)


# ======================================================================================
# Trajectory / freshness -- equation (3)
# ======================================================================================


class TestTrajectoryDetector(unittest.TestCase):
    def setUp(self) -> None:
        self.det = TrajectoryFreshnessDetector(
            TrajectoryConfig(tau_r_m=1.0, tau_age_ms=200.0, reorder_window=3)
        )
        self.ref = make_event(
            sim_time_ms=0, receive_time_ms=10, x_m=0.0, y_m=0.0,
            speed_mps=10.0, heading_deg=0.0, sequence_no=1,
        )
        self.det.observe(self.ref, trusted=True)

    def test_residual_matches_constant_velocity_prediction(self):
        # Prediction after 100 ms at 10 m/s heading east: x = 1.0.
        raw = self.det.raw_components(
            make_event(sim_time_ms=100, receive_time_ms=110, x_m=1.5, sequence_no=2)
        )
        self.assertAlmostEqual(raw["residual_m"], 0.5)
        self.assertEqual(raw["has_reference"], 1.0)

    def test_residual_uses_the_reported_heading(self):
        det = TrajectoryFreshnessDetector(TrajectoryConfig(tau_r_m=1.0))
        det.observe(
            make_event(sim_time_ms=0, x_m=0.0, y_m=0.0, speed_mps=10.0, heading_deg=90.0),
            trusted=True,
        )
        raw = det.raw_components(
            make_event(sim_time_ms=100, x_m=0.0, y_m=1.0, heading_deg=90.0, sequence_no=2)
        )
        self.assertAlmostEqual(raw["residual_m"], 0.0)

    def test_large_residual_is_flagged(self):
        decision = self.det.evaluate(
            make_event(sim_time_ms=100, receive_time_ms=110, x_m=4.0, sequence_no=2)
        )
        self.assertTrue(decision.flag)
        self.assertEqual(decision.reasons, [ReasonCode.TRAJ_RESIDUAL])
        self.assertAlmostEqual(decision.score, 3.0)

    def test_no_reference_means_no_residual_component(self):
        det = TrajectoryFreshnessDetector(TrajectoryConfig(tau_r_m=1.0))
        decision = det.evaluate(make_event(sim_time_ms=0, x_m=999.0))
        self.assertFalse(decision.flag)
        self.assertEqual(det.raw_components(make_event(sim_time_ms=0))["has_reference"], 0.0)

    def test_stale_message_is_flagged(self):
        decision = self.det.evaluate(
            make_event(sim_time_ms=100, receive_time_ms=700, x_m=1.0, sequence_no=2)
        )
        self.assertTrue(decision.flag)
        self.assertIn(ReasonCode.STALE, decision.reasons)
        self.assertAlmostEqual(decision.score, 3.0)  # 600 ms / 200 ms

    def test_fresh_message_is_not_flagged_for_age(self):
        decision = self.det.evaluate(
            make_event(sim_time_ms=100, receive_time_ms=240, x_m=1.0, sequence_no=2)
        )
        self.assertFalse(decision.flag)

    def test_exact_duplicate_sequence_is_a_hard_violation(self):
        decision = self.det.evaluate(
            make_event(sim_time_ms=0, receive_time_ms=10, x_m=0.0, sequence_no=1)
        )
        self.assertTrue(decision.flag)
        self.assertIn(ReasonCode.DUP_SEQ, decision.reasons)
        self.assertGreaterEqual(decision.score, 10.0)

    def test_benign_reordering_inside_the_window_is_tolerated(self):
        self.det.observe(
            make_event(sim_time_ms=400, receive_time_ms=410, x_m=4.0, sequence_no=5),
            trusted=True,
        )
        decision = self.det.evaluate(
            make_event(sim_time_ms=300, receive_time_ms=460, x_m=3.0, sequence_no=3)
        )
        self.assertNotIn(ReasonCode.SEQ_REGRESS, decision.reasons)

    def test_deep_sequence_regression_is_flagged(self):
        self.det.observe(
            make_event(sim_time_ms=400, receive_time_ms=410, x_m=4.0, sequence_no=20),
            trusted=True,
        )
        decision = self.det.evaluate(
            make_event(sim_time_ms=500, receive_time_ms=510, x_m=5.0, sequence_no=5)
        )
        self.assertIn(ReasonCode.SEQ_REGRESS, decision.reasons)

    def test_non_advancing_sender_time_yields_no_residual(self):
        """Nothing to predict through; the duplicate and freshness checks cover this."""
        raw = self.det.raw_components(
            make_event(sim_time_ms=0, receive_time_ms=10, x_m=99.0, sequence_no=2)
        )
        self.assertEqual(raw["has_reference"], 0.0)

    def test_unverifiable_reference_is_audited_but_never_flagged(self):
        """Regression: flagging inability-to-verify made distrust sticky.

        Recall went to 1.0 for every attack and every detector, so the three attacks
        produced identical safety numbers and the study lost all discriminating power.
        """
        det = TrajectoryFreshnessDetector(
            TrajectoryConfig(tau_r_m=1.0, tau_age_ms=1e9, max_dt_ms=2000.0)
        )
        det.observe(make_event(sim_time_ms=0, x_m=0.0, speed_mps=10.0, sequence_no=1), trusted=True)
        for i in range(1, 25):
            det.observe(
                make_event(sim_time_ms=i * 100, x_m=i * 1.0, speed_mps=10.0, sequence_no=i + 1),
                trusted=False,
            )
        # Self-consistent continuation of the falsified history, well past max_dt_ms.
        event = make_event(sim_time_ms=2500, x_m=25.0, speed_mps=10.0, sequence_no=26)
        raw = det.raw_components(event)
        decision = det.evaluate(event)

        self.assertEqual(raw["reference_untrusted"], 1.0)
        self.assertFalse(
            decision.flag, "inability to verify must not be reported as a detection"
        )

    def test_config_validation(self):
        with self.assertRaises(ValueError):
            TrajectoryConfig(tau_r_m=0.0).validate()
        with self.assertRaises(ValueError):
            TrajectoryConfig(tau_age_ms=0.0).validate()
        with self.assertRaises(ValueError):
            TrajectoryConfig(reorder_window=-1).validate()


# ======================================================================================
# Union rule
# ======================================================================================


class TestCombinedDetector(unittest.TestCase):
    def setUp(self) -> None:
        self.det = CombinedDetector(
            blind_intersection(),
            PlausibilityConfig(eps_road_m=3.0),
            TrajectoryConfig(tau_r_m=1.0, tau_age_ms=200.0),
        )

    def test_flags_when_only_plausibility_fires(self):
        decision = self.det.evaluate(make_event(x_m=-50.0, y_m=20.0))
        self.assertTrue(decision.flag)
        self.assertIn(ReasonCode.OFF_ROAD, decision.reasons)

    def test_flags_when_only_trajectory_fires(self):
        self.det.observe(
            make_event(sim_time_ms=0, x_m=-50.0, speed_mps=10.0, sequence_no=1), trusted=True
        )
        decision = self.det.evaluate(
            make_event(sim_time_ms=100, receive_time_ms=110, x_m=-40.0, sequence_no=2)
        )
        self.assertTrue(decision.flag)
        self.assertIn(ReasonCode.TRAJ_RESIDUAL, decision.reasons)

    def test_clean_message_passes_both(self):
        self.det.observe(
            make_event(sim_time_ms=0, x_m=-50.0, speed_mps=10.0, sequence_no=1), trusted=True
        )
        decision = self.det.evaluate(
            make_event(sim_time_ms=100, receive_time_ms=140, x_m=-49.0, sequence_no=2)
        )
        self.assertFalse(decision.flag)

    def test_score_is_the_stronger_member(self):
        self.det.observe(
            make_event(sim_time_ms=0, x_m=-50.0, speed_mps=10.0, sequence_no=1), trusted=True
        )
        event = make_event(sim_time_ms=100, receive_time_ms=110, x_m=-50.0, y_m=9.2, sequence_no=2)
        sub_scores = [m.evaluate(event).score for m in self.det.members]
        self.assertAlmostEqual(self.det.evaluate(event).score, max(sub_scores))

    def test_score_is_capped(self):
        self.det.observe(make_event(sim_time_ms=0, x_m=0.0, sequence_no=1), trusted=True)
        decision = self.det.evaluate(
            make_event(sim_time_ms=100, x_m=1e9, y_m=1e9, sequence_no=2)
        )
        self.assertLessEqual(decision.score, SCORE_CAP)

    def test_audit_trail_records_which_member_fired(self):
        decision = self.det.evaluate(make_event(x_m=-50.0, y_m=20.0))
        self.assertEqual(decision.components["fired_plausibility"], 1.0)
        self.assertEqual(decision.components["fired_trajectory"], 0.0)

    def test_components_are_namespaced_by_member(self):
        raw = self.det.raw_components(make_event(x_m=-50.0))
        self.assertIn("plausibility.offroad_m", raw)
        self.assertIn("trajectory.age_ms", raw)

    def test_observe_and_reset_propagate_to_members(self):
        self.det.observe(make_event(sim_time_ms=0, sequence_no=1), trusted=True)
        self.assertEqual(self.det.trajectory.track("veh_07").n_observed, 1)
        self.det.reset()
        self.assertEqual(self.det.trajectory.tracks, {})


class TestDetectorFactory(unittest.TestCase):
    def test_every_advertised_detector_can_be_built(self):
        net = blind_intersection()
        for detector_id in DETECTOR_IDS:
            det = build_detector(detector_id, net, PlausibilityConfig(), TrajectoryConfig())
            self.assertEqual(det.detector_id, detector_id)

    def test_three_configurations_are_compared(self):
        self.assertEqual(set(DETECTOR_IDS), {"plausibility", "trajectory", "combined"})

    def test_unknown_detector_fails_loudly(self):
        with self.assertRaises((ValueError, KeyError)):
            build_detector("psychic", blind_intersection(), PlausibilityConfig(), TrajectoryConfig())


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
