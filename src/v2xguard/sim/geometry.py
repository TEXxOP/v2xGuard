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
