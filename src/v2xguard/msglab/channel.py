"""Wireless channel model: latency, jitter and packet loss.

Only delivery timing and delivery success are modelled. No radio layer is simulated --
the synopsis explicitly scopes the project to the application/facilities layer.

Delay is what makes the freshness check meaningful: a benign message has an age equal to
its channel delay (tens of ms), whereas a replayed message carries an age of seconds.
The gap between those two distributions is what threshold calibration has to find.
"""

from __future__ import annotations

import heapq
import itertools
from dataclasses import dataclass
from typing import List, Optional, Tuple

import numpy as np

from ..schemas import MessageEvent


@dataclass
class ChannelConfig:
    """Benign disturbance parameters -- a single named 'disturbance level'."""

    name: str = "nominal"
    base_delay_ms: float = 40.0
    jitter_ms: float = 10.0  # standard deviation of an exponential-tailed jitter
    packet_loss: float = 0.0  # Bernoulli drop probability per message

    def validate(self) -> "ChannelConfig":
        if self.base_delay_ms < 0:
            raise ValueError("base_delay_ms must be non-negative")
        if self.jitter_ms < 0:
            raise ValueError("jitter_ms must be non-negative")
        if not 0.0 <= self.packet_loss < 1.0:
            raise ValueError(f"packet_loss must lie in [0, 1), got {self.packet_loss}")
        return self


#: Disturbance levels used as an experiment factor. Benign-only, no attacker involved.
DISTURBANCE_LEVELS = {
    "clean": ChannelConfig("clean", base_delay_ms=20.0, jitter_ms=2.0, packet_loss=0.0),
    "nominal": ChannelConfig("nominal", base_delay_ms=40.0, jitter_ms=10.0, packet_loss=0.02),
    "degraded": ChannelConfig("degraded", base_delay_ms=90.0, jitter_ms=35.0, packet_loss=0.10),
}


class Channel:
    """Delivers messages after a random delay, dropping some of them.

    Uses a priority queue keyed on arrival time so that jitter can reorder messages --
    a real effect that the sequence-number checks must tolerate without false alarms.
    """

    def __init__(
        self,
        config: ChannelConfig,
        delay_rng: Optional[np.random.Generator] = None,
        loss_rng: Optional[np.random.Generator] = None,
    ) -> None:
        self.config = config.validate()
        self.delay_rng = delay_rng if delay_rng is not None else np.random.default_rng(0)
        self.loss_rng = loss_rng if loss_rng is not None else np.random.default_rng(1)
        self._queue: List[Tuple[int, int, MessageEvent]] = []
        self._counter = itertools.count()
        self.n_sent = 0
        self.n_dropped = 0
        self.n_delivered = 0

    def _sample_delay_ms(self) -> int:
        c = self.config
        if c.jitter_ms <= 0:
            return int(round(c.base_delay_ms))
        # Exponential jitter: non-negative and heavy-tailed, unlike a truncated Gaussian
        # which would understate the rare very-late message that stresses freshness.
        jitter = float(self.delay_rng.exponential(c.jitter_ms))
        return int(round(c.base_delay_ms + jitter))

    def transmit(self, event: MessageEvent, now_ms: int) -> None:
        """Offer a message to the channel at ``now_ms``."""
        self.n_sent += 1
        if self.config.packet_loss > 0 and self.loss_rng.random() < self.config.packet_loss:
            self.n_dropped += 1
            return
        delay = self._sample_delay_ms()
        arrival = int(now_ms) + delay
        delivered = MessageEvent(**{**event.to_dict(), "receive_time_ms": arrival})
        heapq.heappush(self._queue, (arrival, next(self._counter), delivered))

    def deliver_due(self, now_ms: int) -> List[MessageEvent]:
        """Pop every message whose arrival time has been reached."""
        ready: List[MessageEvent] = []
        while self._queue and self._queue[0][0] <= now_ms:
            _, _, event = heapq.heappop(self._queue)
            ready.append(event)
            self.n_delivered += 1
        return ready

    def pending(self) -> int:
        return len(self._queue)

    def stats(self) -> dict:
        return {
            "sent": self.n_sent,
            "dropped": self.n_dropped,
            "delivered": self.n_delivered,
            "pending": self.pending(),
            "empirical_loss": (self.n_dropped / self.n_sent) if self.n_sent else 0.0,
        }


__all__ = ["Channel", "ChannelConfig", "DISTURBANCE_LEVELS"]
