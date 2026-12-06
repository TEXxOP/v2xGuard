"""Short-horizon, constant-velocity conflict estimates for the SUMO demo.

This is an illustrative model, not a calibrated collision probability or driving system.
Coordinates are metres in the SUMO plane; headings are SUMO compass degrees.
"""
from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class MovingObject:
    id: str
    x: float
    y: float
    speed: float
    heading: float
    length: float
    width: float

    def velocity(self) -> tuple[float, float]:
        angle = math.radians(self.heading)
        return self.speed * math.sin(angle), self.speed * math.cos(angle)

    def extents(self) -> tuple[float, float]:
        angle = math.radians(self.heading)
        sin_a, cos_a = abs(math.sin(angle)), abs(math.cos(angle))
        return ((self.length * sin_a + self.width * cos_a) / 2,
                (self.length * cos_a + self.width * sin_a) / 2)


def conflict(a: MovingObject, b: MovingObject, horizon: float = 8.0,
             margin: float = 0.35) -> dict | None:
    """Find first overlap of projected axis-aligned bounding boxes.

    Their fixed headings, sizes, and velocities are held constant. These boxes are
    conservative for turning/non-cardinal vehicles and do not anticipate braking.
    """
    av = a.velocity()
    bv = b.velocity()
    ae = a.extents()
    be = b.extents()
    positions = (b.x - a.x, b.y - a.y)
    velocities = (bv[0] - av[0], bv[1] - av[1])
    enter, leave = 0.0, horizon
    for position, velocity, a_extent, b_extent in zip(positions, velocities, ae, be):
        radius = a_extent + b_extent + margin
        if abs(velocity) < 1e-8:
            if abs(position) > radius:
                return None
            continue
        lo, hi = sorted(((-radius - position) / velocity,
                         (radius - position) / velocity))
        enter = max(enter, lo)
        leave = min(leave, hi)
        if enter > leave:
            return None
    if enter > horizon or leave < 0:
        return None
    ax, ay = a.x + av[0] * enter, a.y + av[1] * enter
    bx, by = b.x + bv[0] * enter, b.y + bv[1] * enter
    return {
        "a": a.id,
        "b": b.id,
        "time_s": round(enter, 2),
        "point": [round((ax + bx) / 2, 2), round((ay + by) / 2, 2)],
    }


def network_conflicts(vehicles: list[MovingObject], horizon: float = 8.0) -> list[dict]:
    results = []
    for i, vehicle in enumerate(vehicles):
        for other in vehicles[i + 1:]:
            predicted = conflict(vehicle, other, horizon=horizon)
            if predicted is not None:
                results.append(predicted)
    return sorted(results, key=lambda item: item["time_s"])
