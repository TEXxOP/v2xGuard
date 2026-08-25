"""Safety policy, classification metrics, safety metrics and uncertainty.

Two properties here are load-bearing for the whole comparison. The policy must be blind to
which detector produced a decision, or differences in driving outcome stop being
attributable to detection quality. And undefined metrics must stay undefined, because a
fabricated "safe" default would manufacture exactly the reassurance the study is testing for.
"""

from __future__ import annotations

import math
import unittest

from tests._util import crossing_trace, make_state, make_step
from v2xguard.safety.metrics import (
    Interval,
    MessageRecord,
    auroc,
    bootstrap_ci,
    classification_metrics,
    hard_braking_episodes,
    paired_difference,
    rate_ci,
    safety_metrics,
)
from v2xguard.safety.policy import (
    ACTION_BRAKE,
    ACTION_CAUTION,
    ACTION_CRUISE,
    ACTION_WARN,
    PolicyConfig,
    PolicyStep,
    SafetyPolicy,
    gate,
)
from v2xguard.schemas import Decision, PolicyAction, ReasonCode
from v2xguard.sim.geometry import blind_intersection


def _decision(flag: bool, score: float) -> Decision:
    return Decision(
        flag=flag,
        score=score,
        reasons=[ReasonCode.OFF_ROAD] if flag else [],
        detector_id="test",
    )


# ======================================================================================
# AUROC
# ======================================================================================


class TestAuroc(unittest.TestCase):
    def test_perfect_separation_scores_one(self):
        self.assertEqual(auroc([1.0, 2.0, 3.0, 4.0], [False, False, True, True]), 1.0)

    def test_inverted_separation_scores_zero(self):
        self.assertEqual(auroc([4.0, 3.0, 2.0, 1.0], [False, False, True, True]), 0.0)

    def test_complete_ties_score_one_half(self):
        self.assertEqual(auroc([1.0, 1.0], [True, False]), 0.5)

    def test_mid_ranks_handle_partial_ties(self):
        # Scores 1,1,2: one positive tied with a negative, one positive clearly above.
        self.assertAlmostEqual(auroc([1.0, 1.0, 2.0], [True, False, True]), 0.75)

    def test_single_class_is_undefined_not_one_half(self):
        """Benign-only runs have no AUROC; 0.5 would look like a measurement."""
        self.assertIsNone(auroc([1.0, 2.0], [False, False]))
        self.assertIsNone(auroc([1.0, 2.0], [True, True]))

    def test_capped_scores_only_tie_the_extremes(self):
        self.assertEqual(
            auroc([0.1, 1e4, 1e4], [False, True, True]), 1.0
        )


# ======================================================================================
# Classification metrics
# ======================================================================================


