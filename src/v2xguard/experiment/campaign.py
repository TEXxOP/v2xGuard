"""Campaign orchestration: calibrate on benign seeds, then execute the factorial design.

Execution order is the protocol, not a convenience:

1. Reserve evaluation seeds and freeze the manifest -- before any run executes.
2. Run benign-only calibration seeds through a permissive detector and fit thresholds.
3. Record the fitted thresholds as an amendment that provably does not alter the
   pre-registered design hash.
4. Execute the evaluation grid with frozen thresholds.
5. Aggregate with bootstrap intervals and paired per-seed detector differences.

Thresholds are fitted *per benign disturbance level*. That is the charitable case for the
detectors: each one is calibrated against exactly the channel conditions it will face, so
any weakness the study reports is intrinsic rather than an artefact of calibration
mismatch. Deliberately mis-matching calibration and deployment conditions is a documented
follow-up ablation, not something silently baked in here.
"""

from __future__ import annotations

import json
import shutil
from dataclasses import asdict, dataclass, field, fields as dataclass_fields
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..detect import DETECTOR_IDS
from ..detect.calibrate import (
    CalibrationResult,
    ComponentCollector,
    fit_thresholds,
    permissive_configs,
)
from ..detect.plausibility import PlausibilityConfig
from ..detect.trajectory import TrajectoryConfig
from ..msglab.attacks import AttackConfig, all_attack_levels
from ..msglab.cam import CamConfig
from ..msglab.channel import DISTURBANCE_LEVELS, ChannelConfig
from ..msglab.store import write_jsonl
from ..rng import split_seeds
from ..safety.policy import PolicyConfig
from ..sim.kinematic import ScenarioConfig
from . import report as report_mod
from .aggregate import HEADLINE_METRICS, aggregate, rank_disagreement_multi
from .manifest import ExperimentManifest, FactorGrid, run_id_for
from .runner import RunSpec, execute_run

#: Positioning error is part of the benign disturbance, not a separate factor: a degraded
#: channel and a degraded GNSS fix co-occur in the field.
GPS_SIGMA_BY_LEVEL = {"clean": 0.3, "nominal": 1.0, "degraded": 2.0}


def disturbance_profile(name: str) -> Tuple[ChannelConfig, CamConfig]:
    """Channel and sender-noise settings for one named benign disturbance level."""
    if name not in DISTURBANCE_LEVELS:
        raise ValueError(
            f"unknown disturbance level {name!r}; known: {sorted(DISTURBANCE_LEVELS)}"
        )
    channel = DISTURBANCE_LEVELS[name]
    cam = CamConfig(
        rate_hz=10.0,
        gps_sigma_m=GPS_SIGMA_BY_LEVEL[name],
        speed_sigma_mps=0.1 * GPS_SIGMA_BY_LEVEL[name],
        heading_sigma_deg=0.5 * GPS_SIGMA_BY_LEVEL[name],
    )
    return channel, cam


@dataclass
class CampaignConfig:
    """Everything needed to reproduce a batch."""

    experiment_id: str = "week1"
    output_dir: str = "results/week1"
    detector_ids: List[str] = field(default_factory=lambda: list(DETECTOR_IDS))
    attack_levels: List[str] = field(default_factory=lambda: list(all_attack_levels()))
    disturbance_levels: List[str] = field(
        default_factory=lambda: ["clean", "nominal", "degraded"]
    )
    n_calibration_seeds: int = 8
    n_evaluation_seeds: int = 12
    seed_base: int = 1000
    target_fpr: float = 0.01
    safety_factor: float = 1.25
    #: Full JSONL event logs are kept for this many evaluation seeds per cell. Metrics are
    #: computed for every run; keeping every event log would cost ~100 MB for no extra
    #: analytical value, so a documented exemplar subset is retained for audit instead.
    audit_seeds_per_cell: int = 1
    n_bootstrap: int = 2000
    overwrite: bool = True
    notes: str = "Week-1 deterministic safety baseline; no generative model in the loop."

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_mapping(
        cls, payload: Dict[str, Any], *, source: str = "<mapping>"
    ) -> "CampaignConfig":
        """Build a config from a parsed YAML/JSON mapping, rejecting anything unrecognised.

        Unknown keys and wrong types are errors, not warnings. A pre-registered design whose
        misspelled key is silently ignored is not a pre-registration: you would believe you
        had run ``n_evaluation_seeds: 24`` while the default 12 executed, and the design hash
        would faithfully record the wrong number. Quoted numbers are refused for the same
        reason -- ``target_fpr: "0.01"`` is a YAML mistake worth surfacing rather than
        coercing.
        """
        if not isinstance(payload, dict):
            raise TypeError(f"{source}: expected a mapping at the top level, got {type(payload).__name__}")

        fields = {f.name: f for f in dataclass_fields(cls)}
        unknown = sorted(set(payload) - set(fields))
        if unknown:
            raise ValueError(
                f"{source}: unrecognised key(s) {unknown}; known keys are {sorted(fields)}"
            )

        kwargs: Dict[str, Any] = {}
        for name, value in payload.items():
            expected = fields[name].type
            if name in ("detector_ids", "attack_levels", "disturbance_levels"):
                if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
                    raise TypeError(f"{source}: {name} must be a list of strings, got {value!r}")
                if not value:
                    raise ValueError(f"{source}: {name} must not be empty")
                kwargs[name] = list(value)
            elif expected == "bool":
                if not isinstance(value, bool):
                    raise TypeError(f"{source}: {name} must be true or false, got {value!r}")
                kwargs[name] = value
            elif expected == "int":
                # bool is a subclass of int, so it has to be excluded explicitly.
                if isinstance(value, bool) or not isinstance(value, int):
                    raise TypeError(f"{source}: {name} must be an integer, got {value!r}")
                kwargs[name] = value
            elif expected == "float":
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    raise TypeError(f"{source}: {name} must be a number, got {value!r}")
                kwargs[name] = float(value)
            else:  # str fields
                if not isinstance(value, str):
                    raise TypeError(f"{source}: {name} must be a string, got {value!r}")
                kwargs[name] = value
        return cls(**kwargs)


