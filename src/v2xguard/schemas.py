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
