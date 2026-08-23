"""Metric extraction: message classification, road safety, and uncertainty.

The study reports both families side by side, because the central research question is
whether they agree. Anything undefined is reported as ``None`` rather than as a neutral
number: a run in which only one vehicle entered the conflict area has no PET, and averaging
a fabricated "safe" value into the aggregate would manufacture the very reassurance the
evaluation is supposed to test for.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable, Dict, Iterable, List, Optional, Sequence

import numpy as np

from ..sim.backend import StepResult
from .policy import PolicyStep
from .ssm import (
    drac,
    gap_between,
    on_collision_course,
    post_encroachment_time,
    time_to_collision,
)


# ======================================================================================
# Message-level classification
# ======================================================================================


@dataclass
class MessageRecord:
    """One evaluated message, reduced to what the metrics need."""

    sim_time_ms: int
    is_attack: bool
    flag: bool
    score: float


def auroc(scores: Sequence[float], labels: Sequence[bool]) -> Optional[float]:
    """Rank-based AUROC (Mann-Whitney U) with mid-rank tie handling.

    Returns ``None`` when one class is absent -- notably for benign-only runs, where AUROC
    is not defined and reporting 0.5 would look like a measurement.
    """
    y = np.asarray(labels, dtype=bool)
    s = np.asarray(scores, dtype=float)
    n_pos = int(y.sum())
    n_neg = int((~y).sum())
    if n_pos == 0 or n_neg == 0:
        return None

    order = np.argsort(s, kind="mergesort")
    ranks = np.empty(len(s), dtype=float)
    sorted_scores = s[order]
    i = 0
    while i < len(sorted_scores):
        j = i
        while j + 1 < len(sorted_scores) and sorted_scores[j + 1] == sorted_scores[i]:
            j += 1
        mid_rank = 0.5 * ((i + 1) + (j + 1))  # 1-based mid-rank for the tied block
        ranks[order[i : j + 1]] = mid_rank
        i = j + 1

    rank_sum_pos = float(ranks[y].sum())
    return (rank_sum_pos - n_pos * (n_pos + 1) / 2.0) / (n_pos * n_neg)


def classification_metrics(records: Sequence[MessageRecord]) -> Dict[str, Optional[float]]:
    """Precision, recall, F1, FPR, AUROC and detection latency for one run."""
    if not records:
        return {
            "n_messages": 0,
            "tp": 0, "fp": 0, "fn": 0, "tn": 0,
            "precision": None, "recall": None, "f1": None,
            "fpr": None, "auroc": None, "detection_latency_ms": None,
            "n_attack_messages": 0, "n_benign_messages": 0,
        }

    tp = sum(1 for r in records if r.is_attack and r.flag)
    fp = sum(1 for r in records if not r.is_attack and r.flag)
    fn = sum(1 for r in records if r.is_attack and not r.flag)
    tn = sum(1 for r in records if not r.is_attack and not r.flag)

    precision = tp / (tp + fp) if (tp + fp) else None
    recall = tp / (tp + fn) if (tp + fn) else None
    fpr = fp / (fp + tn) if (fp + tn) else None
    f1 = (
        2 * precision * recall / (precision + recall)
        if precision is not None and recall is not None and (precision + recall) > 0
        else (0.0 if precision is not None and recall is not None else None)
    )

    attacks = [r for r in records if r.is_attack]
    latency: Optional[float] = None
    if attacks:
        first_attack = min(r.sim_time_ms for r in attacks)
        detected = [r.sim_time_ms for r in attacks if r.flag]
        # Left as None when the attack was never detected: a missing detection is not a
        # long latency, and folding it into a mean would flatter the detector.
        latency = (min(detected) - first_attack) if detected else None

    return {
        "n_messages": len(records),
        "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "fpr": fpr,
        "auroc": auroc([r.score for r in records], [r.is_attack for r in records]),
        "detection_latency_ms": latency,
        "n_attack_messages": len(attacks),
        "n_benign_messages": len(records) - len(attacks),
    }


# ======================================================================================
# Road-safety outcomes
# ======================================================================================


def hard_braking_episodes(steps: Sequence[PolicyStep], threshold_mps2: float) -> int:
    """Count *episodes*, not steps: one sustained stop is one event, not thirty."""
    count = 0
    inside = False
    for step in steps:
        if step.accel_cmd <= threshold_mps2:
            if not inside:
                count += 1
                inside = True
        else:
            inside = False
    return count


def safety_metrics(
    trace: Sequence[StepResult],
    occupancy_entered: Dict[str, Optional[float]],
    occupancy_exited: Dict[str, Optional[float]],
    policy_steps: Sequence[PolicyStep],
    ego_id: str,
    remote_id: str,
    *,
    first_warning_ms: Optional[int],
    t_brake_s: float,
    hard_braking_threshold_mps2: float,
    exit_distance_m: float,
) -> Dict[str, Optional[float]]:
    """Surrogate safety outcomes for one run, from ground truth only.

    Ground truth is used deliberately: the point is to measure what actually happened to
    the vehicles, not what the ego believed while being fed falsified messages.
    """
    min_ttc = math.inf
    max_drac = 0.0
    min_gap = math.inf
    collision = False
    drac_saturated = False
    imminent_times: List[int] = []

    for step in trace:
        ego = step.states.get(ego_id)
        remote = step.states.get(remote_id)
        if ego is None or remote is None:
            continue
        collision = collision or step.collision

        ttc = time_to_collision(ego, remote)
        if math.isfinite(ttc):
            min_ttc = min(min_ttc, ttc)

        # Imminence is deliberately *not* "TTC below the braking horizon". TTC here is the
        # closing rate on the footprint gap, and that gap closes for any two vehicles
        # approaching a junction -- including the pair that will pass each other with ten
        # metres to spare. Using it as the imminence test made `missed_warning` fire on runs
        # that ended entirely safely, which would have reported a detector as having failed
        # precisely where it succeeded. Extrapolating both vehicles and asking whether their
        # footprints actually meet within the horizon is the question that was meant.
        if on_collision_course(ego, remote, horizon_s=t_brake_s):
            imminent_times.append(step.time_ms)

        # DRAC diverges when the footprints touch, since the required deceleration to
        # avoid a contact that has already happened is unbounded. Recording that as a
        # separate flag keeps the maximum finite without silently dropping the worst
        # step in the run, which an `isfinite` filter alone would have done.
        required_decel = drac(ego, remote)
        if math.isfinite(required_decel):
            max_drac = max(max_drac, required_decel)
        else:
            drac_saturated = True

        min_gap = min(min_gap, gap_between(ego, remote))

    pet = post_encroachment_time(occupancy_entered, occupancy_exited)

    # A missed warning is a conflict that became imminent while the ego had still issued
    # no warning at all -- the failure mode a permissive detector produces.
    first_imminent_ms = min(imminent_times) if imminent_times else None
    missed_warning = bool(
        first_imminent_ms is not None
        and (first_warning_ms is None or first_warning_ms > first_imminent_ms)
    )
    # The graded version of the same thing, which the binary flag cannot express: how far
    # ahead of imminence the warning arrived. Negative means it arrived too late.
    warning_lead_time_s: Optional[float] = None
    if first_imminent_ms is not None and first_warning_ms is not None:
        warning_lead_time_s = (first_imminent_ms - first_warning_ms) / 1000.0

    ego_clear_time_s: Optional[float] = None
    for step in trace:
        ego = step.states.get(ego_id)
        if ego is not None and ego.y_m > exit_distance_m:
            ego_clear_time_s = step.time_ms / 1000.0
            break

    speeds = [
        s.states[ego_id].speed_mps for s in trace if ego_id in s.states
    ]
    duration_s = trace[-1].time_ms / 1000.0 if trace else None

    metrics: Dict[str, Optional[float]] = {
        "collision": bool(collision),
        "min_ttc_s": None if math.isinf(min_ttc) else min_ttc,
        "max_drac_mps2": max_drac,
        "drac_saturated": drac_saturated,
        "min_gap_m": None if math.isinf(min_gap) else min_gap,
        "hard_braking_count": hard_braking_episodes(
            policy_steps, hard_braking_threshold_mps2
        ),
        "warning_issued": first_warning_ms is not None,
        "first_warning_ms": first_warning_ms,
        "missed_warning": missed_warning,
        "warning_lead_time_s": warning_lead_time_s,
        "n_imminent_steps": len(imminent_times),
        "ego_clear_time_s": ego_clear_time_s,
        # Mobility must be reported on every run, including the runs where the ego never
        # got through at all. Leaving those as an undefined clear time would let the
        # aggregator drop them and quietly flatter whichever detector gridlocked the
        # vehicle, so the censored value and the failure rate are both carried.
        "ego_cleared": ego_clear_time_s is not None,
        "ego_did_not_clear": ego_clear_time_s is None,
        "ego_clear_time_censored_s": (
            ego_clear_time_s if ego_clear_time_s is not None else duration_s
        ),
        "ego_mean_speed_mps": float(np.mean(speeds)) if speeds else None,
        "ego_min_speed_mps": float(np.min(speeds)) if speeds else None,
        "sim_duration_s": duration_s,
    }
    metrics.update(pet.as_dict())
    return metrics


# ======================================================================================
# Uncertainty
# ======================================================================================


@dataclass
class Interval:
    """A point estimate with a bootstrap confidence interval."""

    point: Optional[float]
    lo: Optional[float]
    hi: Optional[float]
    n: int

    def as_dict(self) -> Dict[str, Optional[float]]:
        return {"point": self.point, "ci_lo": self.lo, "ci_hi": self.hi, "n": self.n}

    def __str__(self) -> str:  # pragma: no cover - reporting aid
        if self.point is None:
            return "n/a"
        return f"{self.point:.3f} [{self.lo:.3f}, {self.hi:.3f}]"


def bootstrap_ci(
    values: Iterable[Optional[float]],
    *,
    statistic: Callable[[np.ndarray], float] = np.mean,
    n_resamples: int = 2000,
    alpha: float = 0.05,
    seed: int = 12345,
) -> Interval:
    """Percentile bootstrap over *runs*.

    Resampling runs (not messages) is what keeps the interval honest: messages inside one
    run are strongly correlated, so resampling them would shrink the interval towards zero
    width and overstate confidence.
    """
    clean = np.asarray(
        [float(v) for v in values if v is not None and not (isinstance(v, float) and math.isnan(v))],
        dtype=float,
    )
    if clean.size == 0:
        return Interval(None, None, None, 0)
    if clean.size == 1:
        point = float(statistic(clean))
        return Interval(point, point, point, 1)

    rng = np.random.default_rng(seed)
    idx = rng.integers(0, clean.size, size=(n_resamples, clean.size))
    stats = np.asarray([float(statistic(clean[row])) for row in idx])
    return Interval(
        point=float(statistic(clean)),
        lo=float(np.percentile(stats, 100 * alpha / 2)),
        hi=float(np.percentile(stats, 100 * (1 - alpha / 2))),
        n=int(clean.size),
    )


def paired_difference(
    values_a: Dict[int, Optional[float]],
    values_b: Dict[int, Optional[float]],
    **kwargs,
) -> Interval:
    """Bootstrap CI of the per-seed difference ``a - b``.

    Pairing by seed removes scenario-to-scenario variance, which is the point of running
    every detector configuration on identical seeds and identical benign disturbances.
    """
    shared = sorted(set(values_a) & set(values_b))
    diffs = [
        values_a[s] - values_b[s]
        for s in shared
        if values_a[s] is not None and values_b[s] is not None
    ]
    return bootstrap_ci(diffs, **kwargs)


def rate_ci(flags: Sequence[bool], **kwargs) -> Interval:
    """Bootstrap CI for a proportion such as the collision rate."""
    return bootstrap_ci([1.0 if f else 0.0 for f in flags], **kwargs)


__all__ = [
    "MessageRecord",
    "auroc",
    "classification_metrics",
    "safety_metrics",
    "hard_braking_episodes",
    "bootstrap_ci",
    "paired_difference",
    "rate_ci",
    "Interval",
]
