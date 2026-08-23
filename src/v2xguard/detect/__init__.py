"""Module 3a: baseline misbehaviour detectors."""

from typing import Optional

from ..sim.geometry import RoadNetwork
from .base import Detector, SenderTrack
from .calibrate import (
    CALIBRATED_COMPONENTS,
    CalibrationResult,
    ComponentCollector,
    fit_thresholds,
    permissive_configs,
)
from .combined import CombinedDetector
from .plausibility import PlausibilityConfig, PlausibilityDetector
from .trajectory import TrajectoryConfig, TrajectoryFreshnessDetector

#: The three detector configurations compared by the study.
DETECTOR_IDS = ("plausibility", "trajectory", "combined")


def build_detector(
    detector_id: str,
    network: RoadNetwork,
    plausibility: Optional[PlausibilityConfig] = None,
    trajectory: Optional[TrajectoryConfig] = None,
) -> Detector:
    """Factory used by the experiment runner so detector choice is a config value."""
    if detector_id == "plausibility":
        return PlausibilityDetector(network, plausibility)
    if detector_id == "trajectory":
        return TrajectoryFreshnessDetector(trajectory)
    if detector_id == "combined":
        return CombinedDetector(network, plausibility, trajectory)
    raise ValueError(f"unknown detector_id {detector_id!r}; expected one of {DETECTOR_IDS}")


__all__ = [
    "Detector",
    "SenderTrack",
    "PlausibilityDetector",
    "PlausibilityConfig",
    "TrajectoryFreshnessDetector",
    "TrajectoryConfig",
    "CombinedDetector",
    "CalibrationResult",
    "ComponentCollector",
    "CALIBRATED_COMPONENTS",
    "fit_thresholds",
    "permissive_configs",
    "build_detector",
    "DETECTOR_IDS",
]
