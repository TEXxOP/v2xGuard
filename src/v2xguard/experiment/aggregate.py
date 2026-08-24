"""Aggregation across runs: grouped intervals and paired detector comparisons.

Results are aggregated over seeds with bootstrap confidence intervals, and detector
configurations are compared *pairwise on identical seeds*. The paired form matters: every
detector sees the same scenario, the same attack and the same benign disturbance for a
given seed, so the per-seed difference cancels scenario variance that would otherwise
swamp the effect being measured.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from ..safety.metrics import Interval, bootstrap_ci, paired_difference

GROUP_KEYS = ("detector_id", "attack_level", "disturbance_level")

#: Metrics reported in the headline tables. Security metrics first, then driving outcomes.
CLASSIFICATION_METRICS = (
    "cls_precision",
    "cls_recall",
    "cls_f1",
    "cls_fpr",
    "cls_auroc",
    "cls_detection_latency_ms",
)

SAFETY_METRICS = (
    "safe_collision",
    "safe_missed_warning",
    "safe_min_ttc_s",
    "safe_pet_s",
    "safe_max_drac_mps2",
    "safe_min_gap_m",
    "safe_hard_braking_count",
    # Censored rather than raw: a run where the ego never crossed has no clear time, and
    # averaging only the runs that finished would hide gridlock instead of reporting it.
    "safe_ego_clear_time_censored_s",
    "safe_ego_did_not_clear",
)

HEADLINE_METRICS = CLASSIFICATION_METRICS + SAFETY_METRICS


def _numeric(value: Any) -> Optional[float]:
    """Coerce a metric to float, mapping booleans to rates and None through."""
    if value is None:
        return None
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    return None


def load_runs(path: str | Path) -> List[Dict[str, Any]]:
    """Read ``runs.jsonl`` produced by a campaign."""
    rows: List[Dict[str, Any]] = []
    with Path(path).open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def group_by(
    rows: Sequence[Dict[str, Any]], keys: Sequence[str] = GROUP_KEYS
) -> Dict[Tuple[Any, ...], List[Dict[str, Any]]]:
    grouped: Dict[Tuple[Any, ...], List[Dict[str, Any]]] = {}
    for row in rows:
        grouped.setdefault(tuple(row[k] for k in keys), []).append(row)
    return grouped


@dataclass
class CellSummary:
    """Aggregated metrics for one cell of the factorial design."""

    key: Dict[str, Any]
    n_runs: int
    metrics: Dict[str, Interval]
    n_defined: Dict[str, int]

    def as_dict(self) -> Dict[str, Any]:
        return {
            **self.key,
            "n_runs": self.n_runs,
            "metrics": {k: v.as_dict() for k, v in self.metrics.items()},
            "n_defined": self.n_defined,
        }


def aggregate(
    rows: Sequence[Dict[str, Any]],
    metrics: Sequence[str] = HEADLINE_METRICS,
    keys: Sequence[str] = GROUP_KEYS,
    *,
    seed: int = 12345,
    n_resamples: int = 2000,
) -> List[CellSummary]:
    """Summarise every cell with a point estimate and a bootstrap CI."""
    summaries: List[CellSummary] = []
    for key_values, group in sorted(group_by(rows, keys).items(), key=lambda kv: kv[0]):
        cell_metrics: Dict[str, Interval] = {}
        n_defined: Dict[str, int] = {}
        for metric in metrics:
            values = [_numeric(r.get(metric)) for r in group]
            defined = [v for v in values if v is not None]
            n_defined[metric] = len(defined)
            cell_metrics[metric] = bootstrap_ci(
                defined, seed=seed, n_resamples=n_resamples
            )
        summaries.append(
            CellSummary(
                key=dict(zip(keys, key_values)),
                n_runs=len(group),
                metrics=cell_metrics,
                n_defined=n_defined,
            )
        )
    return summaries


def paired_detector_diff(
    rows: Sequence[Dict[str, Any]],
    metric: str,
    detector_a: str,
    detector_b: str,
    *,
    attack_level: Optional[str] = None,
    disturbance_level: Optional[str] = None,
    seed: int = 12345,
) -> Interval:
    """Bootstrap CI for ``detector_a - detector_b`` on identical seeds."""

    def index(detector: str) -> Dict[int, Optional[float]]:
        out: Dict[int, Optional[float]] = {}
        for row in rows:
            if row["detector_id"] != detector:
                continue
            if attack_level is not None and row["attack_level"] != attack_level:
                continue
            if disturbance_level is not None and row["disturbance_level"] != disturbance_level:
                continue
            out[int(row["seed"])] = _numeric(row.get(metric))
        return out

    return paired_difference(index(detector_a), index(detector_b), seed=seed)


#: Safety criteria the classification ranking is checked against. Collision rate alone is
#: not enough: a policy with an assured-clear-distance fallback can avoid every collision
#: and still be badly unsafe or unusable, in which case a single-criterion comparison ties
#: at zero and reports "no disagreement" for the wrong reason.
SAFETY_CRITERIA: Tuple[Tuple[str, bool], ...] = (
    ("safe_collision", True),
    ("safe_missed_warning", True),
    ("safe_max_drac_mps2", True),
    ("safe_min_gap_m", False),
    ("safe_ego_did_not_clear", True),
)


def _best_set(
    scores: Dict[str, float],
    shared: Sequence[str],
    lower_is_better: bool,
    tol: float = 1e-9,
) -> List[str]:
    """Every detector tied for best, not just whichever one sorted first.

    Using ``max``/``min`` directly would break ties by dictionary order, so two detectors
    with identical collision rates could be reported as ranking differently -- turning an
    artefact of iteration order into the study's headline finding.
    """
    values = [scores[d] for d in shared]
    target = min(values) if lower_is_better else max(values)
    return sorted(d for d in shared if abs(scores[d] - target) <= tol)


def rank_disagreement(
    rows: Sequence[Dict[str, Any]],
    *,
    classification_metric: str = "cls_f1",
    safety_metric: str = "safe_collision",
    safety_lower_is_better: bool = True,
) -> List[Dict[str, Any]]:
    """Locate cases where the best-classifying detector is not the safest.

    This is the primary research question made computable: for each (attack, disturbance)
    condition, rank detectors by a classification metric and by a safety outcome, and
    report the conditions where the two rankings pick different winners. A disagreement is
    recorded only when the two sets of tied-for-best detectors are disjoint.
    """
    findings: List[Dict[str, Any]] = []
    by_condition = group_by(rows, ("attack_level", "disturbance_level"))

    for (attack_level, disturbance_level), group in sorted(by_condition.items()):
        per_detector = group_by(group, ("detector_id",))
        cls_scores: Dict[str, float] = {}
        safe_scores: Dict[str, float] = {}
        for (detector,), runs in per_detector.items():
            cls_vals = [_numeric(r.get(classification_metric)) for r in runs]
            safe_vals = [_numeric(r.get(safety_metric)) for r in runs]
            cls_vals = [v for v in cls_vals if v is not None]
            safe_vals = [v for v in safe_vals if v is not None]
            if cls_vals:
                cls_scores[detector] = float(np.mean(cls_vals))
            if safe_vals:
                safe_scores[detector] = float(np.mean(safe_vals))

        shared = sorted(set(cls_scores) & set(safe_scores))
        if len(shared) < 2:
            continue

        best_cls = _best_set(cls_scores, shared, lower_is_better=False)
        best_safe = _best_set(safe_scores, shared, safety_lower_is_better)
        findings.append(
            {
                "attack_level": attack_level,
                "disturbance_level": disturbance_level,
                "classification_metric": classification_metric,
                "safety_metric": safety_metric,
                "best_by_classification": ", ".join(best_cls),
                "best_by_safety": ", ".join(best_safe),
                "classification_tied": len(best_cls) > 1,
                "safety_tied": len(best_safe) > 1,
                "disagree": not (set(best_cls) & set(best_safe)),
                "classification_scores": cls_scores,
                "safety_scores": safe_scores,
            }
        )
    return findings


def rank_disagreement_multi(
    rows: Sequence[Dict[str, Any]],
    *,
    classification_metric: str = "cls_f1",
    criteria: Sequence[Tuple[str, bool]] = SAFETY_CRITERIA,
) -> List[Dict[str, Any]]:
    """``rank_disagreement`` across several safety criteria, concatenated.

    A criterion whose column is missing from every row is an error rather than an empty
    result. Criteria are referenced by name, so renaming a metric in ``safety_metrics``
    would otherwise drop that criterion out of the headline analysis silently -- the study
    would report four criteria where it claims five, with nothing in the output saying so.
    A criterion that is *present but undefined* for a given cell is a different matter and
    is handled per cell by :func:`rank_disagreement`.
    """
    if rows:
        present = set().union(*(row.keys() for row in rows))
        missing = sorted(metric for metric, _ in criteria if metric not in present)
        if missing:
            raise ValueError(f"safety criteria absent from the run rows: {missing}")
    findings: List[Dict[str, Any]] = []
    for metric, lower_is_better in criteria:
        findings.extend(
            rank_disagreement(
                rows,
                classification_metric=classification_metric,
                safety_metric=metric,
                safety_lower_is_better=lower_is_better,
            )
        )
    return findings


# --------------------------------------------------------------------------- reporting


def _fmt(interval: Interval, digits: int = 3) -> str:
    if interval.point is None:
        return "n/a"
    if interval.n <= 1:
        return f"{interval.point:.{digits}f}"
    return f"{interval.point:.{digits}f} [{interval.lo:.{digits}f}, {interval.hi:.{digits}f}]"


def markdown_table(
    summaries: Sequence[CellSummary],
    metrics: Sequence[str],
    keys: Sequence[str] = GROUP_KEYS,
) -> str:
    """Render aggregated cells as a Markdown table with CIs."""
    header = list(keys) + [m.replace("cls_", "").replace("safe_", "") for m in metrics]
    lines = ["| " + " | ".join(header) + " |",
             "| " + " | ".join(["---"] * len(header)) + " |"]
    for summary in summaries:
        row = [str(summary.key[k]) for k in keys]
        row += [_fmt(summary.metrics[m]) for m in metrics]
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


__all__ = [
    "CellSummary",
    "GROUP_KEYS",
    "CLASSIFICATION_METRICS",
    "SAFETY_METRICS",
    "SAFETY_CRITERIA",
    "HEADLINE_METRICS",
    "load_runs",
    "group_by",
    "aggregate",
    "paired_detector_diff",
    "rank_disagreement",
    "rank_disagreement_multi",
    "markdown_table",
]
