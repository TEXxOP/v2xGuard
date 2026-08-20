"""Module 1: simulation (digital twin)."""

from .backend import SimulatorBackend, StepResult, VehicleState, boxes_overlap
from .geometry import Corridor, RoadNetwork, blind_intersection
from .kinematic import KinematicIntersectionSim, ScenarioConfig

__all__ = [
    "SimulatorBackend",
    "StepResult",
    "VehicleState",
    "boxes_overlap",
    "Corridor",
    "RoadNetwork",
    "blind_intersection",
    "KinematicIntersectionSim",
    "ScenarioConfig",
]
