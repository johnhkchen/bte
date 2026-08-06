"""Threshold evaluation for experiment stage transitions.

Checks kill criteria and advance thresholds against current experiment scores.
Produces structured ThresholdAlert objects for downstream consumers.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta

from bte.core.models import ExperimentStage, Experiment
from bte.modules.signal_evaluator.experiments import get_experiment
from bte.modules.signal_evaluator.models import (
    AlertType,
    AdvanceThreshold,
    DEFAULT_ADVANCE_THRESHOLDS,
    SCORE_DIMENSIONS,
    ThresholdAlert,
)


def evaluate_thresholds(
    conn: sqlite3.Connection,
    experiment_id: str,
    *,
    advance_thresholds: dict[ExperimentStage, AdvanceThreshold] | None = None,
    now: datetime | None = None,
) -> list[ThresholdAlert]:
    """Evaluate all thresholds for an experiment.

    Checks kill criteria (time-gated) and advance thresholds (score-gated).
    Returns a list of alerts; empty if no thresholds are crossed.

    Args:
        conn: Database connection.
        experiment_id: Experiment to evaluate.
        advance_thresholds: Override default advance thresholds.
        now: Override current time (for testing).
    """
    experiment = get_experiment(conn, experiment_id)
    effective_now = now or datetime.now()
    thresholds = advance_thresholds or DEFAULT_ADVANCE_THRESHOLDS

    alerts: list[ThresholdAlert] = []
    alerts.extend(_check_kill_criteria(experiment, effective_now))

    advance = _check_advance_threshold(experiment, thresholds)
    if advance is not None:
        alerts.append(advance)

    return alerts


def _get_dimension_score(experiment: Experiment, dimension: str) -> float | None:
    """Read a CompositeScore field by dimension name.

    Returns None if the dimension is not recognized.
    """
    if dimension == "overall":
        return experiment.signal_score.overall
    if dimension in SCORE_DIMENSIONS:
        return getattr(experiment.signal_score, dimension)
    return None


def _check_kill_criteria(
    experiment: Experiment, now: datetime
) -> list[ThresholdAlert]:
    """Check each kill criteria against current scores and elapsed time."""
    alerts: list[ThresholdAlert] = []

    if experiment.stage == ExperimentStage.KILLED:
        return alerts

    for criteria in experiment.kill_criteria:
        score = _get_dimension_score(experiment, criteria.metric)
        if score is None:
            continue

        deadline = experiment.created_at + timedelta(days=criteria.timeframe_days)
        if now < deadline:
            continue

        if score < criteria.threshold:
            alerts.append(
                ThresholdAlert(
                    experiment_id=experiment.id,
                    alert_type=AlertType.KILL,
                    reason=(
                        f"Kill criteria breached: {criteria.description}. "
                        f"{criteria.metric} score {score:.2f} < threshold {criteria.threshold:.2f} "
                        f"after {criteria.timeframe_days} days."
                    ),
                    details={
                        "metric": criteria.metric,
                        "score": score,
                        "threshold": criteria.threshold,
                        "timeframe_days": criteria.timeframe_days,
                        "description": criteria.description,
                    },
                    triggered_at=now,
                )
            )

    return alerts


_ADVANCE_TARGETS: dict[ExperimentStage, ExperimentStage] = {
    ExperimentStage.MVE: ExperimentStage.PROTOTYPE,
    ExperimentStage.PROTOTYPE: ExperimentStage.PRODUCT,
}


def _check_advance_threshold(
    experiment: Experiment,
    thresholds: dict[ExperimentStage, AdvanceThreshold],
) -> ThresholdAlert | None:
    """Check if advance threshold is met for the experiment's current stage."""
    if experiment.stage not in thresholds:
        return None

    threshold = thresholds[experiment.stage]
    scores: dict[str, float] = {}

    for dimension, minimum in threshold.dimension_minimums.items():
        score = _get_dimension_score(experiment, dimension)
        if score is None:
            return None
        scores[dimension] = score
        if score < minimum:
            return None

    target = _ADVANCE_TARGETS.get(experiment.stage)
    if target is None:
        return None

    return ThresholdAlert(
        experiment_id=experiment.id,
        alert_type=AlertType.ADVANCE,
        reason=(
            f"Advance threshold met: ready to move from "
            f"{experiment.stage.value} to {target.value}."
        ),
        details={
            "from_stage": experiment.stage.value,
            "to_stage": target.value,
            "scores": scores,
            "minimums": threshold.dimension_minimums,
        },
    )
