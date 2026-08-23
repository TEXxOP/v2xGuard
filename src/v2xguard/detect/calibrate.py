"""Threshold calibration on benign runs only.

Protocol, from Step 4 of the synopsis: "Calibrate thresholds on benign calibration seeds
... Thresholds are calibrated on benign runs with GPS noise, network delay, and packet loss
rather than chosen after observing attacks."

Two properties make this honest rather than decorative:

* The component samples fed in here come exclusively from runs with ``attack_type=none``.
  No attacked message ever influences a threshold, so recall is never optimised against
  the test distribution.
* Test seeds are reserved by :func:`v2xguard.rng.split_seeds` *before* any calibration run
  executes, so the benign distribution used for fitting is itself disjoint from evaluation.

The union of three components inflates the joint false-positive rate, so each component
budget is the target rate divided by the number of calibrated components -- a Bonferroni
split. It is conservative, and the empirical false-positive rate is measured on held-out
benign runs anyway rather than assumed to equal the target.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List

import numpy as np

from .plausibility import PlausibilityConfig
from .trajectory import TrajectoryConfig

#: Components whose thresholds are fitted from benign data. Hard physical limits
#: (speed, acceleration, exact duplicate sequence) are configuration, not calibration.
CALIBRATED_COMPONENTS = ("offroad_m", "residual_m", "age_ms")

#: A permissive detector pair used only to harvest benign component values: thresholds are
#: set so large that nothing is ever flagged, so every benign message is trusted and the
#: reference track advances exactly as it would in an uneventful run.
PERMISSIVE = 1.0e12


def permissive_configs() -> tuple[PlausibilityConfig, TrajectoryConfig]:
    return (
        PlausibilityConfig(eps_road_m=PERMISSIVE),
        TrajectoryConfig(tau_r_m=PERMISSIVE, tau_age_ms=PERMISSIVE),
    )


@dataclass
class CalibrationResult:
    """Fitted thresholds plus the provenance needed to defend them."""

    target_fpr: float
    per_component_alpha: float
    safety_factor: float
    calibration_seeds: List[int]
    n_samples: Dict[str, int]
    quantiles: Dict[str, float]
    thresholds: Dict[str, float]
    disturbance_level: str = "unknown"
    created_utc: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")
    )

    def plausibility_config(self, base: PlausibilityConfig | None = None) -> PlausibilityConfig:
        cfg = base or PlausibilityConfig()
        return PlausibilityConfig(
            v_max_mps=cfg.v_max_mps,
            a_min_mps2=cfg.a_min_mps2,
            a_max_mps2=cfg.a_max_mps2,
            eps_road_m=self.thresholds["eps_road_m"],
            speed_margin_mps=cfg.speed_margin_mps,
            accel_margin_mps2=cfg.accel_margin_mps2,
        )

    def trajectory_config(self, base: TrajectoryConfig | None = None) -> TrajectoryConfig:
        cfg = base or TrajectoryConfig()
        return TrajectoryConfig(
            tau_r_m=self.thresholds["tau_r_m"],
            tau_age_ms=self.thresholds["tau_age_ms"],
            reorder_window=cfg.reorder_window,
            max_dt_ms=cfg.max_dt_ms,
        )

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    def save(self, path: str | Path) -> Path:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(self.to_dict(), indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        return target

    @classmethod
    def load(cls, path: str | Path) -> "CalibrationResult":
        return cls(**json.loads(Path(path).read_text(encoding="utf-8")))


class ComponentCollector:
    """Accumulates benign component values across calibration runs."""

    def __init__(self) -> None:
        self.samples: Dict[str, List[float]] = {k: [] for k in CALIBRATED_COMPONENTS}
        self.seeds: List[int] = []

    def add_run(self, seed: int, component_rows: Iterable[Dict[str, float]]) -> None:
        if seed not in self.seeds:
            self.seeds.append(int(seed))
        for row in component_rows:
            for key in CALIBRATED_COMPONENTS:
                value = row.get(key)
                if value is None:
                    continue
                # A residual is only meaningful when a reference existed.
                if key == "residual_m" and not row.get("has_reference", 0.0):
                    continue
                self.samples[key].append(float(value))

    def counts(self) -> Dict[str, int]:
        return {k: len(v) for k, v in self.samples.items()}


def fit_thresholds(
    collector: ComponentCollector,
    *,
    target_fpr: float = 0.01,
    safety_factor: float = 1.25,
    disturbance_level: str = "unknown",
    floors: Dict[str, float] | None = None,
) -> CalibrationResult:
    """Choose each threshold as an upper quantile of its benign distribution."""
    if not 0.0 < target_fpr < 1.0:
        raise ValueError(f"target_fpr must lie in (0, 1), got {target_fpr}")
    if safety_factor < 1.0:
        raise ValueError("safety_factor must be >= 1.0")

    counts = collector.counts()
    empty = [k for k, n in counts.items() if n == 0]
    if empty:
        raise ValueError(
            f"no benign samples collected for {empty}; calibration cannot proceed"
        )

    alpha = target_fpr / len(CALIBRATED_COMPONENTS)
    q = 100.0 * (1.0 - alpha)

    floors = floors or {"offroad_m": 0.5, "residual_m": 0.5, "age_ms": 60.0}
    quantiles: Dict[str, float] = {}
    thresholds_raw: Dict[str, float] = {}
    for key in CALIBRATED_COMPONENTS:
        value = float(np.percentile(np.asarray(collector.samples[key], dtype=float), q))
        quantiles[key] = value
        # A floor keeps a threshold usable when a disturbance level is so clean that the
        # benign quantile is ~0, which would otherwise flag every subsequent message.
        thresholds_raw[key] = max(value * safety_factor, floors.get(key, 0.0))

    return CalibrationResult(
        target_fpr=target_fpr,
        per_component_alpha=alpha,
        safety_factor=safety_factor,
        calibration_seeds=sorted(collector.seeds),
        n_samples=counts,
        quantiles=quantiles,
        thresholds={
            "eps_road_m": thresholds_raw["offroad_m"],
            "tau_r_m": thresholds_raw["residual_m"],
            "tau_age_ms": thresholds_raw["age_ms"],
        },
        disturbance_level=disturbance_level,
    )


__all__ = [
    "CalibrationResult",
    "ComponentCollector",
    "CALIBRATED_COMPONENTS",
    "fit_thresholds",
    "permissive_configs",
    "PERMISSIVE",
]
