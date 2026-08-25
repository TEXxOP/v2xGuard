"""The deterministic intersection twin.

The one property this scenario must have, or the whole study measures nothing: with no
intervention the two vehicles actually collide. If the geometry drifted so that they missed
each other, every detector would score a perfect safety record and the comparison would be
vacuous. That is the first test here.
"""

from __future__ import annotations

import unittest

from v2xguard.sim.backend import boxes_overlap
from v2xguard.sim.kinematic import KinematicIntersectionSim, OccupancyLog, ScenarioConfig


def _run_free(sim: KinematicIntersectionSim, accel_cmd=None):
    """Run to termination, optionally forcing a constant ego command."""
    while not sim.trace[-1].done:
        sim.step(accel_cmd)
    return sim.trace


class TestScenarioConfig(unittest.TestCase):
    def test_defaults_validate(self):
        ScenarioConfig().validate()

    def test_rejects_vehicles_starting_inside_the_conflict_area(self):
        with self.assertRaises(ValueError):
            ScenarioConfig(ego_start_y_m=0.0).validate()
        with self.assertRaises(ValueError):
            ScenarioConfig(remote_start_x_m=5.0).validate()

    def test_rejects_incoherent_dynamics(self):
        with self.assertRaises(ValueError):
            ScenarioConfig(dt_s=0.0).validate()
        with self.assertRaises(ValueError):
            ScenarioConfig(decel_max_mps2=1.0).validate()
        with self.assertRaises(ValueError):
            ScenarioConfig(accel_max_mps2=-1.0).validate()
        with self.assertRaises(ValueError):
            ScenarioConfig(corner_sight_m=0.0).validate()


