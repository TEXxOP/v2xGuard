"""Combined detector: the union rule from the synopsis.

"A combined rule flags a message if either detector produces strong evidence; its
thresholds and decision reasons are logged."

The union inherits the recall of both members and also the union of their false positives,
which is the whole reason its downstream safety behaviour has to be measured rather than
assumed to be the best of the two.
"""

from __future__ import annotations

from typing import Dict, List

from ..schemas import Decision, MessageEvent
from ..sim.geometry import RoadNetwork
from .base import SCORE_CAP, Detector
from .plausibility import PlausibilityConfig, PlausibilityDetector
from .trajectory import TrajectoryConfig, TrajectoryFreshnessDetector


class CombinedDetector(Detector):
    """Logical OR over the plausibility and trajectory/freshness detectors."""

    detector_id = "combined"

    def __init__(
        self,
        network: RoadNetwork,
        plausibility: PlausibilityConfig | None = None,
        trajectory: TrajectoryConfig | None = None,
    ) -> None:
        super().__init__()
        self.plausibility = PlausibilityDetector(network, plausibility)
        self.trajectory = TrajectoryFreshnessDetector(trajectory)
        self.members: List[Detector] = [self.plausibility, self.trajectory]

    def reset(self) -> None:
        super().reset()
        for member in self.members:
            member.reset()

    def observe(self, event: MessageEvent, trusted: bool) -> None:
        super().observe(event, trusted)
        for member in self.members:
            member.observe(event, trusted)

    def raw_components(self, event: MessageEvent) -> Dict[str, float]:
        merged: Dict[str, float] = {}
        for member in self.members:
            for key, value in member.raw_components(event).items():
                merged[f"{member.detector_id}.{key}"] = value
        return merged

    def evaluate(self, event: MessageEvent) -> Decision:
        sub = [member.evaluate(event) for member in self.members]

        flag = any(d.flag for d in sub)
        score = min(max(d.score for d in sub), SCORE_CAP)

        reasons: List[str] = []
        for decision in sub:
            for reason in decision.reasons:
                if reason not in reasons:
                    reasons.append(reason)

        components: Dict[str, float] = {}
        thresholds: Dict[str, float] = {}
        for decision in sub:
            for key, value in decision.components.items():
                components[f"{decision.detector_id}.{key}"] = value
            for key, value in decision.thresholds.items():
                thresholds[f"{decision.detector_id}.{key}"] = value
        # Which member fired is part of the audit trail, not a derivable detail.
        components["fired_plausibility"] = float(sub[0].flag)
        components["fired_trajectory"] = float(sub[1].flag)

        return Decision(
            flag=flag,
            score=score,
            reasons=reasons,
            components=components,
            thresholds=thresholds,
            detector_id=self.detector_id,
        )


__all__ = ["CombinedDetector"]
