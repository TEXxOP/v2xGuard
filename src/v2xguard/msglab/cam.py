"""CAM-like message generation from ground-truth vehicle state.

Implements the sender side of equation (1): the reported tuple
``[x, y, v, a, psi, t, s]`` plus provenance. Positioning error is applied here rather
than in the channel because it is a *sensor* property of the sender, and an attacker
manipulates the value it has already measured -- so noise precedes attack injection.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import numpy as np

from ..schemas import LABEL_BENIGN, MessageEvent
from ..sim.backend import VehicleState


@dataclass
class CamConfig:
    """Cooperative-awareness message generation settings."""

    rate_hz: float = 10.0  # ETSI CAM range is 1-10 Hz; 10 Hz is the safety-critical case
    gps_sigma_m: float = 0.0  # per-axis positioning standard deviation
    speed_sigma_mps: float = 0.0
    heading_sigma_deg: float = 0.0

    def period_ms(self) -> int:
        if self.rate_hz <= 0:
            raise ValueError("rate_hz must be positive")
        return int(round(1000.0 / self.rate_hz))

    def validate(self) -> "CamConfig":
        if self.gps_sigma_m < 0 or self.speed_sigma_mps < 0 or self.heading_sigma_deg < 0:
            raise ValueError("noise standard deviations must be non-negative")
        self.period_ms()
        return self


class CamGenerator:
    """Turns ground-truth states into noisy CAM payloads at a fixed rate."""

    def __init__(
        self,
        config: CamConfig,
        run_id: str,
        scenario_id: str,
        rng: Optional[np.random.Generator] = None,
    ) -> None:
        self.config = config.validate()
        self.run_id = run_id
        self.scenario_id = scenario_id
        self.rng = rng if rng is not None else np.random.default_rng(0)
        self._sequence_no = 0
        self._last_emit_ms: Optional[int] = None

    def due(self, time_ms: int) -> bool:
        """True when the sender should emit at this simulation time."""
        if self._last_emit_ms is None:
            return True
        return time_ms - self._last_emit_ms >= self.config.period_ms()

    def emit(
        self, state: VehicleState, time_ms: int, receiver_id: str
    ) -> MessageEvent:
        """Produce one benign CAM for ``state``; attacks are applied downstream."""
        c = self.config
        x = state.x_m
        y = state.y_m
        speed = state.speed_mps
        heading = state.heading_deg

        if c.gps_sigma_m > 0:
            x += float(self.rng.normal(0.0, c.gps_sigma_m))
            y += float(self.rng.normal(0.0, c.gps_sigma_m))
        if c.speed_sigma_mps > 0:
            # Reported speed cannot be negative even under noise.
            speed = max(0.0, speed + float(self.rng.normal(0.0, c.speed_sigma_mps)))
        if c.heading_sigma_deg > 0:
            heading = heading + float(self.rng.normal(0.0, c.heading_sigma_deg))

        self._last_emit_ms = time_ms
        self._sequence_no += 1

        return MessageEvent(
            run_id=self.run_id,
            scenario_id=self.scenario_id,
            sim_time_ms=int(time_ms),
            receive_time_ms=int(time_ms),  # channel overwrites this
            sender_id=state.vehicle_id,
            receiver_id=receiver_id,
            x_m=float(x),
            y_m=float(y),
            speed_mps=float(speed),
            accel_mps2=float(state.accel_mps2),
            heading_deg=float(heading % 360.0),
            sequence_no=int(self._sequence_no),
            label=LABEL_BENIGN,
        )


__all__ = ["CamConfig", "CamGenerator"]
