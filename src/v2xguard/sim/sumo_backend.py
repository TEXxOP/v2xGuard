"""SUMO/TraCI backend adapter.

This module deliberately imports ``traci`` lazily. The evaluation harness, detectors and
metrics never import it, so the whole week-1 study runs and is tested on a machine
without SUMO installed; installing SUMO swaps the twin in without touching any other
module.

Usage on a machine with SUMO (``SUMO_HOME`` set)::

    from v2xguard.sim.sumo_backend import SumoIntersectionSim, SumoConfig
    sim = SumoIntersectionSim(SumoConfig(sumocfg_path="configs/sumo/blind.sumocfg"))

The network file must place the junction at the origin and use the same corridor
half-width as :class:`~v2xguard.sim.kinematic.ScenarioConfig`, otherwise the off-road
plausibility check is calibrated against different geometry than it observes.
"""

from __future__ import annotations

import math
import os
from dataclasses import dataclass
from typing import Dict, Optional

from .backend import SimulatorBackend, StepResult, VehicleState, boxes_overlap
from .geometry import RoadNetwork, blind_intersection


class SumoUnavailableError(RuntimeError):
    """Raised when the SUMO backend is requested but TraCI cannot be imported."""


@dataclass
class SumoConfig:
    sumocfg_path: str
    scenario_id: str = "blind_intersection_sumo_v1"
    dt_s: float = 0.1
    max_time_s: float = 30.0
    ego_id: str = "ego_01"
    remote_id: str = "veh_07"
    binary: str = "sumo"  # or "sumo-gui"
    los_range_m: float = 12.0
    exit_distance_m: float = 40.0
    road_half_width_m: float = 3.2
    arm_length_m: float = 200.0
    conflict_half_size_m: float = 3.2
    step_length_override: bool = True


def traci_available() -> bool:
    """Check for TraCI without importing it into the caller's namespace."""
    try:
        import traci  # noqa: F401
    except Exception:
        return False
    return True


class SumoIntersectionSim(SimulatorBackend):
    """Adapter exposing a SUMO run through the shared backend contract."""

    def __init__(self, config: SumoConfig) -> None:
        self.config = config
        self.scenario_id = config.scenario_id
        self.dt_s = config.dt_s
        self.ego_id = config.ego_id
        self.remote_id = config.remote_id
        self.network: RoadNetwork = blind_intersection(
            half_width=config.road_half_width_m,
            arm_length=config.arm_length_m,
            conflict_half_size=config.conflict_half_size_m,
        )

        self._traci = self._import_traci()
        self._time_ms = 0
        self._states: Dict[str, VehicleState] = {}
        self._collision = False
        self._done = False
        self._started = False

    @staticmethod
    def _import_traci():
        try:
            import traci  # type: ignore
        except Exception as exc:  # pragma: no cover - environment dependent
            raise SumoUnavailableError(
                "TraCI is not importable. Install Eclipse SUMO and set SUMO_HOME, or use "
                "KinematicIntersectionSim (backend='kinematic') instead."
            ) from exc
        return traci

    # ------------------------------------------------------------------- lifecycle
    def reset(self) -> StepResult:
        if self._started:
            self.close()
        cmd = [self.config.binary, "-c", self.config.sumocfg_path, "--no-step-log", "true"]
        if self.config.step_length_override:
            cmd += ["--step-length", str(self.config.dt_s)]
        if not os.path.exists(self.config.sumocfg_path):  # pragma: no cover
            raise FileNotFoundError(f"sumocfg not found: {self.config.sumocfg_path}")

        self._traci.start(cmd)
        self._started = True
        self._time_ms = 0
        self._collision = False
        self._done = False
        self._states = self._read_states()
        return StepResult(0, dict(self._states), False, False)

    def _read_states(self) -> Dict[str, VehicleState]:
        """Translate SUMO's conventions into :class:`VehicleState`.

        Two conversions matter: SUMO reports the position of the vehicle *front bumper*,
        and its angle is compass-style (0 = north, clockwise) whereas this package uses
        mathematical headings (0 = +x, counter-clockwise).
        """
        traci = self._traci
        states: Dict[str, VehicleState] = {}
        for vid in traci.vehicle.getIDList():
            angle_compass = traci.vehicle.getAngle(vid)
            heading_deg = (90.0 - angle_compass) % 360.0
            length = traci.vehicle.getLength(vid)
            width = traci.vehicle.getWidth(vid)
            fx, fy = traci.vehicle.getPosition(vid)
            rad = math.radians(heading_deg)
            # Shift from front bumper to geometric centre.
            cx = fx - 0.5 * length * math.cos(rad)
            cy = fy - 0.5 * length * math.sin(rad)
            states[vid] = VehicleState(
                vehicle_id=vid,
                x_m=cx,
                y_m=cy,
                speed_mps=traci.vehicle.getSpeed(vid),
                accel_mps2=traci.vehicle.getAcceleration(vid),
                heading_deg=heading_deg,
                length_m=length,
                width_m=width,
            )
        return states

    def step(self, ego_accel_cmd: Optional[float] = None) -> StepResult:
        if self._done:
            return StepResult(self._time_ms, dict(self._states), self._collision, True)

        traci = self._traci
        if ego_accel_cmd is not None and self.ego_id in self._states:
            current = self._states[self.ego_id].speed_mps
            target = max(0.0, current + float(ego_accel_cmd) * self.dt_s)
            # slowDown reaches the target within one step, which reproduces the
            # kinematic backend's semantics of "apply this acceleration now".
            traci.vehicle.slowDown(self.ego_id, target, self.dt_s)

        traci.simulationStep()
        self._time_ms = int(round(traci.simulation.getTime() * 1000))
        self._states = self._read_states()

        sumo_collisions = traci.simulation.getCollidingVehiclesNumber() > 0
        pair_overlap = (
            self.ego_id in self._states
            and self.remote_id in self._states
            and boxes_overlap(self._states[self.ego_id], self._states[self.remote_id])
        )
        self._collision = self._collision or sumo_collisions or pair_overlap
        self._done = (
            self._collision
            or self._time_ms >= self.config.max_time_s * 1000
            or traci.simulation.getMinExpectedNumber() <= 0
        )
        return StepResult(self._time_ms, dict(self._states), self._collision, self._done)

    def has_line_of_sight(self) -> bool:
        ego = self._states.get(self.ego_id)
        remote = self._states.get(self.remote_id)
        if ego is None or remote is None:
            return False
        if self.network.in_conflict_area(
            ego.x_m, ego.y_m
        ) or self.network.in_conflict_area(remote.x_m, remote.y_m):
            return True
        r = self.config.los_range_m
        return abs(ego.y_m) <= r and abs(remote.x_m) <= r

    def close(self) -> None:
        if self._started:
            try:
                self._traci.close()
            finally:
                self._started = False


__all__ = ["SumoIntersectionSim", "SumoConfig", "SumoUnavailableError", "traci_available"]