def load_campaign_config(path: str | Path) -> CampaignConfig:
    """Read a campaign design from a YAML or JSON file.

    Keeping the design in a file rather than in argparse defaults is what makes the
    pre-registration reviewable: the file can be diffed, committed before the run, and its
    contents end up inside the design hash recorded in every manifest.
    """
    target = Path(path)
    text = target.read_text(encoding="utf-8")
    if target.suffix.lower() in (".yaml", ".yml"):
        try:
            import yaml
        except ModuleNotFoundError as exc:  # pragma: no cover - depends on environment
            raise ModuleNotFoundError(
                "PyYAML is needed to read a .yaml campaign config; either install it or "
                "use the equivalent .json file"
            ) from exc
        payload = yaml.safe_load(text)
    else:
        payload = json.loads(text)
    return CampaignConfig.from_mapping(payload or {}, source=str(target))


def _seeds(cfg: CampaignConfig) -> Tuple[Tuple[int, ...], Tuple[int, ...]]:
    total = cfg.n_calibration_seeds + cfg.n_evaluation_seeds
    all_seeds = range(cfg.seed_base, cfg.seed_base + total)
    return split_seeds(all_seeds, cfg.n_calibration_seeds)


def _prepare_output(cfg: CampaignConfig) -> Path:
    out = Path(cfg.output_dir)
    if out.exists() and cfg.overwrite:
        for sub in ("events", "manifests", "traces"):
            shutil.rmtree(out / sub, ignore_errors=True)
    out.mkdir(parents=True, exist_ok=True)
    return out


def calibrate_all(
    cfg: CampaignConfig,
    scenario: ScenarioConfig,
    policy_config: PolicyConfig,
    calibration_seeds: Sequence[int],
    config_hash: str,
    verbose: bool = True,
) -> Dict[str, CalibrationResult]:
    """Fit thresholds for every disturbance level from benign runs only."""
    permissive_plaus, permissive_traj = permissive_configs()
    benign = AttackConfig()  # attack_type = none
    results: Dict[str, CalibrationResult] = {}

    for level in cfg.disturbance_levels:
        channel, cam = disturbance_profile(level)
        collector = ComponentCollector()
        for seed in calibration_seeds:
            spec = RunSpec(
                run_id=run_id_for(
                    cfg.experiment_id, "permissive", "benign", level, seed, role="cal"
                ),
                seed=seed,
                detector_id="combined",
                attack_level="benign",
                disturbance_level=level,
                role="calibration",
            )
            result = execute_run(
                spec,
                scenario=scenario,
                cam=cam,
                channel=channel,
                attack=benign,
                plausibility=permissive_plaus,
                trajectory=permissive_traj,
                policy_config=policy_config,
                config_hash=config_hash,
                output_dir=None,
                collect_components=True,
            )
            collector.add_run(seed, result.component_rows)

        results[level] = fit_thresholds(
            collector,
            target_fpr=cfg.target_fpr,
            safety_factor=cfg.safety_factor,
            disturbance_level=level,
        )
        if verbose:
            th = results[level].thresholds
            print(
                f"  [calibrate] {level:9s} "
                f"eps_road={th['eps_road_m']:.2f} m  "
                f"tau_r={th['tau_r_m']:.2f} m  "
                f"tau_age={th['tau_age_ms']:.0f} ms  "
                f"(n={results[level].n_samples})"
            )
    return results


