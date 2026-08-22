"""Attack injectors: position spoofing and replay.

Both attacks assume a *correctly authenticated* sender transmitting incorrect data --
the threat model from van der Heijden et al. (2019) that cryptography does not address.
Neither attack changes the attacker's real physics, only what it reports.

Offset direction is a first-class factor, not an implementation detail. A lateral offset
pushes the reported position off the drivable region and is therefore trivially caught by
a geometric plausibility check, whereas a longitudinal offset stays perfectly on-road and
is invisible to it. Reporting a single "position spoofing" number without that split is
one way the classification-only literature hides the effect this project measures.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Optional

import numpy as np

from ..schemas import LABEL_POSITION_SPOOF, LABEL_REPLAY, MessageEvent

LATERAL = "lateral"
LONGITUDINAL = "longitudinal"
OFFSET_DIRECTIONS = (LATERAL, LONGITUDINAL)

ATTACK_NONE = "none"
ATTACK_POSITION_SPOOF = "position_spoof"
ATTACK_REPLAY = "replay"
ATTACK_TYPES = (ATTACK_NONE, ATTACK_POSITION_SPOOF, ATTACK_REPLAY)


@dataclass
class AttackConfig:
    """Attacker capability, fixed in the manifest before the run starts."""

    attack_type: str = ATTACK_NONE
    start_s: float = 0.0
    end_s: float = 1e9

    # position_spoof
    offset_m: float = 0.0
    offset_direction: str = LONGITUDINAL

    # replay
    replay_delay_s: float = 2.0
    replay_rate: float = 1.0  # fraction of in-window messages replaced by a stale copy

    def validate(self) -> "AttackConfig":
        if self.attack_type not in ATTACK_TYPES:
            raise ValueError(
                f"attack_type must be one of {ATTACK_TYPES}, got {self.attack_type!r}"
            )
        if self.offset_direction not in OFFSET_DIRECTIONS:
            raise ValueError(
                f"offset_direction must be one of {OFFSET_DIRECTIONS}, "
                f"got {self.offset_direction!r}"
            )
        if self.end_s < self.start_s:
            raise ValueError("attack end_s must not precede start_s")
        if self.attack_type == ATTACK_REPLAY and self.replay_delay_s <= 0:
            raise ValueError("replay_delay_s must be positive")
        if not 0.0 <= self.replay_rate <= 1.0:
            raise ValueError("replay_rate must lie in [0, 1]")
        return self

    def active_at(self, t_s: float) -> bool:
        return self.attack_type != ATTACK_NONE and self.start_s <= t_s <= self.end_s

    def as_params(self) -> Dict[str, object]:
        """The ``attack_params`` object recorded on every attacked event."""
        if self.attack_type == ATTACK_POSITION_SPOOF:
            return {
                "attack_type": self.attack_type,
                "offset_m": self.offset_m,
                "offset_direction": self.offset_direction,
                "start_s": self.start_s,
                "end_s": self.end_s,
            }
        if self.attack_type == ATTACK_REPLAY:
            return {
                "attack_type": self.attack_type,
                "replay_delay_s": self.replay_delay_s,
                "replay_rate": self.replay_rate,
                "start_s": self.start_s,
                "end_s": self.end_s,
            }
        return {}


class AttackInjector:
    """Applies the configured attack to outgoing messages of one sender."""

    def __init__(
        self,
        config: AttackConfig,
        attacker_id: str,
        rng: Optional[np.random.Generator] = None,
    ) -> None:
        self.config = config.validate()
        self.attacker_id = attacker_id
        self.rng = rng if rng is not None else np.random.default_rng(0)
        self._history: List[MessageEvent] = []
        self.n_attacked = 0

    def apply(self, event: MessageEvent, t_s: float) -> MessageEvent:
        """Return the message as actually transmitted.

        Every genuine message is buffered first so that the replay attack always has
        authentic material to resend, regardless of when its window opens.
        """
        if event.sender_id == self.attacker_id:
            self._history.append(event)

        if event.sender_id != self.attacker_id or not self.config.active_at(t_s):
            return event

        if self.config.attack_type == ATTACK_POSITION_SPOOF:
            return self._spoof(event)
        if self.config.attack_type == ATTACK_REPLAY:
            return self._replay(event, t_s)
        return event

    # ----------------------------------------------------------------- position spoof
    def _spoof(self, event: MessageEvent) -> MessageEvent:
        c = self.config
        rad = math.radians(event.heading_deg % 360.0)
        if c.offset_direction == LONGITUDINAL:
            dx, dy = math.cos(rad), math.sin(rad)
        else:  # lateral: rotate the heading by +90 degrees
            dx, dy = -math.sin(rad), math.cos(rad)

        self.n_attacked += 1
        payload = event.to_dict()
        payload.update(
            x_m=event.x_m + c.offset_m * dx,
            y_m=event.y_m + c.offset_m * dy,
            label=LABEL_POSITION_SPOOF,
            attack_params=c.as_params(),
        )
        return MessageEvent(**payload)

    # ------------------------------------------------------------------------ replay
    def _replay(self, event: MessageEvent, t_s: float) -> MessageEvent:
        c = self.config
        if c.replay_rate < 1.0 and self.rng.random() >= c.replay_rate:
            return event

        target_ms = int(round((t_s - c.replay_delay_s) * 1000.0))
        stale = self._closest_history(target_ms)
        if stale is None:
            # No message old enough yet: the attacker cannot replay what it never sent.
            return event

        self.n_attacked += 1
        payload = stale.to_dict()
        # The replayed frame keeps its ORIGINAL timestamp and sequence number: that is
        # exactly what makes it detectable by freshness and duplicate-sequence checks,
        # and re-stamping it would silently turn this into a different attack.
        payload.update(label=LABEL_REPLAY, attack_params=c.as_params())
        return MessageEvent(**payload)

    def _closest_history(self, target_ms: int) -> Optional[MessageEvent]:
        candidates = [e for e in self._history if e.sim_time_ms <= target_ms]
        if not candidates:
            return None
        return max(candidates, key=lambda e: e.sim_time_ms)

    def stats(self) -> Dict[str, object]:
        return {
            "attack_type": self.config.attack_type,
            "n_attacked": self.n_attacked,
            "history_len": len(self._history),
        }


#: Attack magnitude levels used as an experiment factor.
def spoof_levels(direction: str) -> Dict[str, AttackConfig]:
    """Position-spoof configurations at three magnitudes for one offset direction."""
    return {
        f"spoof_{direction}_small": AttackConfig(
            ATTACK_POSITION_SPOOF, offset_m=5.0, offset_direction=direction, start_s=1.0
        ),
        f"spoof_{direction}_medium": AttackConfig(
            ATTACK_POSITION_SPOOF, offset_m=15.0, offset_direction=direction, start_s=1.0
        ),
        f"spoof_{direction}_large": AttackConfig(
            ATTACK_POSITION_SPOOF, offset_m=40.0, offset_direction=direction, start_s=1.0
        ),
    }


def replay_levels() -> Dict[str, AttackConfig]:
    return {
        "replay_short": AttackConfig(ATTACK_REPLAY, replay_delay_s=0.5, start_s=1.0),
        "replay_medium": AttackConfig(ATTACK_REPLAY, replay_delay_s=2.0, start_s=1.0),
        "replay_long": AttackConfig(ATTACK_REPLAY, replay_delay_s=4.0, start_s=1.0),
    }


def all_attack_levels() -> Dict[str, AttackConfig]:
    levels: Dict[str, AttackConfig] = {"benign": AttackConfig(ATTACK_NONE)}
    levels.update(spoof_levels(LONGITUDINAL))
    levels.update(spoof_levels(LATERAL))
    levels.update(replay_levels())
    return levels


__all__ = [
    "AttackConfig",
    "AttackInjector",
    "ATTACK_NONE",
    "ATTACK_POSITION_SPOOF",
    "ATTACK_REPLAY",
    "ATTACK_TYPES",
    "LATERAL",
    "LONGITUDINAL",
    "OFFSET_DIRECTIONS",
    "spoof_levels",
    "replay_levels",
    "all_attack_levels",
]
