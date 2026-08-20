"""Dependency-free deterministic blind-intersection twin.

Scenario layout (metres, origin at the junction centre)::

                       |  N
                       |  ^
            EW road    |  |  NS road
     veh_07 -->  ------+-----------  y = 0
       (east)          |  |
                       |  ego_01 (north-bound, starts at y < 0)

Buildings occupy the four quadrants, so neither driver can see the other until both are
within ``los_range_m`` of the junction. Timings are chosen so that, with no intervention,
the two footprints overlap inside the conflict area: the scenario has a real collision to
avoid, which is what gives the surrogate safety metrics something to measure.

Both vehicles follow their true physics regardless of any attack. Attacks falsify only
what is *reported* about ``remote_id``, never what it actually does -- that asymmetry is
the whole point of the study.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .backend import SimulatorBackend, StepResult, VehicleState, boxes_overlap
from .geometry import RoadNetwork, blind_intersection


@dataclass
class ScenarioConfig:
    """Frozen-before-execution scenario parameters."""

    scenario_id: str = "blind_intersection_v1"
    dt_s: float = 0.1
    max_time_s: float = 30.0

    ego_id: str = "ego_01"
    remote_id: str = "veh_07"

    ego_start_y_m: float = -100.0
    ego_target_speed_mps: float = 13.9  # 50 km/h
    remote_start_x_m: float = -95.0
    remote_target_speed_mps: float = 13.9

    vehicle_length_m: float = 4.5
    vehicle_width_m: float = 1.8

    accel_cruise_mps2: float = 1.5
    accel_max_mps2: float = 2.5
    decel_max_mps2: float = -6.0

    los_range_m: float = 12.0
    exit_distance_m: float = 40.0

    #: Occlusion is worst far back from the junction and clears as a vehicle reaches the
    #: corner, which is why creeping forward is the standard behaviour at a blind
    #: intersection. Within ``corner_sight_m`` of the conflict area the ego can see along
    #: the crossing road out to ``corner_sight_range_m``.
    corner_sight_m: float = 8.0
    corner_sight_range_m: float = 45.0

    road_half_width_m: float = 3.2
    arm_length_m: float = 200.0
    conflict_half_size_m: float = 3.2

    def network(self) -> RoadNetwork:
        return blind_intersection(
            half_width=self.road_half_width_m,
            arm_length=self.arm_length_m,
            conflict_half_size=self.conflict_half_size_m,
        )

    def validate(self) -> "ScenarioConfig":
        if self.dt_s <= 0:
            raise ValueError("dt_s must be positive")
        if self.ego_start_y_m >= -self.conflict_half_size_m:
            raise ValueError("ego must start before the conflict area")
        if self.remote_start_x_m >= -self.conflict_half_size_m:
            raise ValueError("remote vehicle must start before the conflict area")
        if self.decel_max_mps2 >= 0:
            raise ValueError("decel_max_mps2 must be negative")
        if self.accel_max_mps2 <= 0:
            raise ValueError("accel_max_mps2 must be positive")
        if self.corner_sight_m <= 0 or self.corner_sight_range_m <= 0:
            raise ValueError("corner sight distances must be positive")
        return self


@dataclass
class OccupancyLog:
    """Entry/exit times of the conflict area, per vehicle, for PET computation.

    The *first* crossing is the one PET is defined on, so once a vehicle has entered and
    left, its times are frozen. Without that guard a re-entry wiped the recorded exit time,
    and ``post_encroachment_time`` reads a missing exit as "never cleared before the second
    vehicle arrived" -- i.e. PET 0.0, the most severe conflict reading available, for a
    vehicle that had in fact crossed cleanly. Point-mass motion in this scenario is
    monotonic so no re-entry occurs today, but a footprint-based occupancy test or any
    creep-and-yield manoeuvre would reach it.
    """

    entered_s: Dict[str, Optional[float]] = field(default_factory=dict)
    exited_s: Dict[str, Optional[float]] = field(default_factory=dict)

    def update(self, vehicle_id: str, inside: bool, t_s: float) -> None:
        if vehicle_id in self._done:
            return
        if inside:
            self.entered_s.setdefault(vehicle_id, t_s)
            # No exit time while the vehicle is still in the area. A vehicle that stops
            # inside therefore keeps ``None``, which PET correctly reads as an unresolved
            # shared occupancy rather than as a large, safe gap.
            self.exited_s[vehicle_id] = None
        elif self.entered_s.get(vehicle_id) is not None:
            self.exited_s[vehicle_id] = t_s
            self._done.add(vehicle_id)

    _done: set = field(default_factory=set)


class KinematicIntersectionSim(SimulatorBackend):
    """Deterministic point-mass twin of the blind intersection."""

    def __init__(self, config: Optional[ScenarioConfig] = None) -> None:
        self.config = (config or ScenarioConfig()).validate()
        self.network = self.config.network()
        self.scenario_id = self.config.scenario_id
        self.dt_s = self.config.dt_s
        self.ego_id = self.config.ego_id
        self.remote_id = self.config.remote_id

        self._time_ms: int = 0
        self._states: Dict[str, VehicleState] = {}
        self._collision = False
        self._done = False
        self.occupancy = OccupancyLog()
        self.trace: List[StepResult] = []
        self.reset()

    # ------------------------------------------------------------------ construction
    def _initial_states(self) -> Dict[str, VehicleState]:
        c = self.config
        ego = VehicleState(
            vehicle_id=c.ego_id,
            x_m=0.0,
            y_m=c.ego_start_y_m,
            speed_mps=c.ego_target_speed_mps,
            accel_mps2=0.0,
            heading_deg=90.0,  # north-bound
            length_m=c.vehicle_length_m,
            width_m=c.vehicle_width_m,
        )
        remote = VehicleState(
            vehicle_id=c.remote_id,
            x_m=c.remote_start_x_m,
            y_m=0.0,
            speed_mps=c.remote_target_speed_mps,
            accel_mps2=0.0,
            heading_deg=0.0,  # east-bound
            length_m=c.vehicle_length_m,
            width_m=c.vehicle_width_m,
        )
        return {ego.vehicle_id: ego, remote.vehicle_id: remote}

    def reset(self) -> StepResult:
        self._time_ms = 0
        self._states = self._initial_states()
        self._collision = False
        self._done = False
        self.occupancy = OccupancyLog()
        result = StepResult(
            time_ms=0, states=dict(self._states), collision=False, done=False
        )
        self.trace = [result]
        self._record_occupancy(0.0)
        return result

    # ------------------------------------------------------------------- integration
    def _advance(self, state: VehicleState, accel: float) -> VehicleState:
        """Trapezoidal integration with a non-negative speed floor.

        Trapezoidal rather than explicit Euler so that a braking vehicle stops at the
        correct place instead of overshooting by up to v*dt -- an artefact that would
        directly bias the minimum-TTC and collision metrics.
        """
        c = self.config
        dt = c.dt_s
        accel = max(c.decel_max_mps2, min(c.accel_max_mps2, accel))

        v0 = state.speed_mps
        v1 = v0 + accel * dt
        if v1 < 0.0:
            # Vehicle reaches standstill part-way through the step.
            t_stop = v0 / abs(accel) if accel != 0 else 0.0
            travel = 0.5 * v0 * t_stop
            v1 = 0.0
        else:
            travel = 0.5 * (v0 + v1) * dt

        rad = math.radians(state.heading_deg % 360.0)
        return state.moved(
            x_m=state.x_m + travel * math.cos(rad),
            y_m=state.y_m + travel * math.sin(rad),
            speed_mps=v1,
            accel_mps2=accel,
        )

    def _cruise_accel(self, state: VehicleState, target: float) -> float:
        """Free-flow controller: close the gap to target speed, comfort-limited."""
        c = self.config
        error = target - state.speed_mps
        return max(-c.accel_cruise_mps2, min(c.accel_cruise_mps2, error / c.dt_s))

    def step(self, ego_accel_cmd: Optional[float] = None) -> StepResult:
        if self._done:
            return self.trace[-1]

        c = self.config
        ego = self._states[c.ego_id]
        remote = self._states[c.remote_id]

        ego_accel = (
            self._cruise_accel(ego, c.ego_target_speed_mps)
            if ego_accel_cmd is None
            else float(ego_accel_cmd)
        )
        # The conflicting vehicle is an ordinary road user: it never yields, because the
        # blind intersection gives it no reason to expect the ego.
        remote_accel = self._cruise_accel(remote, c.remote_target_speed_mps)

        self._states = {
            c.ego_id: self._advance(ego, ego_accel),
            c.remote_id: self._advance(remote, remote_accel),
        }
        self._time_ms += int(round(c.dt_s * 1000))
        t_s = self._time_ms / 1000.0

        self._collision = self._collision or boxes_overlap(
            self._states[c.ego_id], self._states[c.remote_id]
        )
        self._record_occupancy(t_s)
        self._done = self._collision or self._termination_reached(t_s)

        result = StepResult(
            time_ms=self._time_ms,
            states=dict(self._states),
            collision=self._collision,
            done=self._done,
        )
        self.trace.append(result)
        return result

    def _record_occupancy(self, t_s: float) -> None:
        for vid, st in self._states.items():
            self.occupancy.update(
                vid, self.network.in_conflict_area(st.x_m, st.y_m), t_s
            )

    def _termination_reached(self, t_s: float) -> bool:
        c = self.config
        if t_s >= c.max_time_s:
            return True
        ego = self._states[c.ego_id]
        remote = self._states[c.remote_id]
        both_past = ego.y_m > c.exit_distance_m and remote.x_m > c.exit_distance_m
        # A permanently stopped ego would otherwise spin until max_time_s; that is fine
        # and is recorded as a (large) travel-time penalty rather than special-cased.
        return both_past

    # --------------------------------------------------------------------- perception
    def has_line_of_sight(self) -> bool:
        c = self.config
        ego = self._states[c.ego_id]
        remote = self._states[c.remote_id]
        if self.network.in_conflict_area(
            ego.x_m, ego.y_m
        ) or self.network.in_conflict_area(remote.x_m, remote.y_m):
            return True
        if abs(ego.y_m) <= c.los_range_m and abs(remote.x_m) <= c.los_range_m:
            return True
        # From the corner the ego can see some way along the crossing road.
        return (
            abs(ego.y_m) <= c.corner_sight_m
            and abs(remote.x_m) <= c.corner_sight_range_m
        )

    def observes_conflict_area(self) -> bool:
        """True when the ego's own sensors cover the junction and its approaches.

        This distinguishes *seeing an empty intersection* from *having no information*,
        which the safety policy needs in order to ever proceed. Without it, a detector that
        rejects every message leaves the ego stopped at the stop line for the remainder of
        the run -- an artefact of the sight model that would be reported as a denial-of-
        service caused by the attack.
        """
        return abs(self._states[self.config.ego_id].y_m) <= self.config.corner_sight_m

    @property
    def time_ms(self) -> int:
        return self._time_ms

    @property
    def states(self) -> Dict[str, VehicleState]:
        return dict(self._states)

    @property
    def collision(self) -> bool:
        return self._collision

    def close(self) -> None:
        """No external resources to release."""
        return None


__all__ = ["KinematicIntersectionSim", "ScenarioConfig", "OccupancyLog"]
