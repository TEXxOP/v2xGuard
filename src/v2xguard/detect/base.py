"""Detector base classes and per-sender tracking.

Two design decisions here carry most of the experimental weight.

**Rejected messages never update the trusted track.** A detector predicts the next position
from the last message it *trusted*, not the last message it saw, so a brief spoof stays
detectable for as long as that reference remains extrapolable. Once it does not, the
detector falls back to unverified history and says so (``REF_UNTRUSTED``) rather than either
pretending to confirmed knowledge or treating the sender as permanently guilty. Permanent
quarantine is a response policy, and keeping it out of the detector is what stops recall
from measuring stickiness instead of skill.

**Scores are dimensionless violation ratios.** Every component is divided by its own
threshold, so a score >= 1.0 means "flag" for every detector and the three configurations
remain comparable on one axis. Calibration therefore only has to move thresholds, never
rescale scores.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Dict, Optional, Set, Tuple

from ..schemas import Decision, MessageEvent, ReasonCode

#: Ratio assigned by rules that admit no tolerance (exact duplicate sequence number).
HARD_RATIO = 10.0

#: Scores are capped so that aggregate statistics stay finite; AUROC depends only on
#: ranking, so capping merely ties the most extreme detections with each other.
SCORE_CAP = 1.0e4

# Why a reference track is or is not available. The distinction matters: these states
# licence different conclusions, and collapsing them into a bare ``None`` hides the
# difference between "this failed a check" and "no check could be applied".
REF_OK = "ok"  # a trusted reference, fresh enough to extrapolate from
REF_UNTRUSTED = "untrusted"  # only unverified history available; residual proves less
REF_BOOTSTRAP = "bootstrap"  # no usable history at all; nothing to compare against
REF_REACQUIRE = "reacquire"  # sender fell silent long enough to legitimately re-baseline


@dataclass
class SenderTrack:
    """What a receiver remembers about one sender."""

    last_trusted: Optional[MessageEvent] = None
    last_received: Optional[MessageEvent] = None
    seen_seq: Set[int] = field(default_factory=set)
    max_seq: int = -1
    n_observed: int = 0
    n_trusted: int = 0
    last_received_ms: Optional[int] = None

    def register_seq(self, seq: int) -> None:
        self.seen_seq.add(seq)
        self.max_seq = max(self.max_seq, seq)


class Detector(ABC):
    """Common interface for the three baseline detector configurations."""

    #: Stable identifier written into every logged decision.
    detector_id: str = "abstract"

    #: A gap this long between *received* messages counts as the sender having fallen
    #: silent, which licenses re-baselining on the next message. At 10 Hz with 10% loss,
    #: genuine gaps are ~100-300 ms, so this only triggers on real silence.
    silence_timeout_ms: int = 1000

    def __init__(self) -> None:
        self.tracks: Dict[str, SenderTrack] = {}

    # ------------------------------------------------------------------- track access
    def track(self, sender_id: str) -> SenderTrack:
        return self.tracks.setdefault(sender_id, SenderTrack())

    def reset(self) -> None:
        """Clear all state. Called between runs so runs stay independent."""
        self.tracks = {}

    def reference_for(
        self, event: MessageEvent, max_age_ms: Optional[float] = None
    ) -> Tuple[Optional[MessageEvent], str]:
        """The best available reference for this sender, plus how much it is worth.

        Preference order is: the last *trusted* message, then -- only once that is too old
        to extrapolate from -- the last message merely *received*. The second case is
        reported as ``REF_UNTRUSTED`` so that a residual measured against unverified
        history is never mistaken for one measured against confirmed history.

        Two earlier versions of this method were wrong in opposite directions, and both
        distorted the headline result:

        * Expiring the reference on a fixed timeout let a constant-offset spoofer be
          detected for ~2 s and then silently re-baseline onto its own falsified history,
          which read as a detector weakness but was really a bookkeeping bug.
        * Never re-baselining made distrust permanent, so one detection at onset flagged
          every later message by default. Recall went to 1.0 for every attack and every
          detector, which measured stickiness rather than detection skill and erased the
          differences the study exists to measure.

        Sustained spoofing genuinely does defeat a local consistency check once it outlives
        the prediction horizon: with no external reference, a self-consistent falsified
        trajectory is indistinguishable from a real one. That is a property of the detector
        being modelled, not a bug, and resolving it is the job of the later evidence-seeking
        layer. Persistent quarantine, by contrast, is a *response* policy; putting it inside
        the detector would smuggle a mitigation into a measurement.
        """
        track = self.track(event.sender_id)

        if (
            track.last_received_ms is not None
            and event.receive_time_ms - track.last_received_ms > self.silence_timeout_ms
        ):
            # Legitimate re-acquisition: the sender was away, so its old state says
            # nothing about where it should be now.
            track.last_trusted = None
            track.last_received = None
            return None, REF_REACQUIRE

        def usable(candidate: Optional[MessageEvent]) -> bool:
            if candidate is None:
                return False
            if max_age_ms is None:
                return True
            return event.sim_time_ms - candidate.sim_time_ms <= max_age_ms

        if usable(track.last_trusted):
            return track.last_trusted, REF_OK
        if usable(track.last_received):
            return track.last_received, REF_UNTRUSTED
        return None, REF_BOOTSTRAP

    def observe(self, event: MessageEvent, trusted: bool) -> None:
        """Record that ``event`` was seen, and whether the safety policy trusted it."""
        track = self.track(event.sender_id)
        track.n_observed += 1
        track.register_seq(event.sequence_no)
        # Updated for every message, trusted or not: this is the liveness signal that
        # distinguishes silence from sustained rejection.
        if track.last_received_ms is None or event.receive_time_ms > track.last_received_ms:
            track.last_received_ms = event.receive_time_ms
        # Only advance references forwards in sender time, so a late-arriving reordered
        # message cannot drag them backwards.
        if track.last_received is None or event.sim_time_ms >= track.last_received.sim_time_ms:
            track.last_received = event
        if trusted:
            track.n_trusted += 1
            ref = track.last_trusted
            if ref is None or event.sim_time_ms >= ref.sim_time_ms:
                track.last_trusted = event

    # ---------------------------------------------------------------------- detection
    @abstractmethod
    def raw_components(self, event: MessageEvent) -> Dict[str, float]:
        """Threshold-free component magnitudes, in physical units.

        Calibration uses this on benign runs only, so thresholds are never chosen after
        looking at attacked data.
        """

    @abstractmethod
    def evaluate(self, event: MessageEvent) -> Decision:
        """Score ``event`` and decide whether to flag it."""

    # ----------------------------------------------------------------------- plumbing
    @staticmethod
    def _finalise(
        detector_id: str,
        ratios: Dict[str, float],
        reasons_by_component: Dict[str, str],
        thresholds: Dict[str, float],
        components: Dict[str, float],
    ) -> Decision:
        """Turn per-component ratios into a single flag, score and reason list."""
        score = min(max(ratios.values(), default=0.0), SCORE_CAP)
        flag = score >= 1.0
        reasons = [
            reasons_by_component[name]
            for name, ratio in ratios.items()
            if ratio >= 1.0 and name in reasons_by_component
        ]
        if flag and not reasons:  # pragma: no cover - defensive
            reasons = [ReasonCode.NO_HISTORY]
        return Decision(
            flag=flag,
            score=score,
            reasons=reasons,
            components=components,
            thresholds=thresholds,
            detector_id=detector_id,
        )


__all__ = [
    "Detector",
    "SenderTrack",
    "HARD_RATIO",
    "SCORE_CAP",
    "REF_OK",
    "REF_UNTRUSTED",
    "REF_BOOTSTRAP",
    "REF_REACQUIRE",
]
