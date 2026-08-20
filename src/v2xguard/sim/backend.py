"""Simulator backend interface.

The safety pipeline is written against this interface only. Two implementations exist:

* :class:`~v2xguard.sim.kinematic.KinematicIntersectionSim` -- dependency-free,
  deterministic, and fully unit-testable.
* :class:`~v2xguard.sim.sumo_backend.SumoIntersectionSim` -- delegates to SUMO/TraCI.

Keeping the interface narrow is also a safety property that matters later: the
investigation agent added in week 2 is given access to the experiment API, never to a
backend, so it can never reach ``traci`` vehicle-control calls.
"""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from dataclasses import dataclass, replace
from typing import Dict, Optional

from .geometry import RoadNetwork


@dataclass(frozen=True)
class VehicleState:
    """Ground-truth state of one vehicle at one simulation step."""

    vehicle_id: str
    x_m: float
    y_m: float
    speed_mps: float
    accel_mps2: float
    heading_deg: float
    length_m: float = 4.5
    width_m: float = 1.8

    def half_extents(self) -> tuple[float, float]:
        """Axis-aligned half-extents (x, y).

        Exact for this orthogonal network: headings are axis-aligned, so the oriented
        bounding box coincides with the axis-aligned one. A curved network would need a
        proper OBB overlap test instead.
        """
        rad = math.radians(self.heading_deg % 360.0)
        cos_h, sin_h = abs(math.cos(rad)), abs(math.sin(rad))
        hx = 0.5 * (self.length_m * cos_h + self.width_m * sin_h)
        hy = 0.5 * (self.length_m * sin_h + self.width_m * cos_h)
        return hx, hy

    def velocity_vector(self) -> tuple[float, float]:
        rad = math.radians(self.heading_deg % 360.0)
        return self.speed_mps * math.cos(rad), self.speed_mps * math.sin(rad)

    def moved(self, **changes) -> "VehicleState":
        return replace(self, **changes)


def boxes_overlap(a: VehicleState, b: VehicleState, margin: float = 0.0) -> bool:
    """True when two vehicle footprints intersect (a simulated collision)."""
    ahx, ahy = a.half_extents()
    bhx, bhy = b.half_extents()
    return (
        abs(a.x_m - b.x_m) <= ahx + bhx + margin
        and abs(a.y_m - b.y_m) <= ahy + bhy + margin
    )


@dataclass
class StepResult:
    """Outcome of advancing the twin by one time step."""

    time_ms: int
    states: Dict[str, VehicleState]
    collision: bool
    done: bool

    def state(self, vehicle_id: str) -> VehicleState:
        return self.states[vehicle_id]


class SimulatorBackend(ABC):
    """Minimal contract a digital twin must satisfy."""

    #: Populated by concrete backends.
    network: RoadNetwork
    scenario_id: str
    dt_s: float
    ego_id: str
    remote_id: str

    @abstractmethod
    def reset(self) -> StepResult:
        """Return the twin to its initial state and report step 0."""

    @abstractmethod
    def step(self, ego_accel_cmd: Optional[float] = None) -> StepResult:
        """Advance one step.

        ``ego_accel_cmd`` is the deterministic safety policy's requested longitudinal
        acceleration in m/s^2. ``None`` means "no request", i.e. free-flow cruising.
        """

    @abstractmethod
    def close(self) -> None:
        """Release backend resources."""

    # -------------------------------------------------------------- shared utilities
    @abstractmethod
    def has_line_of_sight(self) -> bool:
        """True when the ego can see the conflicting vehicle without V2X.

        In a blind intersection this is false until both vehicles are very close to the
        junction, which is precisely why message integrity has safety consequences.
        """

    def observes_conflict_area(self) -> bool:
        """True when the ego's own sensors cover the junction and its approaches.

        Distinct from :meth:`has_line_of_sight`, which reports whether the *remote vehicle*
        is visible. Seeing an empty junction is positive evidence that it is clear, whereas
        seeing nothing from far back is merely an absence of evidence, and a policy that
        conflates the two can never justify proceeding. Backends that do not model
        occlusion geometry may leave this at the conservative default.
        """
        return False

    def __enter__(self) -> "SimulatorBackend":
        self.reset()
        return self

    def __exit__(self, *exc_info) -> None:
        self.close()


__all__ = [
    "VehicleState",
    "StepResult",
    "SimulatorBackend",
    "boxes_overlap",
]