class TestClassificationMetrics(unittest.TestCase):
    def test_confusion_matrix_and_derived_rates(self):
        records = [
            MessageRecord(0, is_attack=True, flag=True, score=3.0),
            MessageRecord(100, is_attack=True, flag=False, score=0.2),
            MessageRecord(200, is_attack=False, flag=True, score=1.5),
            MessageRecord(300, is_attack=False, flag=False, score=0.1),
        ]
        m = classification_metrics(records)
        self.assertEqual((m["tp"], m["fp"], m["fn"], m["tn"]), (1, 1, 1, 1))
        self.assertAlmostEqual(m["precision"], 0.5)
        self.assertAlmostEqual(m["recall"], 0.5)
        self.assertAlmostEqual(m["f1"], 0.5)
        self.assertAlmostEqual(m["fpr"], 0.5)

    def test_empty_run_reports_zeros_and_nones(self):
        m = classification_metrics([])
        self.assertEqual(m["n_messages"], 0)
        self.assertIsNone(m["precision"])
        self.assertIsNone(m["auroc"])

    def test_benign_only_run_has_fpr_but_no_recall(self):
        records = [
            MessageRecord(0, is_attack=False, flag=False, score=0.1),
            MessageRecord(100, is_attack=False, flag=True, score=1.2),
        ]
        m = classification_metrics(records)
        self.assertAlmostEqual(m["fpr"], 0.5)
        self.assertIsNone(m["recall"])
        self.assertIsNone(m["auroc"])

    def test_detection_latency_is_measured_from_attack_onset(self):
        records = [
            MessageRecord(0, is_attack=False, flag=False, score=0.0),
            MessageRecord(1000, is_attack=True, flag=False, score=0.5),
            MessageRecord(1300, is_attack=True, flag=True, score=4.0),
        ]
        self.assertEqual(classification_metrics(records)["detection_latency_ms"], 300)

    def test_undetected_attack_has_no_latency_rather_than_a_large_one(self):
        """Folding a miss in as a long latency would flatter the detector."""
        records = [
            MessageRecord(1000, is_attack=True, flag=False, score=0.1),
            MessageRecord(1100, is_attack=False, flag=False, score=0.1),
        ]
        m = classification_metrics(records)
        self.assertIsNone(m["detection_latency_ms"])
        self.assertEqual(m["recall"], 0.0)

    def test_zero_precision_and_recall_give_f1_zero_not_none(self):
        records = [
            MessageRecord(0, is_attack=True, flag=False, score=0.1),
            MessageRecord(100, is_attack=False, flag=True, score=1.1),
        ]
        self.assertEqual(classification_metrics(records)["f1"], 0.0)

    def test_class_counts_add_up(self):
        records = [
            MessageRecord(i * 100, is_attack=i % 3 == 0, flag=False, score=0.1)
            for i in range(30)
        ]
        m = classification_metrics(records)
        self.assertEqual(m["n_attack_messages"] + m["n_benign_messages"], m["n_messages"])


# ======================================================================================
# Hard braking
# ======================================================================================


def _step(accel: float, t: int = 0) -> PolicyStep:
    return PolicyStep(
        time_ms=t,
        action=ACTION_BRAKE,
        accel_cmd=accel,
        ego_speed_mps=10.0,
        info_source="message",
        conflict_predicted=True,
        ttc_s=1.0,
    )


class TestHardBraking(unittest.TestCase):
    def test_one_sustained_stop_is_one_episode(self):
        steps = [_step(-4.5, i * 100) for i in range(30)]
        self.assertEqual(hard_braking_episodes(steps, -3.0), 1)

    def test_separate_stops_are_separate_episodes(self):
        steps = (
            [_step(-4.5)] * 5 + [_step(0.5)] * 5 + [_step(-4.5)] * 5
        )
        self.assertEqual(hard_braking_episodes(steps, -3.0), 2)

    def test_gentle_deceleration_is_not_hard_braking(self):
        self.assertEqual(hard_braking_episodes([_step(-2.0)] * 10, -3.0), 0)

    def test_threshold_is_inclusive(self):
        self.assertEqual(hard_braking_episodes([_step(-3.0)], -3.0), 1)

    def test_no_steps_means_no_episodes(self):
        self.assertEqual(hard_braking_episodes([], -3.0), 0)


# ======================================================================================
# Safety metrics
# ======================================================================================


