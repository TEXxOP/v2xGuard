"""Benign-only threshold calibration.

The claim this module has to support is that thresholds were never chosen after looking at
attacked data. Two things make that checkable: the collector only ever sees benign component
rows, and the Bonferroni split plus the quantile arithmetic are deterministic functions of
those rows. Both are tested here.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from v2xguard.detect.calibrate import (
    CALIBRATED_COMPONENTS,
    PERMISSIVE,
    CalibrationResult,
    ComponentCollector,
    fit_thresholds,
    permissive_configs,
)
from v2xguard.detect.plausibility import PlausibilityConfig
from v2xguard.detect.trajectory import TrajectoryConfig


def _rows(n=100, offroad=1.0, residual=1.0, age=100.0, has_reference=1.0):
    return [
        {
            "offroad_m": offroad,
            "residual_m": residual,
            "age_ms": age,
            "has_reference": has_reference,
        }
        for _ in range(n)
    ]


class TestPermissiveConfigs(unittest.TestCase):
    def test_harvesting_configs_flag_nothing(self):
        """Every benign message must be trusted, or the reference track stops advancing."""
        plaus, traj = permissive_configs()
        self.assertEqual(plaus.eps_road_m, PERMISSIVE)
        self.assertEqual(traj.tau_r_m, PERMISSIVE)
        self.assertEqual(traj.tau_age_ms, PERMISSIVE)

    def test_harvesting_configs_are_still_valid(self):
        plaus, traj = permissive_configs()
        plaus.validate()
        traj.validate()

    def test_hard_physical_limits_are_not_relaxed(self):
        """Speed and acceleration bounds are configuration, not calibration."""
        plaus, _ = permissive_configs()
        self.assertEqual(plaus.v_max_mps, PlausibilityConfig().v_max_mps)
        self.assertEqual(plaus.a_min_mps2, PlausibilityConfig().a_min_mps2)


class TestComponentCollector(unittest.TestCase):
    def test_collects_every_calibrated_component(self):
        collector = ComponentCollector()
        collector.add_run(1000, _rows(50))
        self.assertEqual(
            collector.counts(), {"offroad_m": 50, "residual_m": 50, "age_ms": 50}
        )

    def test_only_the_calibrated_components_are_kept(self):
        collector = ComponentCollector()
        collector.add_run(1000, [{"offroad_m": 1.0, "duplicate_seq": 1.0, "age_ms": 5.0}])
        self.assertEqual(set(collector.samples), set(CALIBRATED_COMPONENTS))

    def test_a_residual_without_a_reference_is_not_a_sample(self):
        """It is a placeholder zero, and fitting on it would drag the threshold down."""
        collector = ComponentCollector()
        collector.add_run(1000, _rows(10, has_reference=0.0))
        self.assertEqual(collector.counts()["residual_m"], 0)
        self.assertEqual(collector.counts()["age_ms"], 10)

    def test_missing_keys_are_skipped_rather_than_defaulted(self):
        collector = ComponentCollector()
        collector.add_run(1000, [{"age_ms": 40.0}])
        self.assertEqual(collector.counts()["offroad_m"], 0)
        self.assertEqual(collector.counts()["age_ms"], 1)

    def test_seeds_are_recorded_once_each_and_in_order(self):
        collector = ComponentCollector()
        collector.add_run(1002, _rows(1))
        collector.add_run(1000, _rows(1))
        collector.add_run(1002, _rows(1))
        self.assertEqual(collector.seeds, [1002, 1000])

    def test_samples_accumulate_across_runs(self):
        collector = ComponentCollector()
        collector.add_run(1000, _rows(10, age=50.0))
        collector.add_run(1001, _rows(10, age=150.0))
        self.assertEqual(collector.counts()["age_ms"], 20)
        self.assertEqual(min(collector.samples["age_ms"]), 50.0)
        self.assertEqual(max(collector.samples["age_ms"]), 150.0)


class TestFitThresholds(unittest.TestCase):
    def _collector(self, **kw):
        collector = ComponentCollector()
        collector.add_run(1000, _rows(**kw))
        return collector

    def test_the_fpr_budget_is_split_across_components(self):
        """The union of three checks inflates the joint rate, so each gets target/3."""
        result = fit_thresholds(self._collector(), target_fpr=0.03)
        self.assertAlmostEqual(result.per_component_alpha, 0.01)
        self.assertEqual(len(CALIBRATED_COMPONENTS), 3)

    def test_threshold_is_an_upper_quantile_times_the_safety_factor(self):
        collector = ComponentCollector()
        collector.add_run(
            1000,
            [
                {"offroad_m": float(i), "residual_m": 1.0, "age_ms": 100.0,
                 "has_reference": 1.0}
                for i in range(1000)
            ],
        )
        result = fit_thresholds(collector, target_fpr=0.03, safety_factor=2.0)
        expected_q = float(np.percentile(np.arange(1000.0), 99.0))
        self.assertAlmostEqual(result.quantiles["offroad_m"], expected_q)
        self.assertAlmostEqual(result.thresholds["eps_road_m"], expected_q * 2.0)

    def test_a_floor_keeps_a_clean_channel_from_flagging_everything(self):
        """With a near-zero benign quantile, an unfloored threshold flags every message."""
        result = fit_thresholds(
            self._collector(offroad=0.0, residual=0.0, age=0.0), safety_factor=1.0
        )
        self.assertGreaterEqual(result.thresholds["eps_road_m"], 0.5)
        self.assertGreaterEqual(result.thresholds["tau_r_m"], 0.5)
        self.assertGreaterEqual(result.thresholds["tau_age_ms"], 60.0)

    def test_floors_are_overridable(self):
        result = fit_thresholds(
            self._collector(offroad=0.0, residual=0.0, age=0.0),
            safety_factor=1.0,
            floors={"offroad_m": 9.0, "residual_m": 0.5, "age_ms": 60.0},
        )
        self.assertAlmostEqual(result.thresholds["eps_road_m"], 9.0)

    def test_a_larger_safety_factor_never_tightens_a_threshold(self):
        loose = fit_thresholds(self._collector(offroad=5.0), safety_factor=2.0)
        tight = fit_thresholds(self._collector(offroad=5.0), safety_factor=1.0)
        self.assertGreaterEqual(
            loose.thresholds["eps_road_m"], tight.thresholds["eps_road_m"]
        )

    def test_calibration_is_deterministic(self):
        a = fit_thresholds(self._collector(offroad=3.0))
        b = fit_thresholds(self._collector(offroad=3.0))
        self.assertEqual(a.thresholds, b.thresholds)

    def test_refuses_to_fit_a_component_with_no_benign_samples(self):
        """Better to fail loudly than to emit a threshold backed by nothing."""
        collector = ComponentCollector()
        collector.add_run(1000, _rows(10, has_reference=0.0))
        with self.assertRaises(ValueError) as ctx:
            fit_thresholds(collector)
        self.assertIn("residual_m", str(ctx.exception))

    def test_rejects_impossible_targets(self):
        with self.assertRaises(ValueError):
            fit_thresholds(self._collector(), target_fpr=0.0)
        with self.assertRaises(ValueError):
            fit_thresholds(self._collector(), target_fpr=1.0)
        with self.assertRaises(ValueError):
            fit_thresholds(self._collector(), safety_factor=0.5)

    def test_provenance_is_recorded_with_the_thresholds(self):
        collector = ComponentCollector()
        collector.add_run(1000, _rows(5))
        collector.add_run(1001, _rows(5))
        result = fit_thresholds(collector, disturbance_level="degraded")
        self.assertEqual(result.calibration_seeds, [1000, 1001])
        self.assertEqual(result.disturbance_level, "degraded")
        self.assertEqual(result.n_samples["age_ms"], 10)
        self.assertTrue(result.created_utc)


class TestCalibrationResult(unittest.TestCase):
    def _result(self):
        collector = ComponentCollector()
        collector.add_run(1000, _rows(20, offroad=2.0, residual=1.5, age=120.0))
        return fit_thresholds(collector, disturbance_level="nominal")

    def test_derived_configs_carry_the_fitted_thresholds(self):
        result = self._result()
        plaus = result.plausibility_config()
        traj = result.trajectory_config()
        self.assertAlmostEqual(plaus.eps_road_m, result.thresholds["eps_road_m"])
        self.assertAlmostEqual(traj.tau_r_m, result.thresholds["tau_r_m"])
        self.assertAlmostEqual(traj.tau_age_ms, result.thresholds["tau_age_ms"])

    def test_derived_configs_preserve_uncalibrated_settings(self):
        result = self._result()
        base_plaus = PlausibilityConfig(v_max_mps=30.0, speed_margin_mps=4.0)
        base_traj = TrajectoryConfig(reorder_window=7, max_dt_ms=1234.0)
        self.assertEqual(result.plausibility_config(base_plaus).v_max_mps, 30.0)
        self.assertEqual(result.plausibility_config(base_plaus).speed_margin_mps, 4.0)
        self.assertEqual(result.trajectory_config(base_traj).reorder_window, 7)
        self.assertEqual(result.trajectory_config(base_traj).max_dt_ms, 1234.0)

    def test_derived_configs_are_valid(self):
        result = self._result()
        result.plausibility_config().validate()
        result.trajectory_config().validate()

    def test_round_trip_through_disk(self):
        result = self._result()
        with tempfile.TemporaryDirectory() as tmp:
            path = result.save(Path(tmp) / "nested" / "calibration.json")
            restored = CalibrationResult.load(path)
        self.assertEqual(restored.thresholds, result.thresholds)
        self.assertEqual(restored.calibration_seeds, result.calibration_seeds)
        self.assertEqual(restored.created_utc, result.created_utc)

    def test_saved_file_is_sorted_and_human_readable(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._result().save(Path(tmp) / "calibration.json")
            text = path.read_text(encoding="utf-8")
        payload = json.loads(text)
        self.assertIn("thresholds", payload)
        self.assertIn("quantiles", payload)
        self.assertEqual(list(payload), sorted(payload))
        self.assertTrue(text.endswith("\n"))


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
