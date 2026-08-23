"""Kinematic plausibility detector -- equation (2) of the synopsis.

    f_plaus(z_t) = 1[ v_t not in [0, v_max] or a_t not in [a_min, a_max]
                      or d(z_t, R) > eps_road ]

Speed and acceleration limits are scenario configuration, not universal constants, and
are treated as hard bounds. ``eps_road`` is the one calibrated parameter, because benign
GPS noise legitimately places reported positions slightly off the drivable region.

Note what this detector structurally cannot see: a longitudinal position offset keeps the
reported point on the road and within physical limits, so it produces a violation ratio of
exactly zero no matter how large the offset is. That blind spot is not a bug to be patched;
it is one half of the trade-off the study exists to measure.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict

from ..schemas import Decision, MessageEvent, ReasonCode
from ..sim.geometry import RoadNetwork
from .base import Detector


@dataclass
class PlausibilityConfig:
    """Configured physical limits and the calibrated off-road tolerance."""

    v_max_mps: float = 40.0  # ~144 km/h, an urban-arterial upper bound
    a_min_mps2: float = -9.0  # emergency braking on dry asphalt
    a_max_mps2: float = 4.0
    eps_road_m: float = 3.0  # calibrated on benign runs

    # Tolerances that convert a hard-limit violation into a ratio.
    speed_margin_mps: float = 1.0
    accel_margin_mps2: float = 1.0

    def validate(self) -> "PlausibilityConfig":
        if self.v_max_mps <= 0:
            raise ValueError("v_max_mps must be positive")
        if self.a_min_mps2 >= 0 or self.a_max_mps2 <= 0:
            raise ValueError("acceleration limits must bracket zero")
        if self.eps_road_m <= 0:
            raise ValueError("eps_road_m must be positive")
        if self.speed_margin_mps <= 0 or self.accel_margin_mps2 <= 0:
            raise ValueError("margins must be positive")
        return self


class PlausibilityDetector(Detector):
    """Stateless per-message physical consistency check."""

    detector_id = "plausibility"

    def __init__(self, network: RoadNetwork, config: PlausibilityConfig | None = None) -> None:
        super().__init__()
        self.network = network
        self.config = (config or PlausibilityConfig()).validate()

    def raw_components(self, event: MessageEvent) -> Dict[str, float]:
        c = self.config
        speed_excess = max(0.0, event.speed_mps - c.v_max_mps, -event.speed_mps)
        accel_excess = max(
            0.0, event.accel_mps2 - c.a_max_mps2, c.a_min_mps2 - event.accel_mps2
        )
        offroad_m = self.network.distance_to_road(event.x_m, event.y_m)
        return {
            "speed_excess_mps": speed_excess,
            "accel_excess_mps2": accel_excess,
            "offroad_m": offroad_m,
        }

    def evaluate(self, event: MessageEvent) -> Decision:
        c = self.config
        raw = self.raw_components(event)
        ratios = {
            "speed": raw["speed_excess_mps"] / c.speed_margin_mps,
            "accel": raw["accel_excess_mps2"] / c.accel_margin_mps2,
            "offroad": raw["offroad_m"] / c.eps_road_m,
        }
        return self._finalise(
            self.detector_id,
            ratios,
            {
                "speed": ReasonCode.SPEED_RANGE,
                "accel": ReasonCode.ACCEL_RANGE,
                "offroad": ReasonCode.OFF_ROAD,
            },
            {
                "v_max_mps": c.v_max_mps,
                "a_min_mps2": c.a_min_mps2,
                "a_max_mps2": c.a_max_mps2,
                "eps_road_m": c.eps_road_m,
            },
            raw,
        )


__all__ = ["PlausibilityDetector", "PlausibilityConfig"]