class TestSafetyMetrics(unittest.TestCase):
    def _trace(self, positions, collision_at=None):
        """positions: list of (t_ms, ego_y, remote_x)."""
        return crossing_trace(positions, collision_from_ms=collision_at)

    def _call(self, trace, **kw):
        defaults = dict(
            occupancy_entered={"ego_01": None, "veh_07": None},
            occupancy_exited={"ego_01": None, "veh_07": None},
            policy_steps=[],
            ego_id="ego_01",
            remote_id="veh_07",
            first_warning_ms=None,
            t_brake_s=2.5,
            hard_braking_threshold_mps2=-3.0,
            exit_distance_m=20.0,
        )
        defaults.update(kw)
        return safety_metrics(trace, **defaults)

    def test_a_clean_pass_reports_no_missed_warning(self):
        """Regression: TTC-based imminence flagged this as a missed warning."""
        # Ego trails the remote by 25 m of travel: they never meet.
        trace = self._trace([(i * 100, -30.0 + i, -55.0 + i) for i in range(40)])
        m = self._call(trace)
        self.assertFalse(m["collision"])
        self.assertFalse(m["missed_warning"])
        self.assertEqual(m["n_imminent_steps"], 0)

    def test_a_real_conflict_with_no_warning_is_a_missed_warning(self):
        trace = self._trace([(i * 100, -12.0 + i, -12.0 + i) for i in range(20)])
        m = self._call(trace, first_warning_ms=None)
        self.assertGreater(m["n_imminent_steps"], 0)
        self.assertTrue(m["missed_warning"])

    def test_a_warning_before_imminence_is_not_missed(self):
        trace = self._trace([(i * 100, -12.0 + i, -12.0 + i) for i in range(20)])
        m = self._call(trace, first_warning_ms=0)
        self.assertFalse(m["missed_warning"])
        self.assertGreaterEqual(m["warning_lead_time_s"], 0.0)

    def test_a_late_warning_has_negative_lead_time(self):
        trace = self._trace([(i * 100, -12.0 + i, -12.0 + i) for i in range(20)])
        m = self._call(trace, first_warning_ms=1900)
        self.assertTrue(m["missed_warning"])
        self.assertLess(m["warning_lead_time_s"], 0.0)

    def test_lead_time_is_undefined_when_no_conflict_ever_became_imminent(self):
        trace = self._trace([(i * 100, -30.0 + i, -55.0 + i) for i in range(40)])
        self.assertIsNone(self._call(trace, first_warning_ms=500)["warning_lead_time_s"])

    def test_collision_propagates_from_any_step(self):
        trace = self._trace([(i * 100, -5.0 + i, -5.0 + i) for i in range(10)], collision_at=500)
        self.assertTrue(self._call(trace)["collision"])

    def test_contact_saturates_drac_without_dropping_the_step(self):
        """A crossing collision: no finite deceleration avoids a contact already happening."""
        ego = make_state("ego_01", x_m=0.0, y_m=0.0, speed_mps=10.0, heading_deg=90.0)
        rem = make_state("veh_07", x_m=-1.0, y_m=0.0, speed_mps=10.0, heading_deg=0.0)
        trace = [make_step(0, {"ego_01": ego, "veh_07": rem}, collision=True)]
        m = self._call(trace)
        self.assertTrue(math.isfinite(m["max_drac_mps2"]))
        self.assertTrue(m["drac_saturated"])
        self.assertEqual(m["min_gap_m"], 0.0)

    def test_gridlock_is_reported_not_dropped(self):
        """A censored clear time keeps the worst mobility outcome in the aggregate."""
        trace = self._trace([(i * 100, -8.0, -60.0 + i * 0.1) for i in range(50)])
        m = self._call(trace)
        self.assertIsNone(m["ego_clear_time_s"])
        self.assertTrue(m["ego_did_not_clear"])
        self.assertFalse(m["ego_cleared"])
        self.assertAlmostEqual(m["ego_clear_time_censored_s"], m["sim_duration_s"])

    def test_clear_time_is_the_first_step_past_the_exit_line(self):
        trace = self._trace([(i * 1000, -5.0 + i * 10.0, -80.0) for i in range(5)])
        m = self._call(trace, exit_distance_m=20.0)
        self.assertEqual(m["ego_clear_time_s"], 3.0)  # y = 25 at t = 3 s
        self.assertTrue(m["ego_cleared"])
        self.assertEqual(m["ego_clear_time_censored_s"], 3.0)

    def test_missing_vehicles_in_a_step_are_skipped(self):
        trace = [make_step(0, {})]
        m = self._call(trace)
        self.assertIsNone(m["min_ttc_s"])
        self.assertIsNone(m["min_gap_m"])
        self.assertIsNone(m["ego_mean_speed_mps"])

    def test_pet_is_folded_in(self):
        trace = self._trace([(0, -10.0, -10.0)])
        m = self._call(
            trace,
            occupancy_entered={"ego_01": 5.0, "veh_07": 8.0},
            occupancy_exited={"ego_01": 6.0, "veh_07": 9.0},
        )
        self.assertAlmostEqual(m["pet_s"], 2.0)
        self.assertTrue(m["pet_both_entered"])


# ======================================================================================
# Uncertainty
# ======================================================================================


