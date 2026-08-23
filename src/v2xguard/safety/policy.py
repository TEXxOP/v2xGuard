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

        belief = self._belief
        if belief is None:
            return None
        age_ms = now_ms - self._belief_time_ms
        if age_ms > self.config.max_track_age_ms:
            return None

        dt = age_ms / 1000.0
        rad = math.radians(belief.state.heading_deg % 360.0)
        projected = belief.state.moved(
            x_m=belief.state.x_m + belief.state.speed_mps * dt * math.cos(rad),
            y_m=belief.state.y_m + belief.state.speed_mps * dt * math.sin(rad),
        )
        return RemoteEstimate(projected, "message", belief.trusted, age_ms)

    # -------------------------------------------------------------- conflict reasoning
    def _crossing_interval(self, state: VehicleState) -> Optional[tuple[float, float]]:
        """Times at which a vehicle enters and clears the conflict area."""
        d = self.network.distance_to_conflict_area(
            state.x_m, state.y_m, state.heading_deg
        )
        v = state.speed_mps
        span = 2.0 * self.network.conflict_half_size + state.length_m
        if v <= 0.1:
            # A stopped vehicle short of the area never reaches it; one already inside
            # blocks it indefinitely.
            return (0.0, float("inf")) if d <= 0.0 else None
        t_in = max(0.0, d / v)
        t_out = (d + span) / v
        return (t_in, t_out)

    def _conflict_predicted(
        self, ego: VehicleState, remote: VehicleState
    ) -> tuple[bool, float]:
        """Whether the occupancy intervals overlap, and the ego's time to the area."""
        ego_iv = self._crossing_interval(ego)
        rem_iv = self._crossing_interval(remote)
        if ego_iv is None or rem_iv is None:
            return False, float("inf")

        margin = self.config.conflict_margin_s
        overlap = (ego_iv[0] - margin) <= rem_iv[1] and (rem_iv[0] - margin) <= ego_iv[1]
        return overlap, ego_iv[0]

    def _assured_clear_speed(self, ego: VehicleState) -> float:
        """Highest speed from which the ego can still stop before the conflict area."""
        d = self.network.distance_to_conflict_area(ego.x_m, ego.y_m, ego.heading_deg)
        usable = max(0.0, d - self.config.stop_margin_m)
        return math.sqrt(2.0 * abs(self.config.caution_decel_mps2) * usable)

    # ------------------------------------------------------------------- control stage
    def _has_cleared(self, state: VehicleState) -> bool:
        """True once a vehicle's rear bumper is past the far edge of the conflict area."""
        d = self.network.distance_to_conflict_area(
            state.x_m, state.y_m, state.heading_deg
        )
        span = 2.0 * self.network.conflict_half_size + state.length_m
        return d < -span

    def decide(
        self,
        now_ms: int,
        ego: VehicleState,
        perceived_remote: Optional[VehicleState],
        target_speed_mps: float,
        dt_s: float,
        area_observed: bool = False,
    ) -> PolicyStep:
        """Produce the acceleration command for this step.

        ``area_observed`` is the ego's own view of the junction. When it covers the
        conflict area and nothing is seen there, that is direct evidence the way is clear,
        and it outranks both silence and unverified messages -- otherwise a detector that
        rejects everything would leave the ego stopped at the line indefinitely.
        """
        c = self.config
        estimate = self._current_estimate(now_ms, perceived_remote)
        d_conflict = self.network.distance_to_conflict_area(
            ego.x_m, ego.y_m, ego.heading_deg
        )

        conflict = False
        ttc = float("inf")
        effective = float("inf")
        source = "none"
        trusted = False

        observed_clear = area_observed and perceived_remote is None
        if observed_clear:
            # Own sensors cover the junction and see nothing in it. Discard any
            # unverified belief about a remote vehicle rather than acting on it.
            estimate = None
            source = "observed_clear"
            trusted = True
            self._latch = None

        if estimate is not None:
            source = estimate.source
            trusted = estimate.trusted
            conflict, t_to_area = self._conflict_predicted(ego, estimate.state)
            ttc = time_to_collision(ego, estimate.state)
            effective = min(t_to_area, ttc)

        # ---- release the latch before considering a new response, so that a resolved
        # conflict does not keep the ego braking for the rest of the run.
        if self._latch is not None:
            remote_gone = estimate is not None and self._has_cleared(estimate.state)
            if remote_gone or self._has_cleared(ego):
                self._latch = None

        want = 0
        if conflict and effective <= c.t_warn_s:
            # Braking needs trusted evidence; down-weighted evidence can only warn.
            want = 2 if (trusted and effective <= c.t_brake_s) else 1

        # Hold the strongest response reached during this conflict until it is resolved.
        # Without this the controller oscillates: braking lowers the ego's speed, which
        # *raises* its predicted time to the conflict area, which clears the trigger,
        # which lets it accelerate back into the same conflict. That chatter showed up as
        # six separate hard-braking episodes in a single benign run.
        level = max(want, _LATCH_RANK[self._latch])
        self._latch = _LATCH_ACTION[level]

        if level == 2:
            action = ACTION_BRAKE
            accel = c.accel_brake_mps2
        elif level == 1:
            action = ACTION_WARN
            accel = c.accel_warn_mps2
        elif not trusted and 0.0 < d_conflict <= c.caution_range_m:
            # No *trusted* information about the intersection. This covers both silence
            # and the subtler case of a down-weighted message claiming the way is clear:
            # an unverified all-clear is not an all-clear, so it must not buy the ego the
            # right to keep its speed. Approach so as to be able to stop instead.
            v_safe = self._assured_clear_speed(ego)
            if ego.speed_mps > v_safe:
                action = ACTION_CAUTION
                accel = max(c.accel_brake_mps2, (v_safe - ego.speed_mps) / dt_s)
            else:
                action = ACTION_CAUTION
                accel = min(
                    self._cruise_accel(ego, target_speed_mps, dt_s),
                    max(0.0, (v_safe - ego.speed_mps) / dt_s),
                )
        else:
            action = ACTION_CRUISE
            accel = self._cruise_accel(ego, target_speed_mps, dt_s)

        if action in (ACTION_WARN, ACTION_BRAKE) and self.first_warning_ms is None:
            self.first_warning_ms = now_ms
        if action == ACTION_BRAKE and self.first_brake_ms is None:
            self.first_brake_ms = now_ms

        step = PolicyStep(
            time_ms=now_ms,
            action=action,
            accel_cmd=accel,
            ego_speed_mps=ego.speed_mps,
            info_source=source,
            info_trusted=trusted,
            conflict_predicted=conflict,
            latched=level > 0 and want < level,
            ttc_s=ttc,
            n_accept=self.gate_counts[PolicyAction.ACCEPT],
            n_downweight=self.gate_counts[PolicyAction.DOWNWEIGHT],
            n_reject=self.gate_counts[PolicyAction.REJECT],
        )
        self.steps.append(step)
        return step

    def _cruise_accel(self, ego: VehicleState, target: float, dt_s: float) -> float:
        error = target - ego.speed_mps
        limit = self.config.accel_cruise_mps2
        return max(-limit, min(limit, error / dt_s))

    def reset(self) -> None:
        self.steps = []
        self.gate_counts = {a: 0 for a in PolicyAction.ALL}
        self.first_warning_ms = None
        self.first_brake_ms = None
        self._belief = None
        self._belief_time_ms = 0
        self._latch = None


__all__ = [
    "SafetyPolicy",
    "PolicyConfig",
    "PolicyStep",
    "RemoteEstimate",
    "gate",
    "ACTION_CRUISE",
    "ACTION_CAUTION",
    "ACTION_WARN",
    "ACTION_BRAKE",
]
