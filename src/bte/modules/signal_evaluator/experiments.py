"""Experiment lifecycle management.

Stateless functions for creating, retrieving, updating, and filtering
experiments. All persistence through core/db.py.
"""

from __future__ import annotations

import sqlite3

from bte.core.db import list_models, load_model, store_model
from bte.core.models import (
    Experiment,
    ExperimentStage,
    KillCriteria,
    PainPoint,
    StageTransition,
)

VALID_TRANSITIONS: dict[ExperimentStage, set[ExperimentStage]] = {
    ExperimentStage.MVE: {ExperimentStage.PROTOTYPE, ExperimentStage.KILLED},
    ExperimentStage.PROTOTYPE: {ExperimentStage.PRODUCT, ExperimentStage.KILLED},
    ExperimentStage.PRODUCT: {ExperimentStage.KILLED},
    ExperimentStage.KILLED: set(),
}


def create_experiment(
    conn: sqlite3.Connection,
    pain_point_id: str,
    kill_criteria: list[KillCriteria],
) -> Experiment:
    """Create an experiment from a pain point ID with kill criteria.

    Raises ValueError if the pain point does not exist.
    """
    pain_point = load_model(conn, "pain_points", pain_point_id, PainPoint)
    if pain_point is None:
        raise ValueError(f"Pain point not found: {pain_point_id}")

    experiment = Experiment(
        id=_next_experiment_id(conn),
        pain_point_id=pain_point_id,
        kill_criteria=kill_criteria,
    )
    store_model(conn, "experiments", experiment)
    return experiment


def get_experiment(conn: sqlite3.Connection, experiment_id: str) -> Experiment:
    """Retrieve an experiment by ID.

    Raises ValueError if not found.
    """
    experiment = load_model(conn, "experiments", experiment_id, Experiment)
    if experiment is None:
        raise ValueError(f"Experiment not found: {experiment_id}")
    return experiment


def list_experiments(
    conn: sqlite3.Connection,
    *,
    stage: ExperimentStage | None = None,
) -> list[Experiment]:
    """List all experiments, optionally filtered by stage.

    Returns experiments ordered by created_at descending (newest first).
    """
    experiments = list_models(conn, "experiments", Experiment)
    if stage is not None:
        experiments = [e for e in experiments if e.stage == stage]
    experiments.sort(key=lambda e: e.created_at, reverse=True)
    return experiments


def update_experiment_stage(
    conn: sqlite3.Connection,
    experiment_id: str,
    new_stage: ExperimentStage,
    reason: str,
) -> Experiment:
    """Transition an experiment to a new stage.

    Validates the transition is allowed, appends a StageTransition record,
    and persists the updated experiment.

    Raises ValueError if the experiment is not found or the transition is invalid.
    """
    experiment = get_experiment(conn, experiment_id)

    allowed = VALID_TRANSITIONS.get(experiment.stage, set())
    if new_stage not in allowed:
        raise ValueError(
            f"Invalid stage transition: {experiment.stage.value} → {new_stage.value}"
        )

    transition = StageTransition(
        from_stage=experiment.stage,
        to_stage=new_stage,
        reason=reason,
    )
    experiment.stage_transitions.append(transition)
    experiment.stage = new_stage
    store_model(conn, "experiments", experiment)
    return experiment


def _next_experiment_id(conn: sqlite3.Connection) -> str:
    """Generate the next sequential experiment ID (EXP-001, EXP-002, ...)."""
    experiments = list_models(conn, "experiments", Experiment)
    if not experiments:
        return "EXP-001"

    max_num = 0
    for exp in experiments:
        if exp.id.startswith("EXP-"):
            try:
                num = int(exp.id[4:])
                max_num = max(max_num, num)
            except ValueError:
                continue
    return f"EXP-{max_num + 1:03d}"
