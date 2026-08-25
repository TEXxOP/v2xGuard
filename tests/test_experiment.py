"""The experiment protocol: pre-registration, reproducible runs, honest aggregation.

Three claims live in this module, and each is only worth as much as its test:

1. The design -- grid, configs, seeds -- is hashed and frozen *before* any run executes,
   and adding fitted thresholds afterwards provably does not change that hash.
2. A run is a pure function of ``(seed, factor combination, config)``: executing it twice
   produces byte-identical evidence.
3. The ranking that answers the research question does not depend on dictionary order.

The last one sounds like a detail. It is not: without it, which detector the study reports
as "safest" among tied detectors is decided by Python's iteration order.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict, List, Optional

from v2xguard.detect.plausibility import PlausibilityConfig
from v2xguard.detect.trajectory import TrajectoryConfig
from v2xguard.experiment.aggregate import (
    GROUP_KEYS,
    SAFETY_CRITERIA,
    aggregate,
    group_by,
    load_runs,
    markdown_table,
    paired_detector_diff,
    rank_disagreement,
    rank_disagreement_multi,
)
from v2xguard.experiment.campaign import (
    CampaignConfig,
    disturbance_profile,
    load_campaign_config,
    run_campaign,
)
from v2xguard.experiment.manifest import ExperimentManifest, FactorGrid, run_id_for
from v2xguard.experiment.runner import RunSpec, _normalise_components, execute_run
from v2xguard.msglab.attacks import all_attack_levels
from v2xguard.rng import split_seeds
from v2xguard.safety.policy import PolicyConfig
from v2xguard.schemas import ReasonCode
from v2xguard.sim.kinematic import ScenarioConfig


def _grid(**overrides) -> FactorGrid:
    base = dict(
        detector_ids=["plausibility", "trajectory", "combined"],
        attack_levels=["benign", "spoof_lateral_large"],
        disturbance_levels=["clean", "nominal"],
        calibration_seeds=[1000, 1001],
        evaluation_seeds=[1002, 1003, 1004],
    )
    base.update(overrides)
    return FactorGrid(**base)


def _manifest(**overrides) -> ExperimentManifest:
    base: Dict[str, Any] = dict(
        experiment_id="week1_test",
        scenario_id="blind_intersection_v1",
        grid=_grid(),
        scenario_config={"dt_s": 0.1, "max_time_s": 30.0},
        policy_config={"t_brake_s": 1.5},
        detector_config={"eps_road_m": 2.0},
        cam_config={"rate_hz": 10.0},
    )
    base.update(overrides)
    return ExperimentManifest(**base)


class TestFactorGrid(unittest.TestCase):
    def test_the_evaluation_count_is_the_full_factorial(self):
        self.assertEqual(_grid().n_evaluation_runs(), 3 * 2 * 2 * 3)

    def test_calibration_is_detector_agnostic(self):
        """One permissive benign pass per (disturbance, seed) feeds every detector.

        Calibrating once per detector would multiply the benign runs for no benefit: the
        component samples a detector needs do not depend on which detector collected them.
        """
        self.assertEqual(_grid().n_calibration_runs(), 2 * 2)
        self.assertEqual(
            _grid(detector_ids=["combined"]).n_calibration_runs(),
            _grid().n_calibration_runs(),
        )

    def test_rejects_seeds_shared_between_calibration_and_evaluation(self):
        """A shared seed leaks the test set into threshold fitting and voids every FPR."""
        with self.assertRaises(ValueError) as ctx:
            _grid(calibration_seeds=[1000, 1002]).validate()
        self.assertIn("1002", str(ctx.exception))

    def test_rejects_an_empty_factor(self):
        for field_name in (
            "detector_ids",
            "attack_levels",
            "disturbance_levels",
            "calibration_seeds",
            "evaluation_seeds",
        ):
            with self.subTest(field=field_name):
                with self.assertRaises(ValueError) as ctx:
                    _grid(**{field_name: []}).validate()
                self.assertIn(field_name, str(ctx.exception))

    def test_a_valid_grid_is_returned_for_chaining(self):
        grid = _grid()
        self.assertIs(grid.validate(), grid)

    def test_the_seed_splitter_produces_a_grid_that_validates(self):
        cal, ev = split_seeds(range(1000, 1020), 8)
        _grid(calibration_seeds=list(cal), evaluation_seeds=list(ev)).validate()


class TestRunId(unittest.TestCase):
    def test_the_id_is_reconstructible_from_the_factor_combination(self):
        """A claim in the report cites a run id; that id must not depend on run order."""
        self.assertEqual(
            run_id_for("exp", "combined", "benign", "nominal", 7),
            "exp:eval:combined:benign:nominal:s0007",
        )

    def test_seeds_are_zero_padded_so_ids_sort_like_numbers(self):
        ids = sorted(run_id_for("e", "d", "a", "n", s) for s in (7, 12, 100))
        self.assertEqual([i.rsplit(":", 1)[1] for i in ids], ["s0007", "s0012", "s0100"])

    def test_the_role_separates_calibration_from_evaluation_artefacts(self):
        self.assertIn(":cal:", run_id_for("e", "permissive", "benign", "nominal", 1, role="cal"))
        self.assertNotEqual(
            run_id_for("e", "d", "a", "n", 1, role="cal"),
            run_id_for("e", "d", "a", "n", 1),
        )

    def test_every_cell_of_the_grid_gets_a_distinct_id(self):
        grid = _grid()
        ids = [
            run_id_for("e", d, a, n, s)
            for d in grid.detector_ids
            for a in grid.attack_levels
            for n in grid.disturbance_levels
            for s in grid.evaluation_seeds
        ]
        self.assertEqual(len(set(ids)), grid.n_evaluation_runs())

    def test_ids_stay_distinct_once_flattened_into_filenames(self):
        grid = _grid()
        names = {
            run_id_for("e", d, a, n, s).replace(":", "__")
            for d in grid.detector_ids
            for a in grid.attack_levels
            for n in grid.disturbance_levels
            for s in grid.evaluation_seeds
        }
        self.assertEqual(len(names), grid.n_evaluation_runs())


class TestExperimentManifest(unittest.TestCase):
    def test_the_design_hash_covers_the_seed_allocation(self):
        base = _manifest().config_hash()
        moved = _manifest(grid=_grid(evaluation_seeds=[1002, 1003, 1005])).config_hash()
        self.assertNotEqual(base, moved)

    def test_the_design_hash_covers_every_configuration_block(self):
        base = _manifest().config_hash()
        for block, value in (
            ("scenario_config", {"dt_s": 0.05}),
            ("policy_config", {"t_brake_s": 2.0}),
            ("detector_config", {"eps_road_m": 3.0}),
            ("cam_config", {"rate_hz": 2.0}),
        ):
            with self.subTest(block=block):
                self.assertNotEqual(base, _manifest(**{block: value}).config_hash())

    def test_the_hash_ignores_annotations_and_timestamps(self):
        """Otherwise re-serialising the same design would look like a design change."""
        self.assertEqual(
            _manifest(notes="first pass", created_utc="2026-01-01T00:00:00+00:00").config_hash(),
            _manifest(notes="rewritten", created_utc="2026-08-23T12:00:00+00:00").config_hash(),
        )

    def test_the_hash_does_not_depend_on_key_insertion_order(self):
        a = _manifest(scenario_config={"dt_s": 0.1, "max_time_s": 30.0})
        b = _manifest(scenario_config={"max_time_s": 30.0, "dt_s": 0.1})
        self.assertEqual(a.config_hash(), b.config_hash())

    def test_freezing_records_when_the_design_was_locked(self):
        manifest = _manifest()
        self.assertIsNone(manifest.frozen_at)
        with tempfile.TemporaryDirectory() as tmp:
            manifest.freeze(Path(tmp) / "nested" / "manifest.json")
        self.assertTrue(manifest.frozen_at)

    def test_freezing_refuses_an_invalid_design(self):
        """The pre-registration is the last chance to catch a leaked seed."""
        manifest = _manifest(grid=_grid(calibration_seeds=[1000, 1002]))
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                manifest.freeze(Path(tmp) / "manifest.json")

    def test_the_calibration_amendment_does_not_change_the_design_hash(self):
        """The central provenance claim: thresholds were added, the design was not edited."""
        manifest = _manifest()
        before = manifest.config_hash()
        with tempfile.TemporaryDirectory() as tmp:
            path = manifest.freeze(Path(tmp) / "manifest.json")
            manifest.amend_calibration({"nominal": {"eps_road_m": 1.7}}, path)
            payload = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(manifest.config_hash(), before)
        self.assertEqual(payload["config_hash"], before)
        self.assertEqual(payload["calibration"]["nominal"]["eps_road_m"], 1.7)

    def test_round_trip_through_disk(self):
        manifest = _manifest()
        with tempfile.TemporaryDirectory() as tmp:
            path = manifest.freeze(Path(tmp) / "manifest.json")
            manifest.amend_calibration({"nominal": {"tau_r_m": 2.5}}, path)
            restored = ExperimentManifest.load(path)
        self.assertEqual(restored.config_hash(), manifest.config_hash())
        self.assertEqual(restored.grid.evaluation_seeds, manifest.grid.evaluation_seeds)
        self.assertEqual(restored.frozen_at, manifest.frozen_at)
        self.assertEqual(restored.calibration, manifest.calibration)
        self.assertIsInstance(restored.grid, FactorGrid)

    def test_the_frozen_file_is_sorted_and_newline_terminated(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = _manifest().freeze(Path(tmp) / "manifest.json")
            text = path.read_text(encoding="utf-8")
        payload = json.loads(text)
        self.assertEqual(list(payload), sorted(payload))
        self.assertTrue(text.endswith("\n"))
        self.assertIn("config_hash", payload)


class TestNormaliseComponents(unittest.TestCase):
    def test_detector_prefixes_are_stripped_for_the_calibrator(self):
        """The combined detector namespaces its components; the calibrator must not care."""
        flat = _normalise_components(
            {"plausibility.offroad_m": 1.5, "trajectory.age_ms": 40.0}
        )
        self.assertEqual(flat, {"offroad_m": 1.5, "age_ms": 40.0})

    def test_unprefixed_components_pass_through_unchanged(self):
        self.assertEqual(_normalise_components({"residual_m": 0.4}), {"residual_m": 0.4})

    def test_the_final_segment_is_the_component_name(self):
        self.assertEqual(_normalise_components({"a.b.age_ms": 1.0}), {"age_ms": 1.0})


class TestExecuteRun(unittest.TestCase):
    """One run end to end. These are slower than the rest; each one earns its cost."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.scenario = ScenarioConfig().validate()
        cls.policy = PolicyConfig().validate()
        cls.channel, cls.cam = disturbance_profile("nominal")
        cls.attacks = all_attack_levels()

    def _run(
        self,
        *,
        attack_level: str = "benign",
        detector_id: str = "combined",
        seed: int = 1012,
        output_dir: Optional[Path] = None,
        **kwargs,
    ):
        spec = RunSpec(
            run_id=run_id_for("t", detector_id, attack_level, "nominal", seed),
            seed=seed,
            detector_id=detector_id,
            attack_level=attack_level,
            disturbance_level="nominal",
        )
        return execute_run(
            spec,
            scenario=self.scenario,
            cam=self.cam,
            channel=self.channel,
            attack=self.attacks[attack_level],
            plausibility=PlausibilityConfig(),
            trajectory=TrajectoryConfig(),
            policy_config=self.policy,
            config_hash="test_hash",
            output_dir=output_dir,
            **kwargs,
        )

    def test_a_run_is_reproducible_byte_for_byte(self):
        """Reproducibility is the claim the evidence store's digest exists to support."""
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            first = self._run(attack_level="spoof_lateral_large", output_dir=Path(a))
            second = self._run(attack_level="spoof_lateral_large", output_dir=Path(b))
        self.assertIsNotNone(first.manifest.events_sha256)
        self.assertEqual(first.manifest.events_sha256, second.manifest.events_sha256)
        self.assertEqual(first.summary_row(), second.summary_row())

    def test_a_different_seed_produces_different_evidence(self):
        """The counterpart: if seeds did not matter, the bootstrap would be measuring noise
        it invented rather than variation across scenarios."""
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            first = self._run(seed=1012, output_dir=Path(a))
            second = self._run(seed=1013, output_dir=Path(b))
        self.assertNotEqual(first.manifest.events_sha256, second.manifest.events_sha256)

    def test_the_summary_row_namespaces_every_metric_family(self):
        row = self._run(attack_level="spoof_lateral_large").summary_row()
        self.assertIn("cls_f1", row)
        self.assertIn("safe_min_ttc_s", row)
        self.assertIn("gate_accept", row)
        self.assertIn("safe_collision", row)
        # Un-namespaced metric names would collide: both families define a "latency".
        self.assertNotIn("f1", row)

    def test_the_summary_row_carries_enough_provenance_to_re_execute(self):
        row = self._run().summary_row()
        for key in ("run_id", "seed", "detector_id", "attack_level", "disturbance_level",
                    "config_hash", "n_events"):
            self.assertIn(key, row)
        self.assertEqual(row["config_hash"], "test_hash")
        self.assertGreater(row["n_events"], 0)

    def test_the_reason_counts_name_the_rule_that_fired(self):
        """Recall alone cannot distinguish "a check failed" from "no check applied"."""
        row = self._run(attack_level="spoof_longitudinal_large").summary_row()
        fired = {k: v for k, v in row.items() if k.startswith("reason_")}
        self.assertTrue(fired)
        self.assertIn(f"reason_{ReasonCode.TRAJ_RESIDUAL}", fired)
        self.assertTrue(all(v > 0 for v in fired.values()))

    def test_a_benign_run_reports_no_attacked_transmissions(self):
        benign = self._run().summary_row()
        attacked = self._run(attack_level="spoof_lateral_large").summary_row()
        self.assertEqual(benign["n_attacked_transmissions"], 0)
        self.assertGreater(attacked["n_attacked_transmissions"], 0)

    def test_the_benign_baseline_crosses_the_junction_safely(self):
        """If the honest case were unsafe, no attack effect could be attributed."""
        row = self._run().summary_row()
        self.assertFalse(row["safe_collision"])
        self.assertFalse(row["safe_ego_did_not_clear"])
        self.assertEqual(row["cls_fpr"], 0.0)

    def test_artefacts_are_written_under_a_filesystem_safe_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(output_dir=Path(tmp), write_step_trace=True)
            safe = result.spec.run_id.replace(":", "__")
            root = Path(tmp)
            self.assertTrue((root / "events" / f"{safe}.jsonl").is_file())
            self.assertTrue((root / "manifests" / f"{safe}.json").is_file())
            self.assertTrue((root / "traces" / f"{safe}.jsonl").is_file())
            self.assertNotIn(":", safe)

    def test_the_step_trace_is_written_only_when_requested(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._run(output_dir=Path(tmp))
            self.assertFalse((Path(tmp) / "traces").exists())

    def test_nothing_is_written_without_an_output_directory(self):
        """Metrics are computed for every run; event logs are kept for an audit subset."""
        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(output_dir=None)
            self.assertEqual(list(Path(tmp).iterdir()), [])
        self.assertIsNone(result.manifest.events_sha256)
        self.assertIsNone(result.manifest.events_path)
        self.assertGreater(result.manifest.n_events, 0)

    def test_component_samples_are_collected_only_when_asked(self):
        self.assertEqual(self._run().component_rows, [])
        self.assertTrue(self._run(collect_components=True).component_rows)

    def test_collected_components_are_in_the_flat_calibration_namespace(self):
        rows = self._run(collect_components=True).component_rows
        self.assertTrue(all("." not in key for row in rows for key in row))
        self.assertIn("offroad_m", rows[0])
        self.assertIn("age_ms", rows[0])

    def test_the_manifest_records_the_thresholds_actually_used(self):
        """A run's numbers are meaningless without the thresholds that produced them."""
        thresholds = self._run().manifest.extra["thresholds"]
        self.assertEqual(thresholds["eps_road_m"], PlausibilityConfig().eps_road_m)
        self.assertEqual(thresholds["tau_r_m"], TrajectoryConfig().tau_r_m)


class TestAggregate(unittest.TestCase):
    def _rows(self) -> List[Dict[str, Any]]:
        rows = []
        for detector in ("plausibility", "combined"):
            for seed, (f1, collided) in enumerate(
                ((0.8, False), (0.6, True)), start=1002
            ):
                rows.append(
                    {
                        "detector_id": detector,
                        "attack_level": "spoof_lateral_large",
                        "disturbance_level": "nominal",
                        "seed": seed,
                        "cls_f1": f1 if detector == "combined" else f1 - 0.1,
                        "safe_collision": collided,
                        "cls_recall": None,
                    }
                )
        return rows

    def test_cells_are_the_design_factors(self):
        summaries = aggregate(self._rows(), ["cls_f1"], n_resamples=50)
        self.assertEqual([s.key["detector_id"] for s in summaries], ["combined", "plausibility"])
        self.assertTrue(all(s.n_runs == 2 for s in summaries))
        self.assertEqual(set(GROUP_KEYS), set(summaries[0].key))

    def test_cells_are_emitted_in_a_stable_order(self):
        forward = aggregate(self._rows(), ["cls_f1"], n_resamples=50)
        reversed_rows = aggregate(list(reversed(self._rows())), ["cls_f1"], n_resamples=50)
        self.assertEqual(
            [s.key for s in forward], [s.key for s in reversed_rows]
        )

    def test_booleans_are_aggregated_as_rates(self):
        summaries = aggregate(self._rows(), ["safe_collision"], n_resamples=50)
        self.assertAlmostEqual(summaries[0].metrics["safe_collision"].point, 0.5)

    def test_an_undefined_metric_is_reported_as_unavailable_not_as_zero(self):
        """`n/a` and `0.0` mean opposite things: no recall on a benign run is not perfect
        failure, and averaging it as zero would understate every detector."""
        summaries = aggregate(self._rows(), ["cls_recall"], n_resamples=50)
        self.assertIsNone(summaries[0].metrics["cls_recall"].point)
        self.assertEqual(summaries[0].n_defined["cls_recall"], 0)
        self.assertEqual(summaries[0].n_runs, 2)

    def test_a_missing_metric_key_is_treated_as_undefined(self):
        summaries = aggregate(self._rows(), ["safe_pet_s"], n_resamples=50)
        self.assertEqual(summaries[0].n_defined["safe_pet_s"], 0)

    def test_aggregation_is_deterministic(self):
        first = aggregate(self._rows(), ["cls_f1"], seed=7, n_resamples=200)
        second = aggregate(self._rows(), ["cls_f1"], seed=7, n_resamples=200)
        self.assertEqual(first[0].as_dict(), second[0].as_dict())

    def test_the_cell_dictionary_is_json_serialisable(self):
        summaries = aggregate(self._rows(), ["cls_f1", "cls_recall"], n_resamples=50)
        json.dumps([s.as_dict() for s in summaries])

    def test_grouping_keys_are_configurable(self):
        grouped = group_by(self._rows(), ("detector_id",))
        self.assertEqual(sorted(grouped), [("combined",), ("plausibility",)])

    def test_the_markdown_table_has_one_row_per_cell_and_strips_prefixes(self):
        summaries = aggregate(self._rows(), ["cls_f1"], n_resamples=50)
        table = markdown_table(summaries, ["cls_f1"])
        lines = table.splitlines()
        self.assertEqual(len(lines), 2 + len(summaries))
        self.assertIn("| f1 |", lines[0])

    def test_an_unavailable_metric_renders_as_not_applicable(self):
        summaries = aggregate(self._rows(), ["cls_recall"], n_resamples=50)
        self.assertIn("n/a", markdown_table(summaries, ["cls_recall"]))

    def test_runs_round_trip_through_the_jsonl_artefact(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "runs.jsonl"
            path.write_text(
                "".join(json.dumps(r) + "\n" for r in self._rows()) + "\n",
                encoding="utf-8",
            )
            self.assertEqual(load_runs(path), self._rows())


class TestPairedDetectorDiff(unittest.TestCase):
    def _rows(self, **overrides) -> List[Dict[str, Any]]:
        rows = [
            {"detector_id": "combined", "attack_level": "a", "disturbance_level": "n",
             "seed": 1, "cls_f1": 0.9},
            {"detector_id": "combined", "attack_level": "a", "disturbance_level": "n",
             "seed": 2, "cls_f1": 0.7},
            {"detector_id": "plausibility", "attack_level": "a", "disturbance_level": "n",
             "seed": 1, "cls_f1": 0.6},
            {"detector_id": "plausibility", "attack_level": "a", "disturbance_level": "n",
             "seed": 2, "cls_f1": 0.5},
        ]
        rows.extend(overrides.get("extra", []))
        return rows

    def test_the_difference_is_measured_on_identical_seeds(self):
        """Pairing cancels scenario variance, which otherwise swamps the detector effect."""
        interval = paired_detector_diff(self._rows(), "cls_f1", "combined", "plausibility")
        self.assertEqual(interval.n, 2)
        self.assertAlmostEqual(interval.point, 0.25)

    def test_a_seed_only_one_detector_ran_is_excluded(self):
        extra = [{"detector_id": "combined", "attack_level": "a", "disturbance_level": "n",
                  "seed": 3, "cls_f1": 0.99}]
        interval = paired_detector_diff(
            self._rows(extra=extra), "cls_f1", "combined", "plausibility"
        )
        self.assertEqual(interval.n, 2)

    def test_condition_filters_narrow_the_comparison(self):
        extra = [
            {"detector_id": "combined", "attack_level": "b", "disturbance_level": "n",
             "seed": 1, "cls_f1": 0.1},
            {"detector_id": "plausibility", "attack_level": "b", "disturbance_level": "n",
             "seed": 1, "cls_f1": 0.9},
        ]
        rows = self._rows(extra=extra)
        narrowed = paired_detector_diff(
            rows, "cls_f1", "combined", "plausibility", attack_level="b"
        )
        self.assertEqual(narrowed.n, 1)
        self.assertAlmostEqual(narrowed.point, -0.8)


class TestRankDisagreement(unittest.TestCase):
    """The research question, made computable: is the best classifier the safest driver?"""

    def _rows(self, scores) -> List[Dict[str, Any]]:
        """``scores`` maps detector -> (cls_f1, safe_collision, safe_min_gap_m).

        Every criterion in :data:`SAFETY_CRITERIA` gets a column, because a real run row
        always carries all of them; the two that no test reasons about are derived from the
        gap so they stay physically coherent with it.
        """
        rows = []
        for detector, (f1, collision, gap) in scores.items():
            rows.append(
                {
                    "detector_id": detector,
                    "attack_level": "spoof_longitudinal_large",
                    "disturbance_level": "nominal",
                    "seed": 1002,
                    "cls_f1": f1,
                    "safe_collision": collision,
                    "safe_min_gap_m": gap,
                    "safe_missed_warning": collision,
                    "safe_max_drac_mps2": 1.0 / gap,
                    "safe_ego_did_not_clear": False,
                }
            )
        return rows

    def test_reports_the_condition_where_the_best_classifier_is_not_the_safest(self):
        rows = self._rows(
            {"combined": (0.95, True, 0.2), "plausibility": (0.40, False, 9.0)}
        )
        (finding,) = rank_disagreement(rows)
        self.assertEqual(finding["best_by_classification"], "combined")
        self.assertEqual(finding["best_by_safety"], "plausibility")
        self.assertTrue(finding["disagree"])
        self.assertEqual(finding["attack_level"], "spoof_longitudinal_large")

    def test_no_disagreement_when_one_detector_wins_both_rankings(self):
        rows = self._rows(
            {"combined": (0.95, False, 9.0), "plausibility": (0.40, True, 0.2)}
        )
        (finding,) = rank_disagreement(rows)
        self.assertFalse(finding["disagree"])

    def test_a_tie_for_safest_is_not_a_disagreement(self):
        """Regression: ``min``/``max`` broke ties by dictionary order, so an arbitrary
        winner among equals became the study's headline finding."""
        rows = self._rows(
            {"combined": (0.95, False, 9.0), "plausibility": (0.40, False, 9.0)}
        )
        (finding,) = rank_disagreement(rows)
        self.assertTrue(finding["safety_tied"])
        self.assertFalse(finding["disagree"])
        self.assertEqual(finding["best_by_safety"], "combined, plausibility")

    def test_the_outcome_does_not_depend_on_row_order(self):
        scores = {"combined": (0.95, False, 9.0), "plausibility": (0.40, False, 9.0)}
        forward = rank_disagreement(self._rows(scores))
        backward = rank_disagreement(list(reversed(self._rows(scores))))
        self.assertEqual(forward, backward)

    def test_a_condition_with_a_single_detector_is_skipped(self):
        self.assertEqual(rank_disagreement(self._rows({"combined": (0.9, False, 9.0)})), [])

    def test_the_direction_of_better_is_explicit(self):
        """Gap is better when larger; collision rate when smaller. Reading both the same
        way would silently invert one of the two rankings."""
        rows = self._rows(
            {"combined": (0.95, False, 0.2), "plausibility": (0.40, False, 9.0)}
        )
        (finding,) = rank_disagreement(
            rows, safety_metric="safe_min_gap_m", safety_lower_is_better=False
        )
        self.assertEqual(finding["best_by_safety"], "plausibility")
        (inverted,) = rank_disagreement(
            rows, safety_metric="safe_min_gap_m", safety_lower_is_better=True
        )
        self.assertEqual(inverted["best_by_safety"], "combined")

    def test_scores_are_averaged_over_seeds_before_ranking(self):
        rows = self._rows({"combined": (1.0, True, 0.2), "plausibility": (0.4, False, 9.0)})
        rows.append({**rows[0], "seed": 1003, "safe_collision": False})
        (finding,) = rank_disagreement(rows)
        self.assertAlmostEqual(finding["safety_scores"]["combined"], 0.5)

    def test_every_criterion_is_reported_not_just_collisions(self):
        """A caution fallback can avoid all collisions and still be unusable, in which case
        a collision-only comparison ties at zero and reports "no disagreement"."""
        rows = self._rows(
            {"combined": (0.95, False, 0.2), "plausibility": (0.40, False, 9.0)}
        )
        findings = rank_disagreement_multi(rows)
        self.assertEqual(len(findings), len(SAFETY_CRITERIA))
        self.assertEqual(
            {f["safety_metric"] for f in findings}, {m for m, _ in SAFETY_CRITERIA}
        )
        gap = next(f for f in findings if f["safety_metric"] == "safe_min_gap_m")
        self.assertTrue(gap["disagree"])

    def test_a_criterion_missing_from_the_rows_is_an_error_not_an_omission(self):
        """A renamed metric would otherwise delete a criterion from the headline analysis
        while the report went on claiming five."""
        rows = [
            {k: v for k, v in row.items() if k != "safe_max_drac_mps2"}
            for row in self._rows(
                {"combined": (0.95, False, 0.2), "plausibility": (0.40, False, 9.0)}
            )
        ]
        with self.assertRaises(ValueError) as ctx:
            rank_disagreement_multi(rows)
        self.assertIn("safe_max_drac_mps2", str(ctx.exception))

    def test_a_criterion_undefined_for_every_run_is_reported_as_no_finding(self):
        """Different from a missing column: PET on a run where nobody entered the area is
        genuinely unrankable, and inventing a winner would be worse than staying silent."""
        rows = self._rows(
            {"combined": (0.95, False, 0.2), "plausibility": (0.40, False, 9.0)}
        )
        for row in rows:
            row["safe_max_drac_mps2"] = None
        findings = rank_disagreement_multi(rows)
        self.assertEqual(len(findings), len(SAFETY_CRITERIA) - 1)
        self.assertNotIn("safe_max_drac_mps2", {f["safety_metric"] for f in findings})


class TestCampaignConfigFile(unittest.TestCase):
    """The design file is the pre-registration, so it has to be read strictly.

    A loader that ignores an unrecognised key lets the design hash certify a design that
    never ran: you write ``n_evaluaton_seeds: 24``, the default 12 executes, and every
    manifest faithfully records the hash of a config you did not intend. Silence is the
    failure mode worth testing for.
    """

    REPO = Path(__file__).resolve().parents[1]

    def _write(self, body: str, suffix: str = ".yaml") -> Path:
        tmp = Path(tempfile.mkdtemp())
        path = tmp / f"design{suffix}"
        path.write_text(body, encoding="utf-8")
        return path

    def test_the_shipped_design_matches_the_defaults_that_produced_the_results(self):
        """`configs/week1.yaml` has to be the campaign that actually ran, or it is a fiction.

        The committed results were produced from the dataclass defaults. If the file drifts
        from them, the design hash printed in the file's own comment stops being reachable.
        """
        config_path = self.REPO / "configs" / "week1.yaml"
        if not config_path.exists():  # pragma: no cover - repo layout guard
            self.skipTest("configs/week1.yaml not present")
        self.assertEqual(load_campaign_config(config_path).as_dict(), CampaignConfig().as_dict())

    def test_the_smoke_design_is_smaller_than_the_real_one(self):
        config_path = self.REPO / "configs" / "smoke.yaml"
        if not config_path.exists():  # pragma: no cover - repo layout guard
            self.skipTest("configs/smoke.yaml not present")
        smoke = load_campaign_config(config_path)
        full = CampaignConfig()
        self.assertLess(smoke.n_evaluation_seeds, full.n_evaluation_seeds)
        self.assertLess(len(smoke.attack_levels), len(full.attack_levels))
        self.assertNotEqual(smoke.output_dir, full.output_dir)

    def test_yaml_and_json_are_both_accepted(self):
        yaml_cfg = load_campaign_config(self._write("experiment_id: y\nn_bootstrap: 7\n"))
        json_cfg = load_campaign_config(
            self._write('{"experiment_id": "y", "n_bootstrap": 7}', ".json")
        )
        self.assertEqual(yaml_cfg.as_dict(), json_cfg.as_dict())

    def test_an_unspecified_key_keeps_its_default(self):
        cfg = load_campaign_config(self._write("experiment_id: partial\n"))
        self.assertEqual(cfg.experiment_id, "partial")
        self.assertEqual(cfg.n_evaluation_seeds, CampaignConfig().n_evaluation_seeds)

    def test_a_misspelled_key_is_refused_and_named(self):
        with self.assertRaises(ValueError) as ctx:
            load_campaign_config(self._write("n_evaluaton_seeds: 24\n"))
        self.assertIn("n_evaluaton_seeds", str(ctx.exception))

    def test_a_quoted_number_is_refused_rather_than_coerced(self):
        """``target_fpr: "0.01"`` is a YAML mistake; coercing it hides the mistake."""
        with self.assertRaises(TypeError):
            load_campaign_config(self._write('target_fpr: "0.01"\n'))

    def test_a_seed_count_must_be_a_whole_number(self):
        with self.assertRaises(TypeError):
            load_campaign_config(self._write("n_evaluation_seeds: 12.5\n"))

    def test_a_bool_is_not_an_acceptable_integer(self):
        """``True`` is an ``int`` in Python, which would make ``n_bootstrap: true`` mean 1."""
        with self.assertRaises(TypeError):
            CampaignConfig.from_mapping({"n_bootstrap": True})

    def test_a_bare_string_is_not_a_factor_list(self):
        with self.assertRaises(TypeError):
            load_campaign_config(self._write("detector_ids: plausibility\n"))

    def test_an_empty_factor_list_is_refused(self):
        """An empty grid runs zero rows and reports success, which is worse than crashing."""
        with self.assertRaises(ValueError):
            load_campaign_config(self._write("disturbance_levels: []\n"))

    def test_an_empty_file_yields_the_defaults(self):
        self.assertEqual(
            load_campaign_config(self._write("")).as_dict(), CampaignConfig().as_dict()
        )

    def test_a_top_level_list_is_refused(self):
        with self.assertRaises(TypeError):
            load_campaign_config(self._write("- experiment_id: nope\n"))

    def test_an_integer_is_accepted_where_a_float_is_expected(self):
        """``safety_factor: 2`` is unambiguous and should not need a decimal point."""
        cfg = CampaignConfig.from_mapping({"safety_factor": 2})
        self.assertIsInstance(cfg.safety_factor, float)
        self.assertEqual(cfg.safety_factor, 2.0)


class TestCampaignProtocol(unittest.TestCase):
    """A miniature end-to-end campaign: the protocol executing in the documented order."""

    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls._tmp.name) / "results"
        cls.cfg = CampaignConfig(
            experiment_id="unit",
            output_dir=str(cls.out),
            detector_ids=["plausibility", "trajectory"],
            attack_levels=["benign", "spoof_lateral_large"],
            disturbance_levels=["nominal"],
            n_calibration_seeds=2,
            n_evaluation_seeds=2,
            n_bootstrap=50,
            notes="unit test campaign",
        )
        cls.result = run_campaign(cls.cfg, verbose=False)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def test_every_artefact_a_reader_needs_is_written(self):
        for relative in ("manifest.json", "runs.jsonl", "aggregate.json", "report.md",
                         "calibration/nominal.json"):
            with self.subTest(artefact=relative):
                self.assertTrue((self.out / relative).is_file())

    def test_the_full_grid_was_executed(self):
        manifest = ExperimentManifest.load(self.out / "manifest.json")
        self.assertEqual(self.result["n_runs"], manifest.grid.n_evaluation_runs())
        self.assertEqual(len(load_runs(self.out / "runs.jsonl")), self.result["n_runs"])

    def test_evaluation_seeds_were_reserved_before_calibration(self):
        """Checkable from the artefact alone: the thresholds name the seeds they saw."""
        manifest = ExperimentManifest.load(self.out / "manifest.json")
        reserved = set(manifest.grid.evaluation_seeds)
        fitted_on = set(manifest.calibration["nominal"]["calibration_seeds"])
        self.assertTrue(fitted_on)
        self.assertTrue(fitted_on.issubset(set(manifest.grid.calibration_seeds)))
        self.assertEqual(fitted_on & reserved, set())

    def test_the_frozen_design_hash_is_carried_by_every_run_and_the_report(self):
        design_hash = self.result["design_hash"]
        rows = load_runs(self.out / "runs.jsonl")
        self.assertTrue(all(r["config_hash"] == design_hash for r in rows))
        self.assertIn(design_hash, (self.out / "report.md").read_text(encoding="utf-8"))
        self.assertEqual(
            json.loads((self.out / "aggregate.json").read_text(encoding="utf-8"))["design_hash"],
            design_hash,
        )

    def test_the_manifest_hash_survives_the_calibration_amendment(self):
        manifest = ExperimentManifest.load(self.out / "manifest.json")
        self.assertIsNotNone(manifest.calibration)
        self.assertEqual(manifest.config_hash(), self.result["design_hash"])
        self.assertTrue(manifest.frozen_at)

    def test_event_logs_are_kept_for_the_documented_audit_subset(self):
        """Keeping every log costs ~100 MB and buys nothing; keeping none costs the audit."""
        logs = list((self.out / "events").glob("*.jsonl"))
        expected = (
            len(self.cfg.detector_ids)
            * len(self.cfg.attack_levels)
            * len(self.cfg.disturbance_levels)
            * self.cfg.audit_seeds_per_cell
        )
        self.assertEqual(len(logs), expected)
        self.assertTrue(all(":" not in p.name for p in logs))

    def test_the_calibration_used_only_benign_runs(self):
        payload = json.loads((self.out / "calibration" / "nominal.json").read_text("utf-8"))
        self.assertEqual(payload["disturbance_level"], "nominal")
        self.assertTrue(all(n > 0 for n in payload["n_samples"].values()))

    def test_the_thresholds_that_were_fitted_are_the_thresholds_that_ran(self):
        calibration = self.result["calibrations"]["nominal"]
        rows = load_runs(self.out / "runs.jsonl")
        manifests = list((self.out / "manifests").glob("*.json"))
        self.assertTrue(manifests)
        for path in manifests:
            used = json.loads(path.read_text(encoding="utf-8"))["extra"]["thresholds"]
            self.assertAlmostEqual(used["eps_road_m"], calibration.thresholds["eps_road_m"])
            self.assertAlmostEqual(used["tau_age_ms"], calibration.thresholds["tau_age_ms"])
        self.assertTrue(rows)

    def test_the_held_out_benign_false_positive_rate_is_reported(self):
        rows = load_runs(self.out / "runs.jsonl")
        benign = [r for r in rows if r["attack_level"] == "benign"]
        self.assertTrue(benign)
        self.assertTrue(all(r["cls_fpr"] is not None for r in benign))
        self.assertTrue(all(r["cls_recall"] is None for r in benign))

    def test_the_campaign_config_is_recorded_alongside_the_numbers(self):
        payload = json.loads((self.out / "aggregate.json").read_text(encoding="utf-8"))
        self.assertEqual(payload["config"]["experiment_id"], "unit")
        self.assertEqual(payload["config"]["notes"], "unit test campaign")
        self.assertTrue(payload["cells"])

    @staticmethod
    def _section(text: str, heading: str) -> str:
        """One ``## `` section of the report, so a check can be scoped to where it applies."""
        body = text.split(f"\n## {heading}", 1)
        assert len(body) == 2, f"no section titled {heading!r} in the report"
        return body[1].split("\n## ", 1)[0]

    def test_the_report_never_tabulates_a_criterion_that_separates_nothing(self):
        """A column of ``+0.000`` reads as "detector choice does not matter".

        Collision rate is held at zero by the fallback policy in this scenario, so pairing
        detectors on it yields nothing but zeros. The first version of the report printed
        that table anyway, next to distance criteria that differed by metres.

        Scoped to the paired section on purpose. The disagreement table still lists
        `collision` as a criterion it checked and found no disagreement on, which is a
        real result about the criterion and has to stay visible; what must not appear is a
        paired *difference* column of zeros dressed up as a measurement.
        """
        text = (self.out / "report.md").read_text(encoding="utf-8")
        rows = load_runs(self.out / "runs.jsonl")
        self.assertFalse(any(r["safe_collision"] for r in rows))
        paired = self._section(text, "Paired detector differences")
        self.assertNotIn("| `collision` |", paired)
        self.assertIn("| `min_gap_m` |", paired)
        self.assertIn("every paired difference was exactly zero", paired)
        self.assertIn(f"0 of {len(rows)} evaluation runs ended in a collision", paired)
        self.assertIn("| `collision` |", self._section(text, "Does the best classifier"))

    def test_the_report_states_how_many_disagreements_survive_a_paired_interval(self):
        """A ranking flip inside run-to-run noise must not be counted as a finding."""
        text = (self.out / "report.md").read_text(encoding="utf-8")
        self.assertIn("beyond noise", text)
        self.assertIn("survive a paired per-seed confidence interval", text)

    def test_an_unknown_attack_level_is_refused_before_anything_runs(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = CampaignConfig(output_dir=str(Path(tmp) / "r"), attack_levels=["no_such_attack"])
            with self.assertRaises(ValueError) as ctx:
                run_campaign(cfg, verbose=False)
        self.assertIn("no_such_attack", str(ctx.exception))

    def test_an_unknown_disturbance_level_is_refused(self):
        with self.assertRaises(ValueError):
            disturbance_profile("hurricane")

    def test_the_disturbance_profile_couples_channel_and_sender_noise(self):
        """A degraded channel and a degraded GNSS fix co-occur in the field, so they are
        one factor rather than two independent ones."""
        clean_channel, clean_cam = disturbance_profile("clean")
        bad_channel, bad_cam = disturbance_profile("degraded")
        self.assertLess(clean_channel.packet_loss, bad_channel.packet_loss)
        self.assertLess(clean_cam.gps_sigma_m, bad_cam.gps_sigma_m)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
