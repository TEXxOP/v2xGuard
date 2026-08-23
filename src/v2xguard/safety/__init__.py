"""Module 3b: deterministic safety pipeline and metric extraction."""

from .metrics import (
    Interval,
    MessageRecord,
    auroc,
    bootstrap_ci,
    classification_metrics,
    hard_braking_episodes,
    paired_difference,
    rate_ci,
    safety_metrics,
)
from .policy import (
    ACTION_BRAKE,
    ACTION_CAUTION,
    ACTION_CRUISE,
    ACTION_WARN,
    PolicyConfig,
    PolicyStep,
    SafetyPolicy,
    gate,
)
from .ssm import closing_speed, drac, gap_between, post_encroachment_time, time_to_collision

__all__ = [
    "SafetyPolicy",
    "PolicyConfig",
    "PolicyStep",
    "gate",
    "ACTION_CRUISE",
    "ACTION_CAUTION",
    "ACTION_WARN",
    "ACTION_BRAKE",
    "time_to_collision",
    "drac",
    "gap_between",
    "closing_speed",
    "post_encroachment_time",
    "MessageRecord",
    "classification_metrics",
    "safety_metrics",
    "hard_braking_episodes",
    "auroc",
    "bootstrap_ci",
    "paired_difference",
    "rate_ci",
    "Interval",
]