class TestKinematicSim(unittest.TestCase):
    def setUp(self) -> None:
        self.sim = KinematicIntersectionSim()

    def test_the_uncontrolled_scenario_really_does_collide(self):
        """Without this the study has no collision to avoid and no safety signal to measure."""
        trace = _run_free(KinematicIntersectionSim())
        self.assertTrue(trace[-1].collision)

    def test_reset_returns_the_documented_starting_layout(self):
        first = self.sim.reset()
        ego = first.state("ego_01")
        remote = first.state("veh_07")
        self.assertEqual(first.time_ms, 0)
        self.assertEqual((ego.x_m, ego.y_m), (0.0, -100.0))
        self.assertEqual(ego.heading_deg, 90.0)
        self.assertEqual((remote.x_m, remote.y_m), (-95.0, 0.0))
        self.assertEqual(remote.heading_deg, 0.0)
        self.assertFalse(first.collision)
        self.assertFalse(first.done)

    def test_time_advances_by_the_configured_step(self):
        self.sim.step()
        self.assertEqual(self.sim.time_ms, 100)
        self.sim.step()
        self.assertEqual(self.sim.time_ms, 200)

    def test_identical_configs_produce_identical_traces(self):
        a = [(s.time_ms, s.state("ego_01").y_m) for s in _run_free(KinematicIntersectionSim())]
        b = [(s.time_ms, s.state("ego_01").y_m) for s in _run_free(KinematicIntersectionSim())]
        self.assertEqual(a, b)

    def test_a_braked_ego_stops_and_stays_stopped(self):
        for _ in range(200):
            self.sim.step(-6.0)
            if self.sim.trace[-1].done:
                break
        ego = self.sim.states["ego_01"]
        self.assertEqual(ego.speed_mps, 0.0)
        self.assertLess(ego.y_m, 0.0)

    def test_speed_never_goes_negative(self):
        for _ in range(100):
            self.sim.step(-6.0)
        self.assertGreaterEqual(self.sim.states["ego_01"].speed_mps, 0.0)

    def test_braking_does_not_overshoot_the_stopping_point(self):
        """Trapezoidal integration: Euler would overshoot by up to v*dt and bias min-TTC."""
        sim = KinematicIntersectionSim(ScenarioConfig(ego_start_y_m=-100.0))
        sim.step(-6.0)
        travelled = sim.states["ego_01"].y_m - (-100.0)
        # Euler would give 13.9 * 0.1 = 1.39 m; the true trapezoidal figure is smaller.
        self.assertLess(travelled, 1.39)
        self.assertGreater(travelled, 0.0)

    def test_commands_are_clamped_to_the_physical_envelope(self):
        self.sim.step(-1000.0)
        self.assertGreaterEqual(self.sim.states["ego_01"].accel_mps2, -6.0)
        self.sim.reset()
        self.sim.step(1000.0)
        self.assertLessEqual(self.sim.states["ego_01"].accel_mps2, 2.5)

    def test_the_remote_vehicle_never_yields(self):
        """It cannot see the ego, so it has no reason to; the ego must resolve the conflict."""
        for _ in range(30):
            self.sim.step(-6.0)
        remote = self.sim.states["veh_07"]
        self.assertGreater(remote.speed_mps, 13.0)

    def test_stepping_after_termination_is_a_no_op(self):
        trace = _run_free(self.sim)
        final = trace[-1]
        again = self.sim.step()
        self.assertIs(again, final)
        self.assertEqual(len(self.sim.trace), len(trace))

    def test_the_run_terminates_at_the_time_limit_when_the_ego_never_moves(self):
        sim = KinematicIntersectionSim(ScenarioConfig(max_time_s=5.0))
        _run_free(sim, accel_cmd=-6.0)
        self.assertAlmostEqual(sim.time_ms / 1000.0, 5.0, places=6)
        self.assertTrue(sim.trace[-1].done)
        self.assertFalse(sim.trace[-1].collision)

    def test_a_collision_terminates_the_run_immediately(self):
        trace = _run_free(KinematicIntersectionSim())
        self.assertTrue(trace[-1].collision)
        self.assertTrue(trace[-1].done)
        self.assertFalse(any(s.done for s in trace[:-1]))

    def test_the_trace_is_contiguous_and_ordered(self):
        trace = _run_free(self.sim)
        times = [s.time_ms for s in trace]
        self.assertEqual(times, sorted(times))
        self.assertEqual(times[0], 0)
        self.assertTrue(all(b - a == 100 for a, b in zip(times, times[1:])))

    def test_states_are_snapshots_not_live_references(self):
        before = self.sim.states
        self.sim.step()
        self.assertNotEqual(before["ego_01"].y_m, self.sim.states["ego_01"].y_m)

    def test_close_is_safe_to_call(self):
        self.assertIsNone(self.sim.close())


class TestPerception(unittest.TestCase):
    def test_vehicles_are_mutually_invisible_far_from_the_junction(self):
        sim = KinematicIntersectionSim()
        self.assertFalse(sim.has_line_of_sight())

    def test_line_of_sight_opens_close_to_the_junction(self):
        sim = KinematicIntersectionSim(
            ScenarioConfig(ego_start_y_m=-10.0, remote_start_x_m=-10.0)
        )
        self.assertTrue(sim.has_line_of_sight())

    def test_a_vehicle_inside_the_junction_is_always_visible(self):
        sim = KinematicIntersectionSim()
        while not sim.network.in_conflict_area(
            sim.states["veh_07"].x_m, sim.states["veh_07"].y_m
        ):
            sim.step(-6.0)  # hold the ego far back, so only the remote reaches the area
        self.assertTrue(sim.has_line_of_sight())

    def test_the_corner_gives_a_longer_view_along_the_crossing_road(self):
        """Which is why creeping forward is the standard behaviour at a blind intersection."""
        near_corner = KinematicIntersectionSim(
            ScenarioConfig(ego_start_y_m=-7.0, remote_start_x_m=-40.0)
        )
        further_back = KinematicIntersectionSim(
            ScenarioConfig(ego_start_y_m=-30.0, remote_start_x_m=-40.0)
        )
        self.assertTrue(near_corner.has_line_of_sight())
        self.assertFalse(further_back.has_line_of_sight())

    def test_observing_the_area_depends_only_on_the_egos_own_position(self):
        """Regression: without this the ego could never verify an empty junction.

        A detector that rejected every message then left it stopped at the line for the
        whole run -- a sight-model artefact that would have been reported as an
        attack-induced denial of service.
        """
        at_corner = KinematicIntersectionSim(ScenarioConfig(ego_start_y_m=-7.0))
        far_back = KinematicIntersectionSim(ScenarioConfig(ego_start_y_m=-50.0))
        self.assertTrue(at_corner.observes_conflict_area())
        self.assertFalse(far_back.observes_conflict_area())


