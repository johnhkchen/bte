"""Portfolio-level analysis functions.

Pure functions for computing portfolio health metrics and resource allocation.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta
from statistics import median

from bte.core.db import list_models
from bte.core.models import DomainCandidate, DomainStatus, ExperimentStage
from bte.modules.portfolio_manager.models import (
    PortfolioHealth,
    RecommendationType,
    Recommendation,
    ResourceAllocation,
)
from bte.modules.signal_evaluator.experiments import list_experiments


def compute_portfolio_health(
    conn: sqlite3.Connection,
    max_concurrent: int = 5,
    *,
    now: datetime | None = None,
) -> PortfolioHealth:
    """Compute portfolio-level health metrics.

    Args:
        conn: Database connection.
        max_concurrent: Maximum recommended concurrent experiments.
        now: Current time (injectable for testing).

    Returns:
        PortfolioHealth with counts and flags.
    """
    now = now or datetime.now()
    experiments = list_experiments(conn)
    active = [e for e in experiments if e.stage != ExperimentStage.KILLED]

    thirty_days_ago = now - timedelta(days=30)
    created_30d = sum(1 for e in experiments if e.created_at >= thirty_days_ago)
    killed_30d = sum(
        1
        for e in experiments
        if e.stage == ExperimentStage.KILLED
        and any(
            t.to_stage == ExperimentStage.KILLED and t.timestamp >= thirty_days_ago
            for t in e.stage_transitions
        )
    )

    pipeline_candidates = _count_pipeline_candidates(conn)
    over_invested = _detect_over_investment(active, now)
    velocity_healthy = created_30d >= killed_30d

    return PortfolioHealth(
        active_count=len(active),
        max_concurrent=max_concurrent,
        pipeline_candidates=pipeline_candidates,
        experiments_created_30d=created_30d,
        experiments_killed_30d=killed_30d,
        over_invested_experiments=over_invested,
        velocity_healthy=velocity_healthy,
    )


def compute_resource_allocation(
    recommendations: list[Recommendation],
) -> list[ResourceAllocation]:
    """Compute proportional time allocation from recommendations.

    Weights: double_down=2, continue=1, pivot=1, kill=0.
    Normalizes to percentages summing to 100.
    """
    weight_map = {
        RecommendationType.DOUBLE_DOWN: 2.0,
        RecommendationType.CONTINUE: 1.0,
        RecommendationType.PIVOT: 1.0,
        RecommendationType.KILL: 0.0,
    }

    weighted = [
        (rec, weight_map[rec.recommendation])
        for rec in recommendations
    ]
    total_weight = sum(w for _, w in weighted)

    if total_weight == 0:
        return []

    return [
        ResourceAllocation(
            experiment_id=rec.experiment_id,
            percentage=round(w / total_weight * 100, 1),
            recommendation=rec.recommendation,
        )
        for rec, w in weighted
        if w > 0
    ]


def _count_pipeline_candidates(conn: sqlite3.Connection) -> int:
    """Count domain candidates in discovery pipeline (NEW or INVESTIGATING)."""
    candidates = list_models(conn, "domain_candidates", DomainCandidate)
    return sum(
        1
        for c in candidates
        if c.status in (DomainStatus.NEW, DomainStatus.INVESTIGATING)
    )


def _detect_over_investment(
    active_experiments: list,
    now: datetime,
) -> list[str]:
    """Flag experiments running > 2× the median age of active experiments."""
    if len(active_experiments) < 2:
        return []

    ages = [(now - e.created_at).days for e in active_experiments]
    median_age = median(ages)

    if median_age == 0:
        return []

    return [
        e.id
        for e, age in zip(active_experiments, ages)
        if age > 2 * median_age
    ]
