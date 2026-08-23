"""Surrogate safety measures: TTC, PET and DRAC.

These are surrogate indicators of conflict severity, not proof of real-world crash risk
(Gettman et al., 2008). They are reported alongside classification metrics precisely
because the two can disagree.

TTC follows equation (4), ``TTC = d / dv`` for ``dv > 0``, generalised to a crossing
conflict: ``d`` is the *gap* between the two footprints and ``dv`` is the rate at which
that gap closes. Using centre-to-centre distance instead would report a collision as
having positive time-to-collision, since the centres never coincide.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional

from ..sim.backend import VehicleState, boxes_overlap

INF = float("inf")


def gap_between(a: VehicleState, b: VehicleState) -> float:
    """Shortest distance between two axis-aligned footprints; 0.0 when overlapping."""
    ahx, ahy = a.half_extents()
    bhx, bhy = b.half_extents()
    dx = max(abs(a.x_m - b.x_m) - (ahx + bhx), 0.0)
    dy = max(abs(a.y_m - b.y_m) - (ahy + bhy), 0.0)
    return math.hypot(dx, dy)


def closing_speed(a: VehicleState, b: VehicleState) -> float:
    """Rate of decrease of centre separation. Positive means the pair is converging."""
    rx, ry = b.x_m - a.x_m, b.y_m - a.y_m
    norm = math.hypot(rx, ry)
    if norm == 0.0:
        return 0.0
    avx, avy = a.velocity_vector()
    bvx, bvy = b.velocity_vector()
    rvx, rvy = bvx - avx, bvy - avy
    # Projection of relative velocity onto the separation direction, sign-flipped so that
    # convergence is positive.
    return -((rx * rvx + ry * rvy) / norm)


def time_to_collision(a: VehicleState, b: VehicleState) -> float:
    """TTC in seconds; ``inf`` when the pair is not closing (TTC is then undefined)."""
    dv = closing_speed(a, b)
    if dv <= 0.0:
        return INF
    d = gap_between(a, b)
    if d == 0.0:
        return 0.0
    return d / dv


def on_collision_course(
    a: VehicleState,
    b: VehicleState,
    horizon_s: float,
    step_s: float = 0.1,
) -> bool:
    """True when constant-velocity extrapolation overlaps the footprints within the horizon.

    TTC on its own is a poor test of imminence for a crossing conflict: the gap between two
    vehicles approaching an intersection closes even when they will pass each other
    comfortably, so ``TTC <= t_brake`` is satisfied on almost every approach, safe or not.
    Extrapolating both vehicles and checking for an actual overlap asks the question that
    was meant instead -- are these two on a collision course? -- and keeps the missed-warning
    metric from firing on runs that were never in danger.

    Constant velocity, not constant acceleration: the point is to characterise the conflict
    the vehicles are currently in, not to credit a driver for braking they have not yet done.
    """
    if horizon_s <= 0 or step_s <= 0:
        return False
    avx, avy = a.velocity_vector()
    bvx, bvy = b.velocity_vector()
    n_steps = int(math.ceil(horizon_s / step_s))
    for i in range(n_steps + 1):
        t = min(i * step_s, horizon_s)
        future_a = a.moved(x_m=a.x_m + avx * t, y_m=a.y_m + avy * t)
        future_b = b.moved(x_m=b.x_m + bvx * t, y_m=b.y_m + bvy * t)
        if boxes_overlap(future_a, future_b):
            return True
    return False


def drac(a: VehicleState, b: VehicleState) -> float:
    """Deceleration rate to avoid a crash, ``dv^2 / (2 d)``; 0.0 when not closing."""
    dv = closing_speed(a, b)
    if dv <= 0.0:
        return 0.0
    d = gap_between(a, b)
    if d <= 0.0:
        return INF
    return (dv * dv) / (2.0 * d)


@dataclass
class PetResult:
    """Post-encroachment time between two road users sharing a conflict area."""

    pet_s: Optional[float]
    first_vehicle: Optional[str]
    second_vehicle: Optional[str]
    both_entered: bool
    simultaneous: bool = False

    def as_dict(self) -> dict:
        return {
            "pet_s": self.pet_s,
            "pet_first_vehicle": self.first_vehicle,
            "pet_second_vehicle": self.second_vehicle,
            "pet_both_entered": self.both_entered,
            "pet_simultaneous": self.simultaneous,
        }


def post_encroachment_time(
    entered_s: dict[str, Optional[float]],
    exited_s: dict[str, Optional[float]],
) -> PetResult:
    """PET = entry time of the second user minus exit time of the first.

    Returns ``pet_s=None`` when fewer than two users entered the conflict area: there was
    no encroachment to measure, which is different from a large, safe PET and must not be
    silently averaged in as one.
    """
    entrants = {vid: t for vid, t in entered_s.items() if t is not None}
    if len(entrants) < 2:
        return PetResult(None, None, None, both_entered=False)

    ordered = sorted(entrants.items(), key=lambda kv: kv[1])
    first_id, first_entry = ordered[0]
    second_id, second_entry = ordered[1]

    first_exit = exited_s.get(first_id)
    if first_exit is None:
        # The first user never cleared the area before the second arrived: the two were
        # inside together, i.e. PET has collapsed to zero.
        return PetResult(0.0, first_id, second_id, both_entered=True, simultaneous=True)

    pet = second_entry - first_exit
    return PetResult(
        max(0.0, pet), first_id, second_id, both_entered=True, simultaneous=pet <= 0.0
    )


__all__ = [
    "gap_between",
    "closing_speed",
    "time_to_collision",
    "on_collision_course",
    "drac",
    "post_encroachment_time",
    "PetResult",
    "INF",
]
