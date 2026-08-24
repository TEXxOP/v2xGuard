"""Experiment protocol: manifests, single-run engine, campaign, aggregation."""

from .aggregate import (
    CLASSIFICATION_METRICS,
    HEADLINE_METRICS,
    SAFETY_METRICS,
    CellSummary,
    aggregate,
    group_by,
    load_runs,
    markdown_table,
    paired_detector_diff,
    rank_disagreement,
)
from .campaign import (
    CampaignConfig,
    calibrate_all,
    disturbance_profile,
    load_campaign_config,
    run_campaign,
)
from .manifest import ExperimentManifest, FactorGrid, run_id_for
from .runner import RunResult, RunSpec, execute_run

__all__ = [
    "CampaignConfig",
    "load_campaign_config",
    "run_campaign",
    "calibrate_all",
    "disturbance_profile",
    "ExperimentManifest",
    "FactorGrid",
    "run_id_for",
    "RunSpec",
    "RunResult",
    "execute_run",
    "aggregate",
    "load_runs",
    "group_by",
    "markdown_table",
    "paired_detector_diff",
    "rank_disagreement",
    "CellSummary",
    "CLASSIFICATION_METRICS",
    "SAFETY_METRICS",
    "HEADLINE_METRICS",
]
