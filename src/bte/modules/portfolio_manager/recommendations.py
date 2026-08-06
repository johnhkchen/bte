"""Per-experiment recommendation classification.

Rules-based engine that classifies each experiment into one of four
recommendation types based on scores, trajectory, and kill criteria.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime

from bte.core.models import CompositeScore, ExperimentStage, Experiment, SignalTrajectory
from bte.modules.portfolio_manager.models import (
    KillCriteriaStatus,
    Recommendation,
    RecommendationType,
)
from bte.modules.signal_evaluator.experiments import get_experiment, list_experiments

# Classification thresholds
KILL_SCORE_THRESHOLD = 0.3
DOUBLE_DOWN_SCORE_THRESHOLD = 0.6
PIVOT_DIMENSION_THRESHOLD = 0.6
EARLY_EXPERIMENT_DAYS = 7

# Known metric names that map to CompositeScore fields
_METRIC_MAP: dict[str, str] = {
    "demand": "demand",
    "engagement": "engagement",
    "willingness_to_pay": "willingness_to_pay",
    "organic_growth": "organic_growth",
    "overall": "overall",
}


def classify_experiment(
    conn: sqlite3.Connection,
    experiment_id: str,
    *,
    now: datetime | None = None,
) -> Recommendation:
    """Classify an experiment and produce a recommendation.

    Applies rules in priority order:
    1. Kill criteria breached → KILL
    2. Declining trajectory + overall < KILL_SCORE_THRESHOLD → KILL
    3. Overall ≥ DOUBLE_DOWN_SCORE_THRESHOLD + RISING → DOUBLE_DOWN
    4. Overall < DOUBLE_DOWN_SCORE_THRESHOLD + any dimension ≥ PIVOT_DIMENSION_THRESHOLD → PIVOT
    5. Everything else → CONTINUE
    Early experiments (< EARLY_EXPERIMENT_DAYS) default to CONTINUE unless kill
    criteria are breached.

    Args:
        conn: Database connection.
        experiment_id: Experiment to classify.
        now: Current time (injectable for testing).

    Returns:
        Recommendation with classification and evidence.

    Raises:
        ValueError: If experiment not found.
    """
    now = now or datetime.now()
    experiment = get_experiment(conn, experiment_id)
    scores = experiment.signal_score
    trajectory = experiment.signal_trajectory
    days_active = (now - experiment.created_at).days

    kill_statuses = _check_kill_criteria(experiment, now)
    any_breached = any(ks.breached for ks in kill_statuses)

    # Rule 1: Kill criteria breached → KILL (always, even for early experiments)
    if any_breached:
        breached = [ks for ks in kill_statuses if ks.breached]
        evidence = (
            "Kill criteria breached: "
            + ", ".join(
                f"{ks.criteria.metric} ({ks.metric_value:.2f} < {ks.criteria.threshold})"
                for ks in breached
            )
        )
        return Recommendation(
            experiment_id=experiment_id,
            recommendation=RecommendationType.KILL,
            evidence=evidence,
            scores=scores,
            trajectory=trajectory,
            kill_criteria_status=kill_statuses,
            days_active=days_active,
        )

    # Early experiments default to CONTINUE (unless kill criteria breached above)
    if days_active < EARLY_EXPERIMENT_DAYS:
        return Recommendation(
            experiment_id=experiment_id,
            recommendation=RecommendationType.CONTINUE,
            evidence=f"Early experiment ({days_active} days). Allowing runway before assessment.",
            scores=scores,
            trajectory=trajectory,
            kill_criteria_status=kill_statuses,
            days_active=days_active,
        )

    # Rule 2: Declining + low score → KILL
    if trajectory == SignalTrajectory.DECLINING and scores.overall < KILL_SCORE_THRESHOLD:
        return Recommendation(
            experiment_id=experiment_id,
            recommendation=RecommendationType.KILL,
            evidence=(
                f"Declining trajectory with low overall score ({scores.overall:.2f} "
                f"< {KILL_SCORE_THRESHOLD}). Signal is weak and getting weaker."
            ),
            scores=scores,
            trajectory=trajectory,
            kill_criteria_status=kill_statuses,
            days_active=days_active,
        )

    # Rule 3: High score + rising → DOUBLE_DOWN
    if scores.overall >= DOUBLE_DOWN_SCORE_THRESHOLD and trajectory == SignalTrajectory.RISING:
        return Recommendation(
            experiment_id=experiment_id,
            recommendation=RecommendationType.DOUBLE_DOWN,
            evidence=(
                f"Strong signal ({scores.overall:.2f}) with rising trajectory. "
                f"Invest more resources."
            ),
            scores=scores,
            trajectory=trajectory,
            kill_criteria_status=kill_statuses,
            days_active=days_active,
        )

    # Rule 4: Low overall but strong dimension → PIVOT
    strong = _find_strong_dimension(scores)
    if scores.overall < DOUBLE_DOWN_SCORE_THRESHOLD and strong is not None:
        dim_name, dim_score = strong
        return Recommendation(
            experiment_id=experiment_id,
            recommendation=RecommendationType.PIVOT,
            evidence=(
                f"Overall score is moderate ({scores.overall:.2f}) but "
                f"{dim_name} is strong ({dim_score:.2f}). Consider pivoting "
                f"to focus on this dimension."
            ),
            scores=scores,
            trajectory=trajectory,
            kill_criteria_status=kill_statuses,
            days_active=days_active,
        )

    # Rule 5: Everything else → CONTINUE
    return Recommendation(
        experiment_id=experiment_id,
        recommendation=RecommendationType.CONTINUE,
        evidence=(
            f"Signal present but not decisive. Overall score {scores.overall:.2f}, "
            f"trajectory {trajectory.value}. Maintain current investment."
        ),
        scores=scores,
        trajectory=trajectory,
        kill_criteria_status=kill_statuses,
        days_active=days_active,
    )


def classify_all_active(
    conn: sqlite3.Connection,
    *,
    now: datetime | None = None,
) -> list[Recommendation]:
    """Classify all non-killed experiments.

    Returns a list of Recommendations, one per active experiment.
    """
    experiments = list_experiments(conn)
    results = []
    for exp in experiments:
        if exp.stage != ExperimentStage.KILLED:
            results.append(classify_experiment(conn, exp.id, now=now))
    return results


def _check_kill_criteria(
    experiment: Experiment,
    now: datetime,
) -> list[KillCriteriaStatus]:
    """Evaluate each KillCriteria against the experiment's current scores."""
    statuses = []
    days_elapsed = (now - experiment.created_at).days

    for kc in experiment.kill_criteria:
        metric_value = _resolve_metric(kc.metric, experiment.signal_score)
        resolvable = metric_value is not None

        breached = False
        if resolvable and days_elapsed >= kc.timeframe_days:
            breached = metric_value < kc.threshold  # type: ignore[operator]

        statuses.append(
            KillCriteriaStatus(
                criteria=kc,
                metric_value=metric_value,
                breached=breached,
                days_elapsed=days_elapsed,
                resolvable=resolvable,
            )
        )
    return statuses


def _resolve_metric(metric_name: str, scores: CompositeScore) -> float | None:
    """Map a kill criteria metric name to the corresponding score value."""
    field = _METRIC_MAP.get(metric_name)
    if field is None:
        return None
    return getattr(scores, field)


def _find_strong_dimension(scores: CompositeScore) -> tuple[str, float] | None:
    """Find the first dimension scoring above PIVOT_DIMENSION_THRESHOLD."""
    dimensions = [
        ("demand", scores.demand),
        ("engagement", scores.engagement),
        ("willingness_to_pay", scores.willingness_to_pay),
        ("organic_growth", scores.organic_growth),
    ]
    for name, value in dimensions:
        if value >= PIVOT_DIMENSION_THRESHOLD:
            return (name, value)
    return None
