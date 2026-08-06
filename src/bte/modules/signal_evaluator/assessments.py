"""Experiment assessment generation.

Computes structured per-experiment assessments from signals, scores, and
snapshots. Assessments are computed on-the-fly, not persisted.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime

from bte.core.models import (
    ExperimentStage,
    Signal,
    SignalTrajectory,
    SignalType,
)
from bte.modules.signal_evaluator.experiments import get_experiment, list_experiments
from bte.modules.signal_evaluator.models import (
    DEFAULT_SENSITIVITY,
    DimensionAnalysis,
    ExperimentAssessment,
    MAX_EVIDENCE_PER_DIMENSION,
    MAX_NOTABLE_SIGNALS,
    SCORE_DIMENSIONS,
    STRONG_THRESHOLD,
    WEAK_THRESHOLD,
)
from bte.modules.signal_evaluator.scoring import get_latest_snapshot
from bte.modules.signal_evaluator.signals import list_signals


def generate_assessment(
    conn: sqlite3.Connection,
    experiment_id: str,
    *,
    sensitivity: float = DEFAULT_SENSITIVITY,
) -> ExperimentAssessment:
    """Generate a structured assessment for an experiment.

    Analyzes each scoring dimension, identifies notable signals, and ranks
    the experiment among all active experiments.

    Args:
        conn: Database connection.
        experiment_id: Experiment to assess.
        sensitivity: Minimum score delta for trajectory classification.
    """
    experiment = get_experiment(conn, experiment_id)
    signals = list_signals(conn, experiment_id)
    previous = get_latest_snapshot(conn, experiment_id)

    working: list[DimensionAnalysis] = []
    not_working: list[DimensionAnalysis] = []

    for dimension in SCORE_DIMENSIONS:
        current_score = getattr(experiment.signal_score, dimension)
        previous_score = (
            getattr(previous.scores, dimension) if previous else None
        )
        dim_signals = [
            s for s in signals if s.type.value == dimension
        ]

        analysis = _analyze_dimension(
            dimension, current_score, previous_score, dim_signals, sensitivity,
        )
        bucket = _classify_dimension(analysis.score, analysis.trajectory)
        if bucket == "working":
            working.append(analysis)
        elif bucket == "not_working":
            not_working.append(analysis)

    notable = _find_notable_signals(signals)
    rank, total_active = _rank_experiment(conn, experiment_id)

    return ExperimentAssessment(
        experiment_id=experiment_id,
        generated_at=datetime.now(),
        working=working,
        not_working=not_working,
        notable_signals=notable,
        rank=rank,
        total_active=total_active,
        overall_score=experiment.signal_score.overall,
        trajectory=experiment.signal_trajectory,
    )


def generate_all_assessments(
    conn: sqlite3.Connection,
    *,
    sensitivity: float = DEFAULT_SENSITIVITY,
) -> list[ExperimentAssessment]:
    """Generate assessments for all active (non-killed) experiments."""
    experiments = list_experiments(conn)
    return [
        generate_assessment(conn, exp.id, sensitivity=sensitivity)
        for exp in experiments
        if exp.stage != ExperimentStage.KILLED
    ]


def _analyze_dimension(
    dimension: str,
    current_score: float,
    previous_score: float | None,
    signals: list[Signal],
    sensitivity: float,
) -> DimensionAnalysis:
    """Build a DimensionAnalysis with per-dimension trajectory and evidence."""
    if previous_score is None:
        trajectory = SignalTrajectory.FLAT
    else:
        delta = current_score - previous_score
        if delta > sensitivity:
            trajectory = SignalTrajectory.RISING
        elif delta < -sensitivity:
            trajectory = SignalTrajectory.DECLINING
        else:
            trajectory = SignalTrajectory.FLAT

    # Most recent signals as evidence, capped
    evidence = sorted(signals, key=lambda s: s.timestamp, reverse=True)[
        :MAX_EVIDENCE_PER_DIMENSION
    ]

    return DimensionAnalysis(
        dimension=dimension,
        score=current_score,
        trajectory=trajectory,
        evidence=evidence,
    )


def _classify_dimension(
    score: float, trajectory: SignalTrajectory
) -> str | None:
    """Classify a dimension as 'working', 'not_working', or None (middle ground).

    Strong/working: score >= STRONG_THRESHOLD OR trajectory is RISING.
    Weak/not working: score < WEAK_THRESHOLD AND trajectory is not RISING.
    Middle ground: omitted from both lists.
    """
    if score >= STRONG_THRESHOLD or trajectory == SignalTrajectory.RISING:
        return "working"
    if score < WEAK_THRESHOLD and trajectory != SignalTrajectory.RISING:
        return "not_working"
    return None


def _find_notable_signals(signals: list[Signal]) -> list[Signal]:
    """Filter for high-value signals: WTP and organic growth types.

    Returns most recent first, capped at MAX_NOTABLE_SIGNALS.
    """
    notable = [
        s for s in signals
        if s.type in (SignalType.WILLINGNESS_TO_PAY, SignalType.ORGANIC_GROWTH)
    ]
    notable.sort(key=lambda s: s.timestamp, reverse=True)
    return notable[:MAX_NOTABLE_SIGNALS]


def _rank_experiment(
    conn: sqlite3.Connection, experiment_id: str
) -> tuple[int, int]:
    """Rank an experiment among all active experiments by overall score.

    Returns (rank, total_active) where rank is 1-based.
    """
    experiments = list_experiments(conn)
    active = [e for e in experiments if e.stage != ExperimentStage.KILLED]

    if not active:
        return (1, 0)

    # Sort by overall score descending
    active.sort(key=lambda e: e.signal_score.overall, reverse=True)
    total = len(active)

    for i, exp in enumerate(active):
        if exp.id == experiment_id:
            return (i + 1, total)

    # Experiment not in active list (killed) — return last position
    return (total + 1, total)
