"""Frozen experiment manifests.

Methodology requirement: "Scenario seeds, software versions, detector thresholds, attacks,
and disturbance parameters are fixed in manifests before batch execution."

The manifest is written to disk *before* the first run and carries a hash of the full
factor grid and configuration. Calibrated thresholds are added in a separate, explicitly
recorded amendment step, so the file shows both what was pre-registered and what was later
fitted from benign data -- and shows that test seeds were reserved beforehand.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from .. import SOFTWARE_VERSION
from ..msglab.store import hash_config


@dataclass
class FactorGrid:
    """The factorial design: detector x attack x disturbance x seed."""

    detector_ids: List[str]
    attack_levels: List[str]
    disturbance_levels: List[str]
    calibration_seeds: List[int]
    evaluation_seeds: List[int]

    def n_evaluation_runs(self) -> int:
        return (
            len(self.detector_ids)
            * len(self.attack_levels)
            * len(self.disturbance_levels)
            * len(self.evaluation_seeds)
        )

    def n_calibration_runs(self) -> int:
        # Calibration is benign-only and detector-agnostic: one permissive pass per
        # (disturbance, seed) supplies component samples for every detector.
        return len(self.disturbance_levels) * len(self.calibration_seeds)

    def validate(self) -> "FactorGrid":
        overlap = set(self.calibration_seeds) & set(self.evaluation_seeds)
        if overlap:
            raise ValueError(
                f"calibration and evaluation seeds must be disjoint; shared: {sorted(overlap)}"
            )
        for name, values in (
            ("detector_ids", self.detector_ids),
            ("attack_levels", self.attack_levels),
            ("disturbance_levels", self.disturbance_levels),
            ("calibration_seeds", self.calibration_seeds),
            ("evaluation_seeds", self.evaluation_seeds),
        ):
            if not values:
                raise ValueError(f"{name} must not be empty")
        return self


@dataclass
class ExperimentManifest:
    """Pre-registered description of one batch."""

    experiment_id: str
    scenario_id: str
    grid: FactorGrid
    scenario_config: Dict[str, Any]
    policy_config: Dict[str, Any]
    detector_config: Dict[str, Any]
    cam_config: Dict[str, Any]
    software_version: str = SOFTWARE_VERSION
    created_utc: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")
    )
    notes: str = ""
    calibration: Optional[Dict[str, Any]] = None
    frozen_at: Optional[str] = None

    # ------------------------------------------------------------------------ hashing
    def design_payload(self) -> Dict[str, Any]:
        """The part of the manifest that must not change once runs have started."""
        return {
            "experiment_id": self.experiment_id,
            "scenario_id": self.scenario_id,
            "grid": asdict(self.grid),
            "scenario_config": self.scenario_config,
            "policy_config": self.policy_config,
            "detector_config": self.detector_config,
            "cam_config": self.cam_config,
            "software_version": self.software_version,
        }

    def config_hash(self) -> str:
        return hash_config(self.design_payload())

    def to_dict(self) -> Dict[str, Any]:
        payload = {
            **self.design_payload(),
            "created_utc": self.created_utc,
            "notes": self.notes,
            "calibration": self.calibration,
            "frozen_at": self.frozen_at,
        }
        payload["config_hash"] = self.config_hash()
        return payload

    # ----------------------------------------------------------------------- lifecycle
    def freeze(self, path: str | Path) -> Path:
        """Write the pre-registration record. Must happen before any run executes."""
        self.grid.validate()
        self.frozen_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(self.to_dict(), indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        return target

    def amend_calibration(
        self, calibration: Dict[str, Any], path: str | Path
    ) -> Path:
        """Record fitted thresholds without altering the pre-registered design hash."""
        before = self.config_hash()
        self.calibration = calibration
        if self.config_hash() != before:  # pragma: no cover - defensive
            raise RuntimeError("calibration amendment must not change the design hash")
        target = Path(path)
        target.write_text(
            json.dumps(self.to_dict(), indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        return target

    @classmethod
    def load(cls, path: str | Path) -> "ExperimentManifest":
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        payload.pop("config_hash", None)
        grid = FactorGrid(**payload.pop("grid"))
        return cls(grid=grid, **payload)


def run_id_for(
    experiment_id: str,
    detector_id: str,
    attack_level: str,
    disturbance_level: str,
    seed: int,
    role: str = "eval",
) -> str:
    """Deterministic, human-readable run identifier.

    Deterministic on purpose: a claim in a later report cites a run ID, and that ID must be
    reconstructible from the factor combination rather than from execution order.
    """
    return (
        f"{experiment_id}:{role}:{detector_id}:{attack_level}:"
        f"{disturbance_level}:s{seed:04d}"
    )


__all__ = ["ExperimentManifest", "FactorGrid", "run_id_for"]
