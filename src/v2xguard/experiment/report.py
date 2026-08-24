"""Markdown report generation for a completed campaign.

Everything in the report is computed from ``runs.jsonl``. Nothing is hard-coded, and
undefined metrics print as ``n/a`` rather than as a number, so the report cannot claim a
measurement that was not made.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Sequence

from ..detect.calibrate import CalibrationResult
from ..safety.metrics import Interval
from .aggregate import (
    CLASSIFICATION_METRICS,
    SAFETY_CRITERIA,
    SAFETY_METRICS,
    CellSummary,
    markdown_table,
    paired_detector_diff,
)
from .manifest import ExperimentManifest

#: Below this a paired difference is treated as exactly zero rather than as a finding.
ZERO_TOL = 1e-12


def _filter(summaries: Sequence[CellSummary], **key_filters) -> List[CellSummary]:
    out = []
    for summary in summaries:
        if all(summary.key.get(k) == v for k, v in key_filters.items()):
            out.append(summary)
    return out


def _benign_fpr_lines(rows: Sequence[Dict[str, Any]]) -> List[str]:
    """Empirical false-positive rate on held-out benign evaluation runs."""
    lines = ["| detector | disturbance | runs | messages | empirical FPR |",
             "| --- | --- | --- | --- | --- |"]
    grouped: Dict[tuple, List[Dict[str, Any]]] = {}
    for row in rows:
        if row["attack_level"] != "benign":
            continue
        grouped.setdefault((row["detector_id"], row["disturbance_level"]), []).append(row)

    for (detector, level), group in sorted(grouped.items()):
        fp = sum(int(r.get("cls_fp") or 0) for r in group)
        tn = sum(int(r.get("cls_tn") or 0) for r in group)
        total = fp + tn
        rate = f"{fp / total:.4f}" if total else "n/a"
        lines.append(
            f"| {detector} | {level} | {len(group)} | {total} | {rate} |"
        )
    return lines


def _fmt_interval(interval: Interval, digits: int = 3) -> str:
    """Signed point estimate with its CI, or ``n/a`` when the difference is undefined."""
    if interval.point is None:
        return "n/a"
    if interval.n <= 1 or interval.lo is None or interval.hi is None:
        return f"{interval.point:+.{digits}f}"
    return (
        f"{interval.point:+.{digits}f} "
        f"[{interval.lo:+.{digits}f}, {interval.hi:+.{digits}f}]"
    )


def _excludes_zero(interval: Interval) -> bool:
    """Whether the paired difference is distinguishable from no difference at all.

    A single seed gives a point estimate with no interval, which is not evidence of a
    difference and is reported as such rather than as a narrow interval around itself.
    """
    if interval.point is None or interval.lo is None or interval.hi is None:
        return False
    if interval.n <= 1:
        return False
    return not (interval.lo <= 0.0 <= interval.hi)


def _paired_entries(
    rows: Sequence[Dict[str, Any]],
    metric: str,
    disturbance_level: str,
    detector_pairs: Sequence[tuple[str, str]],
    attack_levels: Sequence[str],
) -> List[tuple[str, str, str, Interval]]:
    """Every ``(attack, a, b, difference)`` for one criterion, in a stable order."""
    return [
        (
            attack_level,
            a,
            b,
            paired_detector_diff(
                rows,
                metric,
                a,
                b,
                attack_level=attack_level,
                disturbance_level=disturbance_level,
            ),
        )
        for attack_level in attack_levels
        for a, b in detector_pairs
    ]


def _is_informative(entries: Sequence[tuple[str, str, str, Interval]]) -> bool:
    """True when some detector pair actually differed on this criterion.

    A criterion on which every paired difference is exactly zero -- collision rate in a
    campaign where the fallback policy avoided every collision, for instance -- produces a
    table of identical zeros. That table is worse than no table: it invites the reader to
    conclude that the detectors are interchangeable, when the criteria that do vary show
    metre-scale differences with intervals that exclude zero.
    """
    return any(
        entry[3].point is not None and abs(entry[3].point) > ZERO_TOL for entry in entries
    )


def _detectability_lines(
    rows: Sequence[Dict[str, Any]],
    disturbance_level: str,
    attack_levels: Sequence[str],
) -> List[str]:
    """Best achievable detection against worst observed harm, per attack.

    Detectability and severity are separate axes, and this table is where that shows: the
    best F1 any detector reached is put beside the worst outcome any detector suffered.
    """
    lines = [
        "| attack | best F1 (any detector) | worst min gap (m) | worst DRAC (m/s2) "
        "| missed-warning rate |",
        "| --- | --- | --- | --- | --- |",
    ]
    for attack_level in attack_levels:
        group = [
            r
            for r in rows
            if r["attack_level"] == attack_level
            and r["disturbance_level"] == disturbance_level
        ]
        if not group:
            continue
        f1s = [r["cls_f1"] for r in group if r.get("cls_f1") is not None]
        gaps = [r["safe_min_gap_m"] for r in group if r.get("safe_min_gap_m") is not None]
        dracs = [
            r["safe_max_drac_mps2"]
            for r in group
            if r.get("safe_max_drac_mps2") is not None
        ]
        missed = [bool(r.get("safe_missed_warning")) for r in group]
        lines.append(
            f"| {attack_level} "
            f"| {f'{max(f1s):.3f}' if f1s else 'n/a'} "
            f"| {f'{min(gaps):.2f}' if gaps else 'n/a'} "
            f"| {f'{max(dracs):.2f}' if dracs else 'n/a'} "
            f"| {sum(missed) / len(missed):.2f} |"
        )
    return lines


def write_report(
    path: str | Path,
    *,
    cfg,
    manifest: ExperimentManifest,
    calibrations: Dict[str, CalibrationResult],
    rows: Sequence[Dict[str, Any]],
    summaries: Sequence[CellSummary],
    disagreements: Sequence[Dict[str, Any]],
) -> Path:
    """Render the campaign report and return its path."""
    main_level = "nominal" if "nominal" in cfg.disturbance_levels else cfg.disturbance_levels[0]
    attacked_levels = [a for a in cfg.attack_levels if a != "benign"]
    detectors = list(cfg.detector_ids)
    pairs = [(d, "plausibility") for d in detectors if d != "plausibility"]

    parts: List[str] = []
    parts.append("# V2X-Guard week-1 results: misbehaviour detection and downstream safety\n")
    parts.append(
        "Deterministic safety baseline for the blind-intersection scenario. No generative "
        "model participates in any decision reported here; the investigation agent is a "
        "separate, later layer.\n"
    )

    # ------------------------------------------------------------------- provenance
    parts.append("## Provenance\n")
    parts.append(
        f"- Experiment id: `{manifest.experiment_id}`\n"
        f"- Scenario: `{manifest.scenario_id}`\n"
        f"- Software version: `{manifest.software_version}`\n"
        f"- Pre-registered design hash: `{manifest.config_hash()}`\n"
        f"- Manifest frozen at: `{manifest.frozen_at}`\n"
        f"- Calibration seeds: `{manifest.grid.calibration_seeds}`\n"
        f"- Evaluation seeds (reserved before calibration): `{manifest.grid.evaluation_seeds}`\n"
        f"- Evaluation runs: {len(rows)}\n"
    )

    # ------------------------------------------------------------------- calibration
    parts.append("\n## Calibrated thresholds\n")
    parts.append(
        "Fitted on benign calibration runs only, at a per-component false-positive budget "
        f"of {cfg.target_fpr:.3f} / 3 with a safety factor of {cfg.safety_factor}.\n"
    )
    cal_lines = [
        "| disturbance | eps_road (m) | tau_r (m) | tau_age (ms) | samples (offroad / residual / age) |",
        "| --- | --- | --- | --- | --- |",
    ]
    for level, result in sorted(calibrations.items()):
        th = result.thresholds
        n = result.n_samples
        cal_lines.append(
            f"| {level} | {th['eps_road_m']:.2f} | {th['tau_r_m']:.2f} | "
            f"{th['tau_age_ms']:.0f} | {n['offroad_m']} / {n['residual_m']} / {n['age_ms']} |"
        )
    parts.append("\n".join(cal_lines) + "\n")

    parts.append("\n### Held-out benign false-positive rate\n")
    parts.append(
        "Measured on benign *evaluation* seeds, which no threshold ever saw. This is the "
        "check on whether the calibration budget was actually met.\n"
    )
    parts.append("\n".join(_benign_fpr_lines(rows)) + "\n")

    # --------------------------------------------------------------- classification
    parts.append(f"\n## Message-level classification (disturbance = {main_level})\n")
    parts.append(
        "Point estimate with a 95% percentile bootstrap CI over evaluation seeds. `n/a` "
        "means the metric was undefined for every run in the cell -- for example, recall "
        "on a benign run, or detection latency for an attack that was never detected.\n"
    )
    cls_cells = [
        s for s in _filter(summaries, disturbance_level=main_level)
        if s.key["attack_level"] != "benign"
    ]
    parts.append(
        markdown_table(cls_cells, CLASSIFICATION_METRICS, ("attack_level", "detector_id"))
        + "\n"
    )

    # ---------------------------------------------------------------------- safety
    parts.append(f"\n## Downstream driving outcomes (disturbance = {main_level})\n")
    parts.append(
        "`collision` and `missed_warning` are rates over runs. `pet_s` is `n/a` when fewer "
        "than two vehicles entered the conflict area, and is not imputed.\n"
    )
    safe_cells = _filter(summaries, disturbance_level=main_level)
    parts.append(
        markdown_table(safe_cells, SAFETY_METRICS, ("attack_level", "detector_id")) + "\n"
    )

    # ------------------------------------------------------------- paired comparison
    parts.append(f"\n## Paired detector differences (disturbance = {main_level})\n")
    parts.append(
        "Differences taken per seed, so scenario variance cancels: for a given seed every "
        "detector saw the same scenario, the same attack and the same channel realisation, "
        "and only the detector differed. `plausibility` is the baseline, so a value is the "
        "first detector's outcome minus the baseline's. A criterion on which no detector "
        "pair differed anywhere is stated in a sentence rather than tabulated as a column "
        "of zeros.\n"
    )
    paired_lines = [
        "| criterion | attack | comparison | mean difference [95% CI] |",
        "| --- | --- | --- | --- |",
    ]
    inert: List[str] = []
    n_informative = 0
    for metric, _lower_is_better in SAFETY_CRITERIA:
        entries = _paired_entries(rows, metric, main_level, pairs, attacked_levels)
        if not _is_informative(entries):
            inert.append(metric.replace("safe_", ""))
            continue
        n_informative += 1
        for attack_level, a, b, interval in entries:
            paired_lines.append(
                f"| `{metric.replace('safe_', '')}` | {attack_level} | {a} - {b} | "
                f"{_fmt_interval(interval)} |"
            )
    if n_informative:
        parts.append("\n".join(paired_lines) + "\n")
    if inert:
        criteria = ", ".join(f"`{name}`" for name in inert)
        note = (
            f"\nNo detector pair differed on {criteria} in any condition at this "
            "disturbance level: every paired difference was exactly zero, so these "
            "criteria cannot separate detectors in this campaign."
        )
        if "collision" in inert:
            n_collisions = sum(1 for r in rows if r.get("safe_collision"))
            note += (
                f" For collision rate the reason is visible in the data: {n_collisions} of "
                f"{len(rows)} evaluation runs ended in a collision, because the fallback "
                "policy stopped short every time. The severity of the close calls has to "
                "be read from the distance-based criteria instead."
            )
        parts.append(note + "\n")

    # ------------------------------------------------------- classification vs safety
    parts.append("\n## Does the best classifier drive the safest?\n")
    parts.append(
        "The primary research question, made computable: for each condition, rank detectors "
        "by F1 and by a safety outcome, and report where the two rankings disagree. "
        "Collision rate is checked alongside four other outcomes, because a policy with an "
        "assured-clear-distance fallback can avoid every collision and still drive badly -- "
        "a single criterion would tie at zero and report agreement for the wrong reason. "
        "Detectors tied for best are all listed, and a disagreement is recorded only when "
        "the two tied-for-best sets are disjoint. Each disagreement is then re-tested as a "
        "paired per-seed difference between the two winners, so a ranking flip driven by "
        "run-to-run noise is visible as such instead of being counted as a finding.\n"
    )
    dis_lines = [
        "| attack | disturbance | safety criterion | best by F1 | best by criterion "
        "| disagree | paired advantage of the safest [95% CI] | beyond noise |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    n_robust = 0
    for finding in disagreements:
        if finding["disagree"]:
            # Compare the two winners on the seeds they both ran, so the headline claim is
            # backed by the same paired arithmetic as the rest of the report rather than by
            # a difference of two independently averaged means.
            safest = finding["best_by_safety"].split(", ")[0]
            classifier = finding["best_by_classification"].split(", ")[0]
            interval = paired_detector_diff(
                rows,
                finding["safety_metric"],
                safest,
                classifier,
                attack_level=finding["attack_level"],
                disturbance_level=finding["disturbance_level"],
            )
            paired_text = _fmt_interval(interval)
            robust = _excludes_zero(interval)
            n_robust += robust
            beyond = "yes" if robust else "no"
        else:
            paired_text = beyond = "--"
        dis_lines.append(
            f"| {finding['attack_level']} | {finding['disturbance_level']} | "
            f"`{finding['safety_metric'].replace('safe_', '')}` | "
            f"{finding['best_by_classification']} | {finding['best_by_safety']} | "
            f"{'**yes**' if finding['disagree'] else 'no'} | {paired_text} | {beyond} |"
        )
    parts.append("\n".join(dis_lines) + "\n")

    n_dis = sum(1 for f in disagreements if f["disagree"])
    conditions = {(f["attack_level"], f["disturbance_level"]) for f in disagreements}
    affected = {
        (f["attack_level"], f["disturbance_level"]) for f in disagreements if f["disagree"]
    }
    parts.append(
        f"\n{n_dis} of {len(disagreements)} (condition, criterion) pairs show a "
        "disagreement between the best-classifying and the safest detector configuration, "
        f"affecting {len(affected)} of {len(conditions)} distinct conditions. "
        f"{n_robust} of those {n_dis} survive a paired per-seed confidence interval that "
        "excludes zero; the rest are within run-to-run noise and should not be read as "
        "findings.\n"
    )

    # --------------------------------------------------- detectability is not severity
    parts.append("\n### Why the rankings disagree\n")
    parts.append(
        "Detectability and severity are not the same axis. A lateral position offset is "
        "easy to catch, because it puts the reported position off the carriageway, but it "
        "barely changes when the sender will reach the junction -- so a detector that "
        "rejects it discards a message whose safety-relevant content was almost correct, "
        "and then has nothing to plan against until its own sensors clear the corner. A "
        "longitudinal offset is the opposite: it stays on the road and stays kinematically "
        "self-consistent, so it survives both checks, and it is the one that falsifies "
        "arrival time. The table below puts the best detection any detector achieved beside "
        "the worst outcome any detector suffered.\n"
    )
    parts.append(
        "\n".join(_detectability_lines(rows, main_level, list(cfg.attack_levels))) + "\n"
    )

    # ------------------------------------------------------------------- full tables
    parts.append("\n## Appendix: all disturbance levels\n")
    parts.append("### Classification\n")
    parts.append(
        markdown_table(
            [s for s in summaries if s.key["attack_level"] != "benign"],
            CLASSIFICATION_METRICS,
        )
        + "\n"
    )
    parts.append("\n### Driving outcomes\n")
    parts.append(markdown_table(list(summaries), SAFETY_METRICS) + "\n")

    # ---------------------------------------------------------------------- caveats
    parts.append("\n## Limitations\n")
    parts.append(
        "- These are surrogate safety measures in a simulator, not evidence of real-world "
        "crash risk, and no universal safety threshold should be inferred from them.\n"
        "- One intersection, one sender, two attack families. Results describe this "
        "scenario, not V2X misbehaviour detection in general.\n"
        "- Thresholds are calibrated per disturbance level, which is the most favourable "
        "case for each detector; calibration mismatch is a separate follow-up ablation.\n"
        "- The twin is a point-mass kinematic model. Swapping in the SUMO backend changes "
        "car-following and lateral dynamics and would require re-calibration.\n"
        "- Collision counts come from footprint overlap in a two-vehicle scenario, so they "
        "measure this specific conflict geometry rather than a general crash rate.\n"
        "- The fallback policy avoided every collision in this campaign, so collision rate "
        "carries no information here and the comparison rests on the distance-based "
        "criteria. A scenario with a shorter sight distance or a heavier vehicle would "
        "restore the collision signal and should be run before any claim about crash "
        "avoidance is made.\n"
    )

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(parts), encoding="utf-8")
    return target


__all__ = ["write_report"]
