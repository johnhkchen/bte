"""Composite scoring engine and trajectory computation.

Stateless functions for computing per-dimension and overall experiment scores
from recorded signals, storing score snapshots, and classifying trajectory.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime
from typing import Any

from bte.core.db import list_models, store_model
from bte.core.models import (
    CompositeScore,
    ExperimentStage,
    Signal,
    SignalTrajectory,
)
from bte.modules.signal_evaluator.experiments import get_experiment, list_experiments
from bte.modules.signal_evaluator.models import (
    DEFAULT_CAPS,
    DEFAULT_SENSITIVITY,
    DEFAULT_WEIGHTS,
    ScoreSnapshot,
    ScoringResult,
)
from bte.modules.signal_evaluator.signals import list_signals


def score_experiment(
    conn: sqlite3.Connection,
    experiment_id: str,
    *,
    weights: dict[str, float] | None = None,
    normalization_caps: dict[str, float] | None = None,
    sensitivity: float = DEFAULT_SENSITIVITY,
) -> ScoringResult:
    """Compute a CompositeScore for an experiment from all its signals.

    Normalizes raw signals, aggregates per dimension, applies weights,
    computes trajectory from previous snapshot, and persists everything.

    Args:
        conn: Database connection.
        experiment_id: Experiment to score.
        weights: Dimension weights (must sum to 1.0). Defaults to equal weights.
        normalization_caps: Caps for count normalization. Defaults to DEFAULT_CAPS.
        sensitivity: Minimum score delta to classify as rising/declining.

    Returns:
        ScoringResult with updated experiment and new snapshot.

    Raises:
        ValueError: If experiment not found or weights don't sum to ~1.0.
    """
    w = weights or DEFAULT_WEIGHTS
    caps = normalization_caps or DEFAULT_CAPS

    if abs(sum(w.values()) - 1.0) > 1e-6:
        raise ValueError(f"Weights must sum to 1.0, got {sum(w.values()):.6f}")

    experiment = get_experiment(conn, experiment_id)
    signals = list_signals(conn, experiment_id)

    # Group signals by dimension
    by_dimension: dict[str, list[Signal]] = {
        "demand": [],
        "engagement": [],
        "willingness_to_pay": [],
        "organic_growth": [],
    }
    for sig in signals:
        key = sig.type.value
        if key in by_dimension:
            by_dimension[key].append(sig)

    # Compute per-dimension scores
    demand = _compute_dimension_score(by_dimension["demand"], caps)
    engagement = _compute_dimension_score(by_dimension["engagement"], caps)
    wtp = _compute_dimension_score(by_dimension["willingness_to_pay"], caps)
    organic = _compute_dimension_score(by_dimension["organic_growth"], caps)

    # Weighted overall
    overall = (
        w.get("demand", 0.0) * demand
        + w.get("engagement", 0.0) * engagement
        + w.get("willingness_to_pay", 0.0) * wtp
        + w.get("organic_growth", 0.0) * organic
    )

    composite = CompositeScore(
        demand=demand,
        engagement=engagement,
        willingness_to_pay=wtp,
        organic_growth=organic,
        overall=overall,
    )

    # Trajectory
    previous = get_latest_snapshot(conn, experiment_id)
    trajectory = _compute_trajectory(overall, previous, sensitivity)

    # Update experiment
    experiment.signal_score = composite
    experiment.signal_trajectory = trajectory
    store_model(conn, "experiments", experiment)

    # Store snapshot
    snapshot = ScoreSnapshot(
        id=_next_snapshot_id(conn),
        experiment_id=experiment_id,
        scored_at=datetime.now(),
        scores=composite,
        signal_count=len(signals),
    )
    store_model(conn, "score_snapshots", snapshot)

    return ScoringResult(experiment=experiment, snapshot=snapshot)


def score_all_active(
    conn: sqlite3.Connection,
    *,
    weights: dict[str, float] | None = None,
    normalization_caps: dict[str, float] | None = None,
    sensitivity: float = DEFAULT_SENSITIVITY,
) -> list[ScoringResult]:
    """Score all active (non-killed) experiments.

    Returns a list of ScoringResult, one per active experiment.
    """
    experiments = list_experiments(conn)
    results = []
    for exp in experiments:
        if exp.stage != ExperimentStage.KILLED:
            result = score_experiment(
                conn,
                exp.id,
                weights=weights,
                normalization_caps=normalization_caps,
                sensitivity=sensitivity,
            )
            results.append(result)
    return results


def list_snapshots(
    conn: sqlite3.Connection,
    experiment_id: str,
) -> list[ScoreSnapshot]:
    """List all score snapshots for an experiment, newest first."""
    all_snapshots = list_models(conn, "score_snapshots", ScoreSnapshot)
    result = [s for s in all_snapshots if s.experiment_id == experiment_id]
    result.sort(key=lambda s: s.scored_at, reverse=True)
    return result


def get_latest_snapshot(
    conn: sqlite3.Connection,
    experiment_id: str,
) -> ScoreSnapshot | None:
    """Get the most recent score snapshot for an experiment."""
    snapshots = list_snapshots(conn, experiment_id)
    return snapshots[0] if snapshots else None


def _normalize_signal_value(value: dict[str, Any], caps: dict[str, float]) -> float:
    """Normalize a signal's value dict to a 0.0–1.0 float.

    Shape-based detection:
    - Single bool → 1.0 / 0.0
    - Single numeric in [0, 1] → use directly (rate)
    - Single numeric > 1 → min(value / cap, 1.0) (count)
    - Multiple numerics → average, then normalize
    - No extractable numeric → 0.5 (signal exists, can't quantify)
    """
    if not value:
        return 0.5

    # Extract numeric and boolean values
    numerics: list[float] = []
    booleans: list[bool] = []

    for v in value.values():
        if isinstance(v, bool):
            booleans.append(v)
        elif isinstance(v, (int, float)):
            numerics.append(float(v))

    # Pure boolean signal
    if booleans and not numerics:
        return 1.0 if any(booleans) else 0.0

    # No extractable values
    if not numerics:
        return 0.5

    # Average numerics first
    avg = sum(numerics) / len(numerics)

    # Rate (already in [0, 1])
    if 0.0 <= avg <= 1.0:
        return avg

    # Count (needs cap normalization)
    cap = caps.get("default", 20.0)
    return min(avg / cap, 1.0)


def _compute_dimension_score(
    signals: list[Signal], caps: dict[str, float]
) -> float:
    """Compute a 0.0–1.0 score for a dimension from its signals."""
    if not signals:
        return 0.0
    normalized = [_normalize_signal_value(s.value, caps) for s in signals]
    return sum(normalized) / len(normalized)


def _compute_trajectory(
    current_overall: float,
    previous_snapshot: ScoreSnapshot | None,
    sensitivity: float,
) -> SignalTrajectory:
    """Classify trajectory by comparing current score to previous snapshot."""
    if previous_snapshot is None:
        return SignalTrajectory.FLAT

    delta = current_overall - previous_snapshot.scores.overall
    if delta > sensitivity:
        return SignalTrajectory.RISING
    if delta < -sensitivity:
        return SignalTrajectory.DECLINING
    return SignalTrajectory.FLAT


def _next_snapshot_id(conn: sqlite3.Connection) -> str:
    """Generate the next sequential snapshot ID (SNAP-001, SNAP-002, ...)."""
    snapshots = list_models(conn, "score_snapshots", ScoreSnapshot)
    if not snapshots:
        return "SNAP-001"

    max_num = 0
    for snap in snapshots:
        if snap.id.startswith("SNAP-"):
            try:
                num = int(snap.id[5:])
                max_num = max(max_num, num)
            except ValueError:
                continue
    return f"SNAP-{max_num + 1:03d}"
