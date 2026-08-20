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

