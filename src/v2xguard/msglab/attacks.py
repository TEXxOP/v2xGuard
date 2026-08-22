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