class TestBootstrap(unittest.TestCase):
    def test_interval_brackets_the_point_estimate(self):
        interval = bootstrap_ci([1.0, 2.0, 3.0, 4.0, 5.0])
        self.assertAlmostEqual(interval.point, 3.0)
        self.assertLessEqual(interval.lo, interval.point)
        self.assertGreaterEqual(interval.hi, interval.point)
        self.assertEqual(interval.n, 5)

    def test_same_seed_gives_the_same_interval(self):
        a = bootstrap_ci([1.0, 5.0, 2.0, 8.0], seed=7)
        b = bootstrap_ci([1.0, 5.0, 2.0, 8.0], seed=7)
        self.assertEqual((a.lo, a.hi), (b.lo, b.hi))

    def test_missing_values_are_excluded_from_n(self):
        interval = bootstrap_ci([1.0, None, 3.0, None])
        self.assertEqual(interval.n, 2)
        self.assertAlmostEqual(interval.point, 2.0)

    def test_all_missing_gives_an_empty_interval(self):
        interval = bootstrap_ci([None, None])
        self.assertIsNone(interval.point)
        self.assertEqual(interval.n, 0)
        self.assertEqual(interval.as_dict()["ci_lo"], None)

    def test_a_single_run_has_zero_width_and_says_so(self):
        interval = bootstrap_ci([4.0])
        self.assertEqual((interval.point, interval.lo, interval.hi), (4.0, 4.0, 4.0))
        self.assertEqual(interval.n, 1)

    def test_more_runs_narrow_the_interval(self):
        few = bootstrap_ci([0.0, 10.0] * 3, seed=1)
        many = bootstrap_ci([0.0, 10.0] * 50, seed=1)
        self.assertLess(many.hi - many.lo, few.hi - few.lo)

    def test_rate_ci_treats_flags_as_a_proportion(self):
        interval = rate_ci([True, True, False, False])
        self.assertAlmostEqual(interval.point, 0.5)

    def test_paired_difference_uses_only_shared_seeds(self):
        interval = paired_difference(
            {1: 10.0, 2: 20.0, 3: 30.0}, {1: 8.0, 2: 18.0, 4: 99.0}
        )
        self.assertEqual(interval.n, 2)
        self.assertAlmostEqual(interval.point, 2.0)

    def test_paired_difference_skips_seeds_missing_a_value(self):
        interval = paired_difference({1: 10.0, 2: None}, {1: 8.0, 2: 5.0})
        self.assertEqual(interval.n, 1)

    def test_interval_str_marks_the_undefined_case(self):
        self.assertEqual(str(Interval(None, None, None, 0)), "n/a")


# ======================================================================================
# Gating
# ======================================================================================


class TestGate(unittest.TestCase):
    def test_unflagged_is_accepted(self):
        self.assertEqual(gate(_decision(False, 0.4), PolicyConfig()), PolicyAction.ACCEPT)

    def test_weakly_flagged_is_downweighted(self):
        self.assertEqual(
            gate(_decision(True, 1.5), PolicyConfig()), PolicyAction.DOWNWEIGHT
        )

    def test_strongly_flagged_is_rejected(self):
        self.assertEqual(gate(_decision(True, 2.0), PolicyConfig()), PolicyAction.REJECT)

    def test_reject_threshold_is_configurable(self):
        self.assertEqual(
            gate(_decision(True, 2.0), PolicyConfig(reject_score=3.0)),
            PolicyAction.DOWNWEIGHT,
        )

    def test_config_rejects_incoherent_settings(self):
        with self.assertRaises(ValueError):
            PolicyConfig(t_brake_s=5.0, t_warn_s=4.0).validate()
        with self.assertRaises(ValueError):
            PolicyConfig(accel_brake_mps2=-1.0, accel_warn_mps2=-2.0).validate()
        with self.assertRaises(ValueError):
            PolicyConfig(reject_score=0.5).validate()
        with self.assertRaises(ValueError):
            PolicyConfig(caution_decel_mps2=1.0).validate()


# ======================================================================================
# Control
# ======================================================================================


