"""Single-run execution engine.

One run couples the digital twin, the message laboratory, one detector configuration and
the deterministic safety policy in a single synchronous loop::

    for each step:
        deliver due messages -> evaluate -> gate -> update track -> log
        read own perception (blocked unless line of sight)
        decide acceleration -> advance the twin

Everything stochastic comes from :class:`~v2xguard.rng.RunRandom`, so a run is fully
determined by ``(seed, factor combination, config)`` and re-executing it reproduces the
byte-identical event log.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from ..detect import build_detector
from ..detect.plausibility import PlausibilityConfig
from ..detect.trajectory import TrajectoryConfig
from ..msglab.attacks import AttackConfig
from ..msglab.cam import CamConfig
from ..msglab.channel import ChannelConfig
from ..msglab.lab import LabConfig, MessageLab
from ..msglab.store import EventStore, RunManifest, write_jsonl, write_manifest
from ..rng import RunRandom
from ..safety.metrics import MessageRecord, classification_metrics, safety_metrics
from ..safety.policy import PolicyConfig, SafetyPolicy
from ..schemas import PolicyAction
from ..sim.kinematic import KinematicIntersectionSim, ScenarioConfig


@dataclass
class RunSpec:
    """Everything that identifies one cell of the factorial design."""

    run_id: str
    seed: int
    detector_id: str
    attack_level: str
    disturbance_level: str
    role: str = "evaluation"  # or "calibration"

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class RunResult:
    """Outcome of one run: metrics, provenance and optional raw component samples."""

    spec: RunSpec
    classification: Dict[str, Any]
    safety: Dict[str, Any]
    gate_counts: Dict[str, int]
    lab_stats: Dict[str, Any]
    manifest: RunManifest
    reason_counts: Dict[str, int] = field(default_factory=dict)
    component_rows: List[Dict[str, float]] = field(default_factory=list)

    def summary_row(self) -> Dict[str, Any]:
        """Flat record written to ``runs.jsonl`` and consumed by the aggregator."""
        row: Dict[str, Any] = {
            **self.spec.as_dict(),
            "config_hash": self.manifest.config_hash,
            "events_sha256": self.manifest.events_sha256,
            "n_events": self.manifest.n_events,
        }
        row.update({f"cls_{k}": v for k, v in self.classification.items()})
        row.update({f"safe_{k}": v for k, v in self.safety.items()})
        row.update({f"gate_{k}": v for k, v in self.gate_counts.items()})
        # Which rule fired matters, not just how often something did: a flag raised
        # because a check failed is stronger evidence than one raised because no check
        # could be applied, and aggregate recall alone cannot tell those apart.
        row.update({f"reason_{k}": v for k, v in sorted(self.reason_counts.items())})
        row["channel_empirical_loss"] = self.lab_stats["channel"]["empirical_loss"]
        row["n_attacked_transmissions"] = self.lab_stats["attack"]["n_attacked"]
        return row


def _normalise_components(raw: Dict[str, float]) -> Dict[str, float]:
    """Strip detector prefixes so calibration sees one flat namespace.

    The combined detector reports ``plausibility.offroad_m``; the calibrator expects
    ``offroad_m``. Collapsing here keeps that translation in one place instead of teaching
    the calibrator about detector composition.
    """
    flat: Dict[str, float] = {}
    for key, value in raw.items():
        flat[key.split(".")[-1]] = value
    return flat


def execute_run(
    spec: RunSpec,
    *,
    scenario: ScenarioConfig,
    cam: CamConfig,
    channel: ChannelConfig,
    attack: AttackConfig,
    plausibility: PlausibilityConfig,
    trajectory: TrajectoryConfig,
    policy_config: PolicyConfig,
    config_hash: str,
    output_dir: Optional[str | Path] = None,
    collect_components: bool = False,
    write_step_trace: bool = False,
) -> RunResult:
    """Execute one run end to end and return its metrics."""
    rng = RunRandom(spec.seed)
    sim = KinematicIntersectionSim(scenario)
    network = sim.network

    lab = MessageLab(
        LabConfig(
            cam=cam,
            channel=channel,
            attack=attack,
            sender_id=sim.remote_id,
            receiver_id=sim.ego_id,
            attack_level=spec.attack_level,
            disturbance_level=spec.disturbance_level,
        ),
        run_id=spec.run_id,
        scenario_id=sim.scenario_id,
        rng=rng,
    )
    detector = build_detector(spec.detector_id, network, plausibility, trajectory)
    policy = SafetyPolicy(network, policy_config, scenario.vehicle_length_m)

    store: Optional[EventStore] = None
    events_path: Optional[Path] = None
    if output_dir is not None:
        safe_name = spec.run_id.replace(":", "__")
        events_path = Path(output_dir) / "events" / f"{safe_name}.jsonl"
        store = EventStore(events_path)

    records: List[MessageRecord] = []
    component_rows: List[Dict[str, float]] = []
    reason_counts: Dict[str, int] = {}

    result = sim.reset()
    max_steps = int(scenario.max_time_s / scenario.dt_s) + 5
    steps_taken = 0

    while not result.done and steps_taken < max_steps:
        now_ms = sim.time_ms
        states = sim.states

        for event in lab.tick(now_ms, states):
            decision = detector.evaluate(event)
            # Components must be read before observe(), which advances the reference the
            # residual is measured against.
            if collect_components:
                component_rows.append(_normalise_components(detector.raw_components(event)))

            action = policy.ingest(event, decision, now_ms)
            detector.observe(event, trusted=(action == PolicyAction.ACCEPT))

            for reason in decision.reasons:
                reason_counts[reason] = reason_counts.get(reason, 0) + 1

            event.detector_decision = {**decision.to_dict(), "policy_action": action}
            if store is not None:
                store.append(event)
            records.append(
                MessageRecord(
                    sim_time_ms=event.sim_time_ms,
                    is_attack=event.is_attack,
                    flag=decision.flag,
                    score=decision.score,
                )
            )

        perceived = states[sim.remote_id] if sim.has_line_of_sight() else None
        step = policy.decide(
            now_ms,
            states[sim.ego_id],
            perceived,
            scenario.ego_target_speed_mps,
            scenario.dt_s,
            area_observed=sim.observes_conflict_area(),
        )
        result = sim.step(step.accel_cmd)
        steps_taken += 1

    events_sha = store.close() if store is not None else None

    cls = classification_metrics(records)
    safe = safety_metrics(
        sim.trace,
        sim.occupancy.entered_s,
        sim.occupancy.exited_s,
        policy.steps,
        sim.ego_id,
        sim.remote_id,
        first_warning_ms=policy.first_warning_ms,
        t_brake_s=policy_config.t_brake_s,
        hard_braking_threshold_mps2=policy_config.hard_braking_threshold_mps2,
        exit_distance_m=scenario.exit_distance_m,
    )

    manifest = RunManifest(
        run_id=spec.run_id,
        scenario_id=sim.scenario_id,
        seed=spec.seed,
        detector_id=spec.detector_id,
        attack_level=spec.attack_level,
        disturbance_level=spec.disturbance_level,
        config_hash=config_hash,
        n_events=store.count if store is not None else len(records),
        events_sha256=events_sha,
        events_path=str(events_path) if events_path else None,
        role=spec.role,
        extra={
            "thresholds": {
                "eps_road_m": plausibility.eps_road_m,
                "tau_r_m": trajectory.tau_r_m,
                "tau_age_ms": trajectory.tau_age_ms,
            },
            "steps_taken": steps_taken,
        },
    )

    if output_dir is not None:
        safe_name = spec.run_id.replace(":", "__")
        write_manifest(manifest, Path(output_dir) / "manifests" / f"{safe_name}.json")
        if write_step_trace:
            write_jsonl(
                (s.as_dict() for s in policy.steps),
                Path(output_dir) / "traces" / f"{safe_name}.jsonl",
            )

    return RunResult(
        spec=spec,
        classification=cls,
        safety=safe,
        gate_counts=dict(policy.gate_counts),
        lab_stats=lab.stats(),
        manifest=manifest,
        reason_counts=reason_counts,
        component_rows=component_rows,
    )


__all__ = ["RunSpec", "RunResult", "execute_run"]