class TestOccupancyLog(unittest.TestCase):
    def test_entry_is_recorded_once_and_exit_when_the_vehicle_leaves(self):
        log = OccupancyLog()
        log.update("a", inside=False, t_s=0.0)
        log.update("a", inside=True, t_s=1.0)
        log.update("a", inside=True, t_s=1.1)
        log.update("a", inside=False, t_s=1.5)
        self.assertEqual(log.entered_s["a"], 1.0)
        self.assertEqual(log.exited_s["a"], 1.5)

    def test_re_entry_does_not_rewrite_the_first_crossing(self):
        """Regression: a re-entry used to wipe the exit time, which PET reads as zero.

        A missing exit time means "still inside when the other vehicle arrived", i.e. the
        most severe conflict reading available -- so a vehicle that had crossed cleanly and
        then touched the area again would be reported as the worst case.
        """
        log = OccupancyLog()
        log.update("a", inside=True, t_s=1.0)
        log.update("a", inside=False, t_s=2.0)
        log.update("a", inside=True, t_s=5.0)
        log.update("a", inside=False, t_s=6.0)
        self.assertEqual(log.entered_s["a"], 1.0)
        self.assertEqual(log.exited_s["a"], 2.0)

    def test_a_vehicle_that_never_enters_has_no_times(self):
        log = OccupancyLog()
        log.update("a", inside=False, t_s=3.0)
        self.assertNotIn("a", log.entered_s)

    def test_a_vehicle_still_inside_has_no_exit_time(self):
        log = OccupancyLog()
        log.update("a", inside=True, t_s=1.0)
        self.assertEqual(log.entered_s["a"], 1.0)
        self.assertIsNone(log.exited_s["a"])

    def test_the_uncontrolled_run_records_both_vehicles_entering(self):
        sim = KinematicIntersectionSim()
        _run_free(sim)
        self.assertIsNotNone(sim.occupancy.entered_s.get("veh_07"))


class TestCollisionGeometry(unittest.TestCase):
    def test_axis_aligned_footprints_match_the_documented_half_extents(self):
        sim = KinematicIntersectionSim()
        ego_hx, ego_hy = sim.states["ego_01"].half_extents()
        rem_hx, rem_hy = sim.states["veh_07"].half_extents()
        self.assertAlmostEqual(ego_hx, 0.9)
        self.assertAlmostEqual(ego_hy, 2.25)
        self.assertAlmostEqual(rem_hx, 2.25)
        self.assertAlmostEqual(rem_hy, 0.9)

    def test_overlap_requires_both_axes(self):
        sim = KinematicIntersectionSim()
        ego = sim.states["ego_01"]
        remote = sim.states["veh_07"]
        touching = remote.moved(x_m=ego.x_m + 3.0, y_m=ego.y_m)
        clear_in_x = remote.moved(x_m=ego.x_m + 4.0, y_m=ego.y_m)
        clear_in_y = remote.moved(x_m=ego.x_m + 3.0, y_m=ego.y_m + 4.0)
        self.assertTrue(boxes_overlap(ego, touching))
        self.assertFalse(boxes_overlap(ego, clear_in_x))
        self.assertFalse(boxes_overlap(ego, clear_in_y))


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
