"""Road geometry for the blind-intersection scenario.

Provides the drivable region R and the distance d(z, R) used by the kinematic
plausibility detector, equation (2) of the synopsis.

The network is two perpendicular straight roads meeting at the origin. Keeping the
geometry analytic (rather than reading a SUMO ``.net.xml``) means the off-road distance
is exact and unit-testable; the SUMO backend maps its lane shapes onto the same
interface so detectors are unchanged when the twin is swapped.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Sequence, Tuple


@dataclass(frozen=True)
class Corridor:
    """An axis-aligned rectangular road corridor.

    ``axis='x'`` means traffic runs along x, so the corridor spans ``extent`` in x and
    ``half_width`` either side of ``offset`` in y.
    """

    axis: str
    offset: float
    half_width: float
    extent: Tuple[float, float]
    name: str = ""

    def __post_init__(self) -> None:
        if self.axis not in ("x", "y"):
            raise ValueError(f"axis must be 'x' or 'y', got {self.axis!r}")
        if self.half_width <= 0:
            raise ValueError("half_width must be positive")
        if self.extent[0] >= self.extent[1]:
            raise ValueError(f"extent must be increasing, got {self.extent}")

    def distance(self, x: float, y: float) -> float:
        """Euclidean distance from (x, y) to this corridor; 0.0 when inside."""
        if self.axis == "x":
            along, across = x, y
        else:
            along, across = y, x

        lo, hi = self.extent
        d_along = max(lo - along, 0.0, along - hi)
        d_across = max(abs(across - self.offset) - self.half_width, 0.0)
        return math.hypot(d_along, d_across)

    def contains(self, x: float, y: float) -> bool:
        return self.distance(x, y) == 0.0


class RoadNetwork:
    """Union of corridors forming the drivable region R."""

    def __init__(self, corridors: Sequence[Corridor], conflict_half_size: float) -> None:
        if not corridors:
            raise ValueError("a road network needs at least one corridor")
        if conflict_half_size <= 0:
            raise ValueError("conflict_half_size must be positive")
        self.corridors: Tuple[Corridor, ...] = tuple(corridors)
        self.conflict_half_size = float(conflict_half_size)

    def distance_to_road(self, x: float, y: float) -> float:
        """d(z, R): distance to the nearest drivable corridor, 0.0 if on-road."""
        return min(c.distance(x, y) for c in self.corridors)

    def is_on_road(self, x: float, y: float, tolerance: float = 0.0) -> bool:
        return self.distance_to_road(x, y) <= tolerance

    def in_conflict_area(self, x: float, y: float) -> bool:
        """True when the point lies inside the shared intersection square."""
        h = self.conflict_half_size
        return abs(x) <= h and abs(y) <= h

    def distance_to_conflict_area(self, x: float, y: float, heading_deg: float) -> float:
        """Signed along-path distance from (x, y) to the conflict-area entry edge.

        Positive means the conflict area is still ahead, negative means the vehicle has
        already entered or passed it. Uses the dominant heading axis, which is exact for
        this orthogonal network and avoids inventing a curvilinear coordinate system.
        """
        h = self.conflict_half_size
        rad = math.radians(heading_deg % 360.0)
        cos_h, sin_h = math.cos(rad), math.sin(rad)

        if abs(cos_h) >= abs(sin_h):  # travelling predominantly along x
            return (-h - x) if cos_h >= 0 else (x - h)
        return (-h - y) if sin_h >= 0 else (y - h)


def blind_intersection(
    half_width: float = 3.2,
    arm_length: float = 200.0,
    conflict_half_size: float = 3.2,
) -> RoadNetwork:
    """The scenario network: one E-W corridor and one N-S corridor crossing at origin.

    Sight lines are occluded by buildings in the four quadrants, which is what makes the
    intersection "blind" and forces the ego vehicle to rely on V2X rather than on its own
    line-of-sight perception. Occlusion itself is modelled in the simulator, not here.
    """
    return RoadNetwork(
        corridors=(
            Corridor("x", 0.0, half_width, (-arm_length, arm_length), name="EW"),
            Corridor("y", 0.0, half_width, (-arm_length, arm_length), name="NS"),
        ),
        conflict_half_size=conflict_half_size,
    )


__all__ = ["Corridor", "RoadNetwork", "blind_intersection"]
