"""Command-line entry point.

    python -m v2xguard.cli run                          # full week-1 factorial campaign
    python -m v2xguard.cli run --config configs/week1.yaml
    python -m v2xguard.cli run --quick                  # small smoke campaign
    python -m v2xguard.cli demo                         # narrate one attacked run step by step
    python -m v2xguard.cli verify DIR                   # recheck every event log against its manifest
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import List, Optional

from .detect import DETECTOR_IDS
from .experiment.campaign import (
    CampaignConfig,
    disturbance_profile,
    load_campaign_config,
    run_campaign,
)
from .msglab.attacks import all_attack_levels
from .msglab.store import verify_events
from .safety.policy import PolicyConfig

#: Sentinel for "the user did not pass --out", so a config file's own output_dir survives.
_DEFAULT_OUT = "results/week1"


def _cmd_run(args: argparse.Namespace) -> int:
    if args.config:
        # A design read from a file is the pre-registration; command-line flags below can
        # still override it, and every value that actually ran is recorded in the manifest.
        cfg = load_campaign_config(args.config)
        if args.out != _DEFAULT_OUT:
            cfg.output_dir = args.out
        if args.experiment_id is not None:
            cfg.experiment_id = args.experiment_id
    else:
        cfg = CampaignConfig(
            experiment_id=args.experiment_id or "week1",
            output_dir=args.out,
            n_calibration_seeds=args.cal_seeds,
            n_evaluation_seeds=args.eval_seeds,
            target_fpr=args.target_fpr,
            n_bootstrap=args.bootstrap,
        )
    if args.quick:
        cfg.n_calibration_seeds = 3
        cfg.n_evaluation_seeds = 4
        cfg.attack_levels = [
            "benign",
            "spoof_longitudinal_large",
            "spoof_lateral_medium",
            "replay_medium",
        ]
        cfg.disturbance_levels = ["nominal"]
        cfg.n_bootstrap = 400

    if args.detectors:
        cfg.detector_ids = args.detectors
    if args.attacks:
        cfg.attack_levels = args.attacks
    if args.disturbances:
        cfg.disturbance_levels = args.disturbances

    outcome = run_campaign(cfg)
    n_dis = sum(1 for f in outcome["disagreements"] if f["disagree"])
    print(
        f"\n[v2x-guard] {outcome['n_runs']} runs complete. "
        f"{n_dis}/{len(outcome['disagreements'])} conditions disagree on which detector is best."
    )
    return 0


def _cmd_demo(args: argparse.Namespace) -> int:
    """Narrate one run so the safety consequence is visible, not just tabulated."""
    from .detect.plausibility import PlausibilityConfig
    from .detect.trajectory import TrajectoryConfig
    from .experiment.runner import RunSpec, execute_run
    from .sim.kinematic import ScenarioConfig

    catalogue = all_attack_levels()
    if args.attack not in catalogue:
        print(f"unknown attack {args.attack!r}; choose from {sorted(catalogue)}", file=sys.stderr)
        return 2

    scenario = ScenarioConfig().validate()
    channel, cam = disturbance_profile(args.disturbance)
    spec = RunSpec(
        run_id=f"demo:{args.detector}:{args.attack}:{args.disturbance}:s{args.seed:04d}",
        seed=args.seed,
        detector_id=args.detector,
        attack_level=args.attack,
        disturbance_level=args.disturbance,
    )
    result = execute_run(
        spec,
        scenario=scenario,
        cam=cam,
        channel=channel,
        attack=catalogue[args.attack],
        plausibility=PlausibilityConfig(eps_road_m=args.eps_road),
        trajectory=TrajectoryConfig(tau_r_m=args.tau_r, tau_age_ms=args.tau_age),
        policy_config=PolicyConfig(),
        config_hash="demo",
    )

    print(f"\n=== {spec.run_id} ===")
    print("\n-- message classification --")
    for key in ("n_messages", "n_attack_messages", "tp", "fp", "fn", "tn",
                "precision", "recall", "f1", "fpr", "auroc", "detection_latency_ms"):
        print(f"  {key:22s} {result.classification[key]}")
    print("\n-- flag reasons --")
    if result.reason_counts:
        for reason, count in sorted(result.reason_counts.items(), key=lambda kv: -kv[1]):
            print(f"  {reason:22s} {count}")
    else:
        print("  (nothing flagged)")
    print("\n-- gating --")
    for key, value in result.gate_counts.items():
        print(f"  {key:22s} {value}")
    print("\n-- driving outcome --")
    for key in ("collision", "missed_warning", "warning_issued", "first_warning_ms",
                "warning_lead_time_s", "min_ttc_s", "pet_s", "max_drac_mps2",
                "drac_saturated", "min_gap_m", "hard_braking_count",
                "ego_min_speed_mps", "ego_cleared", "ego_clear_time_censored_s"):
        print(f"  {key:22s} {result.safety[key]}")
    return 0


def _cmd_verify(args: argparse.Namespace) -> int:
    """Recompute the digest of every stored event log and compare with its manifest."""
    root = Path(args.directory)
    manifests = sorted((root / "manifests").glob("*.json"))
    if not manifests:
        print(f"no manifests found under {root / 'manifests'}", file=sys.stderr)
        return 1

    ok = bad = skipped = 0
    for manifest_path in manifests:
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
        events_path = payload.get("events_path")
        digest = payload.get("events_sha256")
        if not events_path or not digest or not Path(events_path).exists():
            skipped += 1
            continue
        if verify_events(events_path, digest):
            ok += 1
        else:
            bad += 1
            print(f"  MISMATCH {events_path}", file=sys.stderr)

    print(f"[verify] {ok} verified, {bad} mismatched, {skipped} skipped")
    return 0 if bad == 0 else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="v2xguard", description="V2X-Guard week-1 safety-aware evaluation harness"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="execute the factorial campaign")
    run.add_argument(
        "--config",
        help="YAML or JSON campaign design; command-line flags below override it",
    )
    run.add_argument("--out", default=_DEFAULT_OUT)
    run.add_argument("--experiment-id", default=None)
    run.add_argument("--cal-seeds", type=int, default=8)
    run.add_argument("--eval-seeds", type=int, default=12)
    run.add_argument("--target-fpr", type=float, default=0.01)
    run.add_argument("--bootstrap", type=int, default=2000)
    run.add_argument("--quick", action="store_true", help="small smoke campaign")
    run.add_argument("--detectors", nargs="*", choices=list(DETECTOR_IDS))
    run.add_argument("--attacks", nargs="*")
    run.add_argument("--disturbances", nargs="*", choices=["clean", "nominal", "degraded"])
    run.set_defaults(func=_cmd_run)

    demo = sub.add_parser("demo", help="narrate a single run")
    demo.add_argument("--detector", default="combined", choices=list(DETECTOR_IDS))
    demo.add_argument("--attack", default="spoof_longitudinal_large")
    demo.add_argument("--disturbance", default="nominal", choices=["clean", "nominal", "degraded"])
    demo.add_argument("--seed", type=int, default=1012)
    demo.add_argument("--eps-road", type=float, default=3.0)
    demo.add_argument("--tau-r", type=float, default=5.0)
    demo.add_argument("--tau-age", type=float, default=200.0)
    demo.set_defaults(func=_cmd_demo)

    verify = sub.add_parser("verify", help="recheck stored event logs against manifests")
    verify.add_argument("directory")
    verify.set_defaults(func=_cmd_verify)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
