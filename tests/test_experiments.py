"""Tests for experiment lifecycle management."""

from __future__ import annotations

import sqlite3

import pytest

from bte.core.db import init_db, load_model, store_model
from bte.core.models import (
    Channel,
    Estimate,
    Experiment,
    ExperimentStage,
    KillCriteria,
    PainPoint,
    Persona,
    Score,
)
from bte.modules.signal_evaluator.experiments import (
    create_experiment,
    get_experiment,
    list_experiments,
    update_experiment_stage,
)


def _make_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    init_db(conn)
    return conn


def _make_pain_point(conn: sqlite3.Connection, pp_id: str = "PP-001") -> PainPoint:
    pp = PainPoint(
        id=pp_id,
        domain_candidate_id="cand-001",
        description="Manual photo culling takes hours",
        user_language=["tedious", "time-consuming"],
        frequency=Score(value=0.9, reasoning="daily task"),
        intensity=Score(value=0.8, reasoning="high frustration"),
        current_solutions=[],
        willingness_to_pay=Estimate(
            low=20, mid=50, high=100, unit="USD/month", reasoning="estimate"
        ),
        persona=Persona(role="photographer", industry="photography", description="freelance"),
        channels=[Channel(name="Reddit", type="community")],
        evidence=[],
    )
    store_model(conn, "pain_points", pp)
    return pp


def _default_kill_criteria() -> list[KillCriteria]:
    return [
        KillCriteria(
            description="No signups after 2 weeks",
            metric="signup_count",
            threshold=0,
            timeframe_days=14,
        )
    ]


class TestCreateExperiment:
    def test_create_from_pain_point(self):
        conn = _make_conn()
        _make_pain_point(conn)

        exp = create_experiment(conn, "PP-001", _default_kill_criteria())

        assert exp.id == "EXP-001"
        assert exp.pain_point_id == "PP-001"
        assert exp.stage == ExperimentStage.MVE
        assert len(exp.kill_criteria) == 1
        assert exp.stage_transitions == []

        # Verify persisted
        reloaded = load_model(conn, "experiments", "EXP-001", Experiment)
        assert reloaded is not None
        assert reloaded.pain_point_id == "PP-001"

    def test_sequential_ids(self):
        conn = _make_conn()
        _make_pain_point(conn, "PP-001")
        _make_pain_point(conn, "PP-002")
        _make_pain_point(conn, "PP-003")

        e1 = create_experiment(conn, "PP-001", _default_kill_criteria())
        e2 = create_experiment(conn, "PP-002", _default_kill_criteria())
        e3 = create_experiment(conn, "PP-003", _default_kill_criteria())

        assert e1.id == "EXP-001"
        assert e2.id == "EXP-002"
        assert e3.id == "EXP-003"

    def test_pain_point_not_found(self):
        conn = _make_conn()
        with pytest.raises(ValueError, match="Pain point not found"):
            create_experiment(conn, "PP-NONEXISTENT", _default_kill_criteria())

    def test_kill_criteria_stored(self):
        conn = _make_conn()
        _make_pain_point(conn)

        criteria = [
            KillCriteria(
                description="No signups",
                metric="signup_count",
                threshold=0,
                timeframe_days=14,
            ),
            KillCriteria(
                description="Low engagement",
                metric="avg_session_duration",
                threshold=10.0,
                timeframe_days=30,
            ),
        ]
        exp = create_experiment(conn, "PP-001", criteria)
        assert len(exp.kill_criteria) == 2

        reloaded = load_model(conn, "experiments", exp.id, Experiment)
        assert reloaded is not None
        assert len(reloaded.kill_criteria) == 2
        assert reloaded.kill_criteria[0].metric == "signup_count"
        assert reloaded.kill_criteria[1].metric == "avg_session_duration"


class TestGetExperiment:
    def test_get_existing(self):
        conn = _make_conn()
        _make_pain_point(conn)
        created = create_experiment(conn, "PP-001", _default_kill_criteria())

        fetched = get_experiment(conn, created.id)
        assert fetched.id == created.id
        assert fetched.pain_point_id == "PP-001"

    def test_get_not_found(self):
        conn = _make_conn()
        with pytest.raises(ValueError, match="Experiment not found"):
            get_experiment(conn, "EXP-999")


