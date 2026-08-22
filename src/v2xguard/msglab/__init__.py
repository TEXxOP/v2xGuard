"""Module 2: CAM-like message laboratory."""

from .attacks import (
    ATTACK_NONE,
    ATTACK_POSITION_SPOOF,
    ATTACK_REPLAY,
    LATERAL,
    LONGITUDINAL,
    AttackConfig,
    AttackInjector,
    all_attack_levels,
)
from .cam import CamConfig, CamGenerator
from .channel import DISTURBANCE_LEVELS, Channel, ChannelConfig
from .lab import LabConfig, MessageLab
from .store import (
    EventStore,
    RunManifest,
    StoreClosedError,
    hash_config,
    read_events,
    verify_events,
    write_jsonl,
    write_manifest,
)

__all__ = [
    "AttackConfig",
    "AttackInjector",
    "ATTACK_NONE",
    "ATTACK_POSITION_SPOOF",
    "ATTACK_REPLAY",
    "LATERAL",
    "LONGITUDINAL",
    "all_attack_levels",
    "CamConfig",
    "CamGenerator",
    "Channel",
    "ChannelConfig",
    "DISTURBANCE_LEVELS",
    "LabConfig",
    "MessageLab",
    "EventStore",
    "RunManifest",
    "StoreClosedError",
    "hash_config",
    "read_events",
    "verify_events",
    "write_jsonl",
    "write_manifest",
]
