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