class TestSafetyPolicy(unittest.TestCase):
    def setUp(self) -> None:
        self.policy = SafetyPolicy(blind_intersection(), PolicyConfig())

    def _ego(self, y_m: float, speed_mps: float = 13.9):
        return make_state("ego_01", x_m=0.0, y_m=y_m, speed_mps=speed_mps, heading_deg=90.0)

    def _remote(self, x_m: float, speed_mps: float = 13.9):
        return make_state("veh_07", x_m=x_m, y_m=0.0, speed_mps=speed_mps, heading_deg=0.0)

    def test_trusted_imminent_conflict_brakes(self):
        step = self.policy.decide(
            0, self._ego(-20.0), self._remote(-20.0), 13.9, 0.1
        )
        self.assertEqual(step.action, ACTION_BRAKE)
        self.assertEqual(step.accel_cmd, -4.5)
        self.assertTrue(step.conflict_predicted)
        self.assertTrue(step.info_trusted)
        self.assertEqual(self.policy.first_brake_ms, 0)
        self.assertEqual(self.policy.first_warning_ms, 0)

    def test_response_latches_when_the_trigger_flickers(self):
        """Regression: unlatched control produced six hard-braking episodes in a benign run."""
        self.policy.decide(0, self._ego(-20.0), self._remote(-20.0), 13.9, 0.1)
        step = self.policy.decide(100, self._ego(-20.0), None, 13.9, 0.1)
        self.assertEqual(step.action, ACTION_BRAKE)
        self.assertTrue(step.latched)

    def test_latch_releases_once_the_ego_has_cleared(self):
        self.policy.decide(0, self._ego(-20.0), self._remote(-20.0), 13.9, 0.1)
        step = self.policy.decide(1000, self._ego(30.0), None, 13.9, 0.1)
        self.assertEqual(step.action, ACTION_CRUISE)
        self.assertFalse(step.latched)

    def test_untrusted_evidence_can_warn_but_never_brake(self):
        event_state = self._remote(-20.0)
        self.policy._belief = None
        # Feed a down-weighted message rather than perception.
        from v2xguard.schemas import MessageEvent

        event = MessageEvent(
            run_id="r", scenario_id="s", sim_time_ms=0, receive_time_ms=0,
            sender_id="veh_07", receiver_id="ego_01",
            x_m=event_state.x_m, y_m=event_state.y_m, speed_mps=event_state.speed_mps,
            accel_mps2=0.0, heading_deg=0.0, sequence_no=1,
        )
        action = self.policy.ingest(event, _decision(True, 1.5), 0)
        self.assertEqual(action, PolicyAction.DOWNWEIGHT)
        step = self.policy.decide(0, self._ego(-20.0), None, 13.9, 0.1)
        self.assertEqual(step.action, ACTION_WARN)
        self.assertEqual(step.accel_cmd, -2.0)
        self.assertFalse(step.info_trusted)

    def test_rejected_message_never_reaches_the_belief(self):
        from v2xguard.schemas import MessageEvent

        event = MessageEvent(
            run_id="r", scenario_id="s", sim_time_ms=0, receive_time_ms=0,
            sender_id="veh_07", receiver_id="ego_01",
            x_m=-20.0, y_m=0.0, speed_mps=13.9, accel_mps2=0.0, heading_deg=0.0,
            sequence_no=1,
        )
        self.assertEqual(self.policy.ingest(event, _decision(True, 5.0), 0), PolicyAction.REJECT)
        self.assertIsNone(self.policy._belief)

    def test_silence_near_the_junction_falls_back_to_assured_clear_distance(self):
        step = self.policy.decide(0, self._ego(-30.0), None, 13.9, 0.1)
        self.assertEqual(step.action, ACTION_CAUTION)
        self.assertLess(step.accel_cmd, 0.0)
        self.assertGreaterEqual(step.accel_cmd, -4.5)
        self.assertEqual(step.info_source, "none")

    def test_caution_deceleration_respects_the_braking_limit(self):
        step = self.policy.decide(0, self._ego(-10.0, speed_mps=13.9), None, 13.9, 0.1)
        self.assertGreaterEqual(step.accel_cmd, self.policy.config.accel_brake_mps2)

    def test_observing_an_empty_junction_is_positive_evidence(self):
        """Otherwise a detector that rejects everything strands the ego at the line."""
        step = self.policy.decide(
            0, self._ego(-5.0), None, 13.9, 0.1, area_observed=True
        )
        self.assertEqual(step.info_source, "observed_clear")
        self.assertTrue(step.info_trusted)
        self.assertEqual(step.action, ACTION_CRUISE)

    def test_observed_clear_overrides_an_unverified_belief(self):
        from v2xguard.schemas import MessageEvent

        event = MessageEvent(
            run_id="r", scenario_id="s", sim_time_ms=0, receive_time_ms=0,
            sender_id="veh_07", receiver_id="ego_01",
            x_m=-20.0, y_m=0.0, speed_mps=13.9, accel_mps2=0.0, heading_deg=0.0,
            sequence_no=1,
        )
        self.policy.ingest(event, _decision(True, 1.5), 0)
        step = self.policy.decide(0, self._ego(-5.0), None, 13.9, 0.1, area_observed=True)
        self.assertEqual(step.action, ACTION_CRUISE)

    def test_far_from_the_junction_silence_is_no_reason_to_slow(self):
        step = self.policy.decide(0, self._ego(-200.0), None, 13.9, 0.1)
        self.assertEqual(step.action, ACTION_CRUISE)

    def test_stale_belief_is_discarded_rather_than_extrapolated_forever(self):
        from v2xguard.schemas import MessageEvent

        event = MessageEvent(
            run_id="r", scenario_id="s", sim_time_ms=0, receive_time_ms=0,
            sender_id="veh_07", receiver_id="ego_01",
            x_m=-20.0, y_m=0.0, speed_mps=13.9, accel_mps2=0.0, heading_deg=0.0,
            sequence_no=1,
        )
        self.policy.ingest(event, _decision(False, 0.1), 0)
        fresh = self.policy._current_estimate(100, None)
        self.assertIsNotNone(fresh)
        stale = self.policy._current_estimate(5000, None)
        self.assertIsNone(stale)

    def test_perception_outranks_messages(self):
        from v2xguard.schemas import MessageEvent

        event = MessageEvent(
            run_id="r", scenario_id="s", sim_time_ms=0, receive_time_ms=0,
            sender_id="veh_07", receiver_id="ego_01",
            x_m=-90.0, y_m=0.0, speed_mps=13.9, accel_mps2=0.0, heading_deg=0.0,
            sequence_no=1,
        )
        self.policy.ingest(event, _decision(False, 0.1), 0)
        estimate = self.policy._current_estimate(0, self._remote(-10.0))
        self.assertEqual(estimate.source, "perception")
        self.assertAlmostEqual(estimate.state.x_m, -10.0)

    def test_policy_never_reads_the_detector_identity(self):
        """The controller must be identical across configurations, or the comparison is rigged."""
        source = SafetyPolicy.decide.__code__.co_names + SafetyPolicy.ingest.__code__.co_names
        self.assertNotIn("detector_id", source)

    def test_reset_clears_history_between_runs(self):
        self.policy.decide(0, self._ego(-20.0), self._remote(-20.0), 13.9, 0.1)
        self.policy.reset()
        self.assertEqual(self.policy.steps, [])
        self.assertIsNone(self.policy.first_warning_ms)
        self.assertIsNone(self.policy.first_brake_ms)
        self.assertEqual(sum(self.policy.gate_counts.values()), 0)

    def test_steps_are_recorded_in_order_and_serialisable(self):
        for t in (0, 100, 200):
            self.policy.decide(t, self._ego(-40.0), None, 13.9, 0.1)
        self.assertEqual([s.time_ms for s in self.policy.steps], [0, 100, 200])
        payload = self.policy.steps[0].as_dict()
        self.assertIn("action", payload)
        self.assertIn("info_trusted", payload)

    def test_infinite_ttc_serialises_as_null(self):
        step = self.policy.decide(0, self._ego(-200.0), None, 13.9, 0.1)
        self.assertIsNone(step.as_dict()["ttc_s"])


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