class TestListExperiments:
    def test_list_all(self):
        conn = _make_conn()
        _make_pain_point(conn, "PP-001")
        _make_pain_point(conn, "PP-002")
        create_experiment(conn, "PP-001", _default_kill_criteria())
        create_experiment(conn, "PP-002", _default_kill_criteria())

        experiments = list_experiments(conn)
        assert len(experiments) == 2

    def test_filter_by_stage(self):
        conn = _make_conn()
        _make_pain_point(conn, "PP-001")
        _make_pain_point(conn, "PP-002")
        create_experiment(conn, "PP-001", _default_kill_criteria())
        create_experiment(conn, "PP-002", _default_kill_criteria())

        # Kill one experiment
        update_experiment_stage(conn, "EXP-001", ExperimentStage.KILLED, "no traction")

        mve_only = list_experiments(conn, stage=ExperimentStage.MVE)
        assert len(mve_only) == 1
        assert mve_only[0].id == "EXP-002"

        killed_only = list_experiments(conn, stage=ExperimentStage.KILLED)
        assert len(killed_only) == 1
        assert killed_only[0].id == "EXP-001"

    def test_list_empty(self):
        conn = _make_conn()
        assert list_experiments(conn) == []


class TestUpdateExperimentStage:
    def test_mve_to_prototype(self):
        conn = _make_conn()
        _make_pain_point(conn)
        create_experiment(conn, "PP-001", _default_kill_criteria())

        updated = update_experiment_stage(
            conn, "EXP-001", ExperimentStage.PROTOTYPE, "strong signup signal"
        )
        assert updated.stage == ExperimentStage.PROTOTYPE
        assert len(updated.stage_transitions) == 1
        assert updated.stage_transitions[0].from_stage == ExperimentStage.MVE
        assert updated.stage_transitions[0].to_stage == ExperimentStage.PROTOTYPE
        assert updated.stage_transitions[0].reason == "strong signup signal"

    def test_prototype_to_product(self):
        conn = _make_conn()
        _make_pain_point(conn)
        create_experiment(conn, "PP-001", _default_kill_criteria())
        update_experiment_stage(conn, "EXP-001", ExperimentStage.PROTOTYPE, "validated")

        updated = update_experiment_stage(
            conn, "EXP-001", ExperimentStage.PRODUCT, "recurring revenue"
        )
        assert updated.stage == ExperimentStage.PRODUCT
        assert len(updated.stage_transitions) == 2

    def test_mve_to_killed(self):
        conn = _make_conn()
        _make_pain_point(conn)
        create_experiment(conn, "PP-001", _default_kill_criteria())

        updated = update_experiment_stage(
            conn, "EXP-001", ExperimentStage.KILLED, "kill criteria met"
        )
        assert updated.stage == ExperimentStage.KILLED

    def test_invalid_killed_to_mve(self):
        conn = _make_conn()
        _make_pain_point(conn)
        create_experiment(conn, "PP-001", _default_kill_criteria())
        update_experiment_stage(conn, "EXP-001", ExperimentStage.KILLED, "done")

        with pytest.raises(ValueError, match="Invalid stage transition"):
            update_experiment_stage(conn, "EXP-001", ExperimentStage.MVE, "resurrect")

    def test_invalid_backward_transition(self):
        conn = _make_conn()
        _make_pain_point(conn)
        create_experiment(conn, "PP-001", _default_kill_criteria())
        update_experiment_stage(conn, "EXP-001", ExperimentStage.PROTOTYPE, "advanced")

        with pytest.raises(ValueError, match="Invalid stage transition"):
            update_experiment_stage(conn, "EXP-001", ExperimentStage.MVE, "go back")

    def test_invalid_skip_transition(self):
        conn = _make_conn()
        _make_pain_point(conn)
        create_experiment(conn, "PP-001", _default_kill_criteria())

        with pytest.raises(ValueError, match="Invalid stage transition"):
            update_experiment_stage(conn, "EXP-001", ExperimentStage.PRODUCT, "skip ahead")

    def test_stage_transition_persisted(self):
        conn = _make_conn()
        _make_pain_point(conn)
        create_experiment(conn, "PP-001", _default_kill_criteria())
        update_experiment_stage(conn, "EXP-001", ExperimentStage.PROTOTYPE, "validated")

        reloaded = load_model(conn, "experiments", "EXP-001", Experiment)
        assert reloaded is not None
        assert reloaded.stage == ExperimentStage.PROTOTYPE
        assert len(reloaded.stage_transitions) == 1
        assert reloaded.stage_transitions[0].reason == "validated"

    def test_experiment_not_found(self):
        conn = _make_conn()
        with pytest.raises(ValueError, match="Experiment not found"):
            update_experiment_stage(conn, "EXP-999", ExperimentStage.KILLED, "bye")
