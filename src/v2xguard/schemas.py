"""Message-event schema, label/reason-code registries, and validation.

Implements Table 1 of the synopsis ("Proposed core message-event schema").

Validation is hand-rolled rather than pydantic-based so the package runs on a bare
Python 3.10 install with no third-party dependency beyond numpy. A JSON Schema
document is also exported for external/CI validation of emitted JSONL.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Any, Dict

# --------------------------------------------------------------------------------------
# Enumerations
# --------------------------------------------------------------------------------------

#: Ground-truth label for a message event.
LABEL_BENIGN = "benign"
LABEL_POSITION_SPOOF = "position_spoof"
LABEL_REPLAY = "replay"
LABELS = (LABEL_BENIGN, LABEL_POSITION_SPOOF, LABEL_REPLAY)

#: Any label that is not benign counts as positive for classification metrics.
ATTACK_LABELS = (LABEL_POSITION_SPOOF, LABEL_REPLAY)


class ReasonCode:
    """Stable reason codes emitted by detectors.

    Reason codes are part of the audit trail: every flag must explain itself. They are
    strings (not an IntEnum) so that JSONL logs stay human-readable and diffable.
    """

    # Kinematic plausibility
    SPEED_RANGE = "SPEED_RANGE"
    ACCEL_RANGE = "ACCEL_RANGE"
    OFF_ROAD = "OFF_ROAD"
    HEADING_INVALID = "HEADING_INVALID"

    # Trajectory / freshness
    TRAJ_RESIDUAL = "TRAJ_RESIDUAL"
    STALE = "STALE"
    DUP_SEQ = "DUP_SEQ"
    SEQ_REGRESS = "SEQ_REGRESS"

    # Bookkeeping
    NO_HISTORY = "NO_HISTORY"

    ALL = (
        SPEED_RANGE,
        ACCEL_RANGE,
        OFF_ROAD,
        HEADING_INVALID,
        TRAJ_RESIDUAL,
        STALE,
        DUP_SEQ,
        SEQ_REGRESS,
        NO_HISTORY,
    )


class PolicyAction:
    """Outcome of the message-gating stage of the safety pipeline."""

    ACCEPT = "accept"
    DOWNWEIGHT = "downweight"
    REJECT = "reject"
    ALL = (ACCEPT, DOWNWEIGHT, REJECT)


# --------------------------------------------------------------------------------------
# Core event record
# --------------------------------------------------------------------------------------


@dataclass
class MessageEvent:
    """One CAM-like observation as received by a receiver.

    Corresponds to equation (1) of the synopsis, z_i(t) = [x, y, v, a, psi, t, s],
    extended with the provenance and label fields required for auditable experiments.
    """

    # Provenance
    run_id: str
    scenario_id: str

    # Timing
    sim_time_ms: int  # sender-side simulation timestamp
    receive_time_ms: int  # receiver-side arrival time (enables freshness checks)

    # Identity (pseudonymous: no personal data)
    sender_id: str
    receiver_id: str

    # Reported motion state
    x_m: float
    y_m: float
    speed_mps: float
    accel_mps2: float
    heading_deg: float
    sequence_no: int

    # Ground truth and configuration
    label: str = LABEL_BENIGN
    attack_params: Dict[str, Any] = field(default_factory=dict)
    detector_decision: Dict[str, Any] = field(default_factory=dict)
    context: Dict[str, Any] = field(default_factory=dict)

    # ---------------------------------------------------------------- derived helpers
    @property
    def age_ms(self) -> int:
        """Receiver-observed age of the message.

        Negative values are physically impossible and treated as evidence, not as an
        error, because a replayed or mis-stamped message can produce them.
        """
        return self.receive_time_ms - self.sim_time_ms

    @property
    def is_attack(self) -> bool:
        return self.label in ATTACK_LABELS

    def position(self) -> tuple[float, float]:
        return (self.x_m, self.y_m)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: Dict[str, Any]) -> "MessageEvent":
        known = {f for f in cls.__dataclass_fields__}  # type: ignore[attr-defined]
        unknown = set(payload) - known
        if unknown:
            raise SchemaError(f"unknown field(s) in message event: {sorted(unknown)}")
        return cls(**payload)


class SchemaError(ValueError):
    """Raised when an event or config violates the frozen schema."""


# --------------------------------------------------------------------------------------
# Validation
# --------------------------------------------------------------------------------------

_REQUIRED_NUMERIC = ("x_m", "y_m", "speed_mps", "accel_mps2", "heading_deg")


def validate_event(event: MessageEvent, *, strict_heading: bool = True) -> MessageEvent:
    """Validate structural invariants of a message event.

    Deliberately does NOT validate physical plausibility -- that is the detector's job.
    An attacked message is structurally valid but physically suspicious; conflating the
    two would let the schema layer silently do detection work.
    """
    if not event.run_id or not isinstance(event.run_id, str):
        raise SchemaError("run_id must be a non-empty string")
    if not event.scenario_id or not isinstance(event.scenario_id, str):
        raise SchemaError("scenario_id must be a non-empty string")

    for name in ("sim_time_ms", "receive_time_ms", "sequence_no"):
        value = getattr(event, name)
        if isinstance(value, bool) or not isinstance(value, int):
            raise SchemaError(f"{name} must be an integer, got {type(value).__name__}")
    if event.sim_time_ms < 0 or event.receive_time_ms < 0:
        raise SchemaError("timestamps must be non-negative")
    if event.sequence_no < 0:
        raise SchemaError("sequence_no must be non-negative")

    for name in _REQUIRED_NUMERIC:
        value = getattr(event, name)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise SchemaError(f"{name} must be numeric, got {type(value).__name__}")
        if not math.isfinite(float(value)):
            raise SchemaError(f"{name} must be finite, got {value!r}")

    if strict_heading and not (0.0 <= float(event.heading_deg) < 360.0):
        raise SchemaError(f"heading_deg must lie in [0, 360), got {event.heading_deg}")

    if event.label not in LABELS:
        raise SchemaError(f"label must be one of {LABELS}, got {event.label!r}")

    for name in ("attack_params", "detector_decision", "context"):
        if not isinstance(getattr(event, name), dict):
            raise SchemaError(f"{name} must be an object/dict")

    if not event.sender_id or not event.receiver_id:
        raise SchemaError("sender_id and receiver_id must be non-empty")
    if event.sender_id == event.receiver_id:
        raise SchemaError("a receiver must not receive its own message")

    if event.label == LABEL_BENIGN and event.attack_params:
        raise SchemaError("benign events must not carry attack_params")
    if event.is_attack and not event.attack_params:
        raise SchemaError(f"label {event.label!r} requires non-empty attack_params")

    return event


#: JSON Schema mirror of :class:`MessageEvent`, for CI validation of emitted JSONL.
EVENT_JSON_SCHEMA: Dict[str, Any] = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "title": "V2X-Guard CAM-like message event",
    "type": "object",
    "additionalProperties": False,
    "required": [
        "run_id",
        "scenario_id",
        "sim_time_ms",
        "receive_time_ms",
        "sender_id",
        "receiver_id",
        "x_m",
        "y_m",
        "speed_mps",
        "accel_mps2",
        "heading_deg",
        "sequence_no",
        "label",
    ],
    "properties": {
        "run_id": {"type": "string", "minLength": 1},
        "scenario_id": {"type": "string", "minLength": 1},
        "sim_time_ms": {"type": "integer", "minimum": 0},
        "receive_time_ms": {"type": "integer", "minimum": 0},
        "sender_id": {"type": "string", "minLength": 1},
        "receiver_id": {"type": "string", "minLength": 1},
        "x_m": {"type": "number"},
        "y_m": {"type": "number"},
        "speed_mps": {"type": "number"},
        "accel_mps2": {"type": "number"},
        "heading_deg": {"type": "number", "minimum": 0, "exclusiveMaximum": 360},
        "sequence_no": {"type": "integer", "minimum": 0},
        "label": {"enum": list(LABELS)},
        "attack_params": {"type": "object"},
        "detector_decision": {"type": "object"},
        "context": {"type": "object"},
    },
}


@dataclass
class Decision:
    """Detector output for a single message. Every field is logged."""

    flag: bool
    score: float
    reasons: list[str] = field(default_factory=list)
    components: Dict[str, float] = field(default_factory=dict)
    thresholds: Dict[str, float] = field(default_factory=dict)
    detector_id: str = "unknown"

    def __post_init__(self) -> None:
        bad = [r for r in self.reasons if r not in ReasonCode.ALL]
        if bad:
            raise SchemaError(f"unregistered reason code(s): {bad}")
        if not math.isfinite(float(self.score)):
            raise SchemaError(f"detector score must be finite, got {self.score!r}")
        if self.flag and not self.reasons:
            raise SchemaError("a flagged message must carry at least one reason code")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "flag": bool(self.flag),
            "score": round(float(self.score), 6),
            "reasons": list(self.reasons),
            "components": {k: round(float(v), 6) for k, v in self.components.items()},
            "thresholds": {k: float(v) for k, v in self.thresholds.items()},
            "detector_id": self.detector_id,
        }


__all__ = [
    "MessageEvent",
    "Decision",
    "SchemaError",
    "ReasonCode",
    "PolicyAction",
    "validate_event",
    "EVENT_JSON_SCHEMA",
    "LABELS",
    "ATTACK_LABELS",
    "LABEL_BENIGN",
    "LABEL_POSITION_SPOOF",
    "LABEL_REPLAY",
]
