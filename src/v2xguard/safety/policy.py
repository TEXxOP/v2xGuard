"""Deterministic safety policy: message gating plus a fixed warning/braking rule.

Step 5 of the synopsis: "Apply the same fixed warning/braking logic to all detector
configurations so that downstream comparison is fair." Nothing in this module reads the
detector's identity -- only its per-message ``Decision`` -- so any observed difference in
driving outcomes is attributable to the detector, not to a differently tuned controller.

Gating has three outcomes, per the synopsis:

``accept``      not flagged. Trusted: updates the reference track, may trigger braking.
``downweight``  flagged weakly. Usable for a *warning* only, and never becomes the
                reference track, so weak evidence can slow the ego but cannot both
                mislead its dead reckoning and command a hard stop.
``reject``      flagged strongly. Discarded entirely.

Rejection removes information, and an ego approaching a blind intersection with no trusted
information is not safe by default. The policy therefore falls back to an assured-clear-
distance approach: limit speed so the vehicle can stop before the conflict area. Crucially
this fallback also applies when the only available message is *down-weighted*, because an
unverified "the way is clear" is not an all-clear; only trusted evidence licenses keeping
speed. This is what makes the comparison interesting rather than rigged -- an over-sensitive
detector pays in hard braking and travel time, while an under-sensitive one pays in missed
warnings and collisions.

Conflict responses latch at their strongest reached level until the conflict resolves,
because braking lowers the ego's speed and thereby *raises* its predicted time to the
conflict area -- an unlatched controller therefore releases the brake into the very
conflict that triggered it, and oscillates.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Optional

from ..schemas import Decision, MessageEvent, PolicyAction
from ..sim.backend import VehicleState
from ..sim.geometry import RoadNetwork
from .ssm import time_to_collision

ACTION_CRUISE = "cruise"
ACTION_CAUTION = "caution"
ACTION_WARN = "warn"
ACTION_BRAKE = "brake"

# A conflict response is held at its strongest reached level until the conflict resolves.
_LATCH_RANK = {None: 0, ACTION_WARN: 1, ACTION_BRAKE: 2}
_LATCH_ACTION = {0: None, 1: ACTION_WARN, 2: ACTION_BRAKE}


@dataclass
class PolicyConfig:
    """Fixed across every detector configuration. Changing it invalidates comparisons."""

    # Conflict-time thresholds
    t_warn_s: float = 4.0
    t_brake_s: float = 2.5
    conflict_margin_s: float = 1.0

    # Longitudinal commands
    accel_warn_mps2: float = -2.0
    accel_brake_mps2: float = -4.5
    accel_cruise_mps2: float = 1.5
    hard_braking_threshold_mps2: float = -3.0

    # Gating
    reject_score: float = 2.0  # violation ratio at or above which a message is discarded

    # Assured-clear-distance fallback when no trusted information is available
    caution_range_m: float = 60.0
    caution_decel_mps2: float = -2.0
    stop_margin_m: float = 2.0

    # Information freshness
    max_track_age_ms: int = 600

    def validate(self) -> "PolicyConfig":
        if self.t_brake_s >= self.t_warn_s:
            raise ValueError("t_brake_s must be smaller than t_warn_s")
        if self.accel_brake_mps2 >= self.accel_warn_mps2:
            raise ValueError("braking must be stronger than warning deceleration")
        if self.reject_score < 1.0:
            raise ValueError("reject_score must be >= 1.0 (below 1.0 nothing is flagged)")
        if self.caution_decel_mps2 >= 0 or self.accel_warn_mps2 >= 0:
            raise ValueError("deceleration values must be negative")
        return self


@dataclass
class RemoteEstimate:
    """The ego's belief about a remote vehicle, and where that belief came from."""

    state: VehicleState
    source: str  # "perception" | "message"
    trusted: bool
    age_ms: int


@dataclass
class PolicyStep:
    """Per-step record of what the policy did and why."""

    time_ms: int
    action: str
    accel_cmd: float
    ego_speed_mps: float
    info_source: str
    conflict_predicted: bool
    ttc_s: float
    info_trusted: bool = False
    latched: bool = False
    n_accept: int = 0
    n_downweight: int = 0
    n_reject: int = 0

    def as_dict(self) -> dict:
        return {
            "time_ms": self.time_ms,
            "action": self.action,
            "accel_cmd": round(self.accel_cmd, 4),
            "ego_speed_mps": round(self.ego_speed_mps, 4),
            "info_source": self.info_source,
            "info_trusted": self.info_trusted,
            "conflict_predicted": self.conflict_predicted,
            "latched": self.latched,
            "ttc_s": None if math.isinf(self.ttc_s) else round(self.ttc_s, 4),
            "n_accept": self.n_accept,
            "n_downweight": self.n_downweight,
            "n_reject": self.n_reject,
        }


def gate(decision: Decision, config: PolicyConfig) -> str:
    """Map a detector decision onto accept / downweight / reject."""
    if not decision.flag:
        return PolicyAction.ACCEPT
    if decision.score >= config.reject_score:
        return PolicyAction.REJECT
    return PolicyAction.DOWNWEIGHT


class SafetyPolicy:
    """Deterministic collision-warning and braking controller."""

    def __init__(
        self,
        network: RoadNetwork,
        config: Optional[PolicyConfig] = None,
        vehicle_length_m: float = 4.5,
    ) -> None:
        self.network = network
        self.config = (config or PolicyConfig()).validate()
        self.vehicle_length_m = vehicle_length_m

        self.steps: List[PolicyStep] = []
        self.gate_counts: Dict[str, int] = {a: 0 for a in PolicyAction.ALL}
        self.first_warning_ms: Optional[int] = None
        self.first_brake_ms: Optional[int] = None
        self._belief: Optional[RemoteEstimate] = None
        self._belief_time_ms: int = 0
        self._latch: Optional[str] = None

    # ------------------------------------------------------------------ message stage
    def ingest(
        self, event: MessageEvent, decision: Decision, now_ms: int
    ) -> str:
        """Apply gating to one received message and update the ego's belief."""
        action = gate(decision, self.config)
        self.gate_counts[action] += 1

        if action == PolicyAction.REJECT:
            return action

        reported = VehicleState(
            vehicle_id=event.sender_id,
            x_m=event.x_m,
            y_m=event.y_m,
            speed_mps=event.speed_mps,
            accel_mps2=event.accel_mps2,
            heading_deg=event.heading_deg,
            length_m=self.vehicle_length_m,
        )
        # A stale-but-usable message is dead-reckoned forward to the current instant,
        # otherwise the belief lags the world by the channel delay.
        self._belief = RemoteEstimate(
            state=reported,
            source="message",
            trusted=(action == PolicyAction.ACCEPT),
            age_ms=max(0, now_ms - event.sim_time_ms),
        )
        self._belief_time_ms = event.sim_time_ms
        return action

    def _current_estimate(
        self, now_ms: int, perceived: Optional[VehicleState]
    ) -> Optional[RemoteEstimate]:
        """Best available belief: own perception first, then dead-reckoned messages."""
        if perceived is not None:
            return RemoteEstimate(perceived, "perception", trusted=True, age_ms=0)
