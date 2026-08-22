"""Message-laboratory orchestration.

Wires the sender, the attacker and the channel into one object the experiment runner can
tick alongside the digital twin::

    ground truth -> CAM (+ GPS noise) -> attack injection -> channel (delay, loss) -> receiver

Generation is online rather than pre-computed because the ego's own braking changes its
trajectory, and a pre-computed message trace would silently describe a world in which the
safety policy never intervened.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List

from ..rng import RunRandom
from ..schemas import MessageEvent
from ..sim.backend import VehicleState
from .attacks import AttackConfig, AttackInjector
from .cam import CamConfig, CamGenerator
from .channel import Channel, ChannelConfig


@dataclass
class LabConfig:
    cam: CamConfig
    channel: ChannelConfig
    attack: AttackConfig
    sender_id: str
    receiver_id: str
    attack_level: str = "benign"
    disturbance_level: str = "nominal"


class MessageLab:
    """One sender, one receiver, one attacker, one channel."""

    def __init__(
        self,
        config: LabConfig,
        run_id: str,
        scenario_id: str,
        rng: RunRandom,
    ) -> None:
        self.config = config
        self.run_id = run_id
        self.scenario_id = scenario_id
        self.rng = rng

        self.generator = CamGenerator(
            config.cam, run_id, scenario_id, rng=rng.gps_noise
        )
        self.injector = AttackInjector(config.attack, config.sender_id, rng=rng.attack)
        self.channel = Channel(
            config.channel, delay_rng=rng.channel_delay, loss_rng=rng.channel_loss
        )
        self._context = self._build_context()

    def _build_context(self) -> Dict[str, Any]:
        """The immutable per-run context stamped onto every delivered event."""
        from .. import SOFTWARE_VERSION

        c = self.config
        return {
            "seed": self.rng.seed,
            "gps_sigma_m": c.cam.gps_sigma_m,
            "cam_rate_hz": c.cam.rate_hz,
            "packet_loss": c.channel.packet_loss,
            "base_delay_ms": c.channel.base_delay_ms,
            "jitter_ms": c.channel.jitter_ms,
            "disturbance_level": c.disturbance_level,
            "attack_level": c.attack_level,
            "software_version": SOFTWARE_VERSION,
        }

    def tick(
        self, time_ms: int, states: Dict[str, VehicleState]
    ) -> List[MessageEvent]:
        """Advance the message pipeline by one simulation step.

        Returns the messages that arrive at the receiver at ``time_ms``.
        """
        c = self.config
        t_s = time_ms / 1000.0

        sender_state = states.get(c.sender_id)
        if sender_state is not None and self.generator.due(time_ms):
            genuine = self.generator.emit(sender_state, time_ms, c.receiver_id)
            transmitted = self.injector.apply(genuine, t_s)
            self.channel.transmit(transmitted, time_ms)

        delivered = self.channel.deliver_due(time_ms)
        for event in delivered:
            event.context = dict(self._context)
        return delivered

    def stats(self) -> Dict[str, Any]:
        return {"channel": self.channel.stats(), "attack": self.injector.stats()}


__all__ = ["MessageLab", "LabConfig"]