def run_campaign(cfg: Optional[CampaignConfig] = None, verbose: bool = True) -> Dict[str, Any]:
    """Execute the full week-1 protocol and write all artefacts."""
    cfg = cfg or CampaignConfig()
    out = _prepare_output(cfg)

    scenario = ScenarioConfig().validate()
    policy_config = PolicyConfig().validate()
    attack_catalogue = all_attack_levels()
    unknown = set(cfg.attack_levels) - set(attack_catalogue)
    if unknown:
        raise ValueError(f"unknown attack level(s): {sorted(unknown)}")

    cal_seeds, eval_seeds = _seeds(cfg)
    _, base_cam = disturbance_profile(cfg.disturbance_levels[0])

    # ---------------------------------------------------------------- 1. pre-register
    manifest = ExperimentManifest(
        experiment_id=cfg.experiment_id,
        scenario_id=scenario.scenario_id,
        grid=FactorGrid(
            detector_ids=list(cfg.detector_ids),
            attack_levels=list(cfg.attack_levels),
            disturbance_levels=list(cfg.disturbance_levels),
            calibration_seeds=list(cal_seeds),
            evaluation_seeds=list(eval_seeds),
        ).validate(),
        scenario_config=asdict(scenario),
        policy_config=asdict(policy_config),
        detector_config={
            "plausibility": asdict(PlausibilityConfig()),
            "trajectory": asdict(TrajectoryConfig()),
            "target_fpr": cfg.target_fpr,
            "safety_factor": cfg.safety_factor,
        },
        cam_config=asdict(base_cam),
        notes=cfg.notes,
    )
    manifest_path = out / "manifest.json"
    manifest.freeze(manifest_path)
    config_hash = manifest.config_hash()

    if verbose:
        print(f"[v2x-guard] experiment {cfg.experiment_id}  design hash {config_hash[:12]}")
        print(
            f"[v2x-guard] {manifest.grid.n_calibration_runs()} calibration runs, "
            f"{manifest.grid.n_evaluation_runs()} evaluation runs"
        )
        print(f"[v2x-guard] calibration seeds {list(cal_seeds)}")
        print(f"[v2x-guard] evaluation  seeds {list(eval_seeds)} (reserved before calibration)")

    # ------------------------------------------------------------------ 2. calibrate
    calibrations = calibrate_all(
        cfg, scenario, policy_config, cal_seeds, config_hash, verbose=verbose
    )
    manifest.amend_calibration(
        {level: res.to_dict() for level, res in calibrations.items()}, manifest_path
    )
    for level, res in calibrations.items():
        res.save(out / "calibration" / f"{level}.json")

    # ------------------------------------------------------------------- 3. evaluate
    audit_seeds = set(eval_seeds[: max(0, cfg.audit_seeds_per_cell)])
    rows: List[Dict[str, Any]] = []
    n_total = manifest.grid.n_evaluation_runs()
    done = 0

    for level in cfg.disturbance_levels:
        channel, cam = disturbance_profile(level)
        calibration = calibrations[level]
        plaus_cfg = calibration.plausibility_config()
        traj_cfg = calibration.trajectory_config()

        for attack_level in cfg.attack_levels:
            attack = attack_catalogue[attack_level]
            for detector_id in cfg.detector_ids:
                for seed in eval_seeds:
                    spec = RunSpec(
                        run_id=run_id_for(
                            cfg.experiment_id, detector_id, attack_level, level, seed
                        ),
                        seed=seed,
                        detector_id=detector_id,
                        attack_level=attack_level,
                        disturbance_level=level,
                        role="evaluation",
                    )
                    result = execute_run(
                        spec,
                        scenario=scenario,
                        cam=cam,
                        channel=channel,
                        attack=attack,
                        plausibility=plaus_cfg,
                        trajectory=traj_cfg,
                        policy_config=policy_config,
                        config_hash=config_hash,
                        output_dir=out if seed in audit_seeds else None,
                        write_step_trace=seed in audit_seeds,
                    )
                    rows.append(result.summary_row())
                    done += 1
            if verbose:
                print(f"  [run] {level:9s} {attack_level:24s} {done}/{n_total}")

    runs_path = write_jsonl(rows, out / "runs.jsonl")

    # ------------------------------------------------------------------ 4. aggregate
    summaries = aggregate(rows, HEADLINE_METRICS, n_resamples=cfg.n_bootstrap)
    disagreements = rank_disagreement_multi(rows)
    (out / "aggregate.json").write_text(
        json.dumps(
            {
                "config": cfg.as_dict(),
                "design_hash": config_hash,
                "cells": [s.as_dict() for s in summaries],
                "rank_disagreement": disagreements,
            },
            indent=2,
            sort_keys=True,
            default=str,
        )
        + "\n",
        encoding="utf-8",
    )

    report_path = report_mod.write_report(
        out / "report.md",
        cfg=cfg,
        manifest=manifest,
        calibrations=calibrations,
        rows=rows,
        summaries=summaries,
        disagreements=disagreements,
    )

    if verbose:
        print(f"[v2x-guard] wrote {len(rows)} run summaries -> {runs_path}")
        print(f"[v2x-guard] report -> {report_path}")

    return {
        "output_dir": str(out),
        "manifest": str(manifest_path),
        "runs": str(runs_path),
        "report": str(report_path),
        "design_hash": config_hash,
        "n_runs": len(rows),
        "rows": rows,
        "summaries": summaries,
        "disagreements": disagreements,
        "calibrations": calibrations,
    }


__all__ = [
    "CampaignConfig",
    "load_campaign_config",
    "run_campaign",
    "calibrate_all",
    "disturbance_profile",
    "GPS_SIGMA_BY_LEVEL",
]
