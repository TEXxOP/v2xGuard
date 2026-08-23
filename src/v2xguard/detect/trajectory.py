"""Trajectory-consistency and freshness detector -- equation (3) of the synopsis.

    p_hat_t = p_{t-1} + dt * v_{t-1} * [cos psi_{t-1}, sin psi_{t-1}]
    r_t      = || p_t - p_hat_t ||_2

flagged when ``r_t > tau_r``, or when freshness / sequence checks show a message is stale
or duplicated.

Division of labour with the plausibility detector, which is why the study needs both:

* A constant longitudinal position offset produces a large residual at *onset*, and keeps
  producing one for as long as the last trusted reference remains extrapolable. Once the
  attack outlives that prediction horizon the falsified trajectory becomes self-consistent
  and the residual collapses -- a real and well-known limit of purely local consistency
  checking, which is exactly why the offset's *direction* is a first-class factor here.
  Plausibility, meanwhile, sees nothing at all: the reported position stays on the road.
* A replayed frame is a time-shifted copy of a genuine trajectory, so its residual is
  small; it is caught by message age and by duplicate sequence numbers instead. Those
  checks need no reference, so they do not decay with attack duration.

Channel jitter reorders messages, so a sequence number below the maximum seen is only
suspicious beyond ``reorder_window``. An *exact* duplicate is different: each genuine CAM
carries a unique sequence number and packet loss removes messages rather than copying
them, so a repeat is treated as a hard violation.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, Tuple

from ..schemas import Decision, MessageEvent, ReasonCode
from .base import HARD_RATIO, REF_UNTRUSTED, Detector


@dataclass
class TrajectoryConfig:
    """Calibrated trajectory and freshness thresholds."""

    tau_r_m: float = 5.0  # residual tolerance, calibrated
    tau_age_ms: float = 200.0  # freshness tolerance, calibrated
    reorder_window: int = 3  # sequence numbers a benign reorder may skip back
    max_dt_ms: float = 2000.0  # beyond this, prediction is meaningless

    def validate(self) -> "TrajectoryConfig":
        if self.tau_r_m <= 0:
            raise ValueError("tau_r_m must be positive")
        if self.tau_age_ms <= 0:
            raise ValueError("tau_age_ms must be positive")
        if self.reorder_window < 0:
            raise ValueError("reorder_window must be non-negative")
        return self


class TrajectoryFreshnessDetector(Detector):
    """Constant-velocity residual plus freshness and sequence checks."""

    detector_id = "trajectory"

    def __init__(self, config: TrajectoryConfig | None = None) -> None:
        super().__init__()
        self.config = (config or TrajectoryConfig()).validate()

    # ------------------------------------------------------------------- components
    def raw_components(self, event: MessageEvent) -> Dict[str, float]:
        residual, status = self._residual(event)
        track = self.track(event.sender_id)
        duplicate = 1.0 if event.sequence_no in track.seen_seq else 0.0
        regression = float(max(0, track.max_seq - event.sequence_no))
        return {
            "residual_m": residual if residual is not None else 0.0,
            "has_reference": 0.0 if residual is None else 1.0,
            # Audit-only, never thresholded: records that this residual was measured
            # against history the receiver could not itself verify, so passing the check
            # is weaker evidence of innocence than it looks. This is the signal the later
            # evidence-seeking layer is meant to act on.
            "reference_untrusted": 1.0 if status == REF_UNTRUSTED else 0.0,
            "age_ms": float(event.age_ms),
            "duplicate_seq": duplicate,
            "seq_regression": regression,
        }

    def _residual(self, event: MessageEvent) -> Tuple[float | None, str]:
        """Constant-velocity residual, plus how trustworthy its reference was."""
        ref, status = self.reference_for(event, max_age_ms=self.config.max_dt_ms)
        if ref is None:
            return None, status

        dt_ms = event.sim_time_ms - ref.sim_time_ms
        if dt_ms <= 0:
            # Sender time did not advance: nothing to predict through. The duplicate and
            # freshness checks are the ones that speak to this case.
            return None, status

        dt_s = dt_ms / 1000.0
        rad = math.radians(ref.heading_deg % 360.0)
        px = ref.x_m + dt_s * ref.speed_mps * math.cos(rad)
        py = ref.y_m + dt_s * ref.speed_mps * math.sin(rad)
        return math.hypot(event.x_m - px, event.y_m - py), status

    # --------------------------------------------------------------------- detection
    def evaluate(self, event: MessageEvent) -> Decision:
        c = self.config
        raw = self.raw_components(event)

        ratios: Dict[str, float] = {}
        if raw["has_reference"] > 0.0:
            ratios["residual"] = raw["residual_m"] / c.tau_r_m
        ratios["age"] = raw["age_ms"] / c.tau_age_ms
        ratios["duplicate"] = HARD_RATIO if raw["duplicate_seq"] > 0 else 0.0
        ratios["regress"] = (
            HARD_RATIO if raw["seq_regression"] > c.reorder_window else 0.0
        )

        return self._finalise(
            self.detector_id,
            ratios,
            {
                "residual": ReasonCode.TRAJ_RESIDUAL,
                "age": ReasonCode.STALE,
                "duplicate": ReasonCode.DUP_SEQ,
                "regress": ReasonCode.SEQ_REGRESS,
            },
            {
                "tau_r_m": c.tau_r_m,
                "tau_age_ms": c.tau_age_ms,
                "reorder_window": float(c.reorder_window),
            },
            raw,
        )


__all__ = ["TrajectoryFreshnessDetector", "TrajectoryConfig"]
