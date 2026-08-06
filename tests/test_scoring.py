"""Tests for composite scoring engine and trajectory computation."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta

import pytest

from bte.core.db import init_db, store_model
from bte.core.models import (
    Channel,
    CompositeScore,
    Estimate,
    ExperimentStage,
    KillCriteria,
    PainPoint,
    Persona,
    Score,
    SignalSource,
    SignalTrajectory,
    SignalType,
)
from bte.modules.signal_evaluator.experiments import (
    create_experiment,
    update_experiment_stage,
)
from bte.modules.signal_evaluator.models import ScoreSnapshot
from bte.modules.signal_evaluator.scoring import (
    _compute_dimension_score,
    _compute_trajectory,
    _normalize_signal_value,
    get_latest_snapshot,
    list_snapshots,
    score_all_active,
    score_experiment,
)
from bte.modules.signal_evaluator.signals import record_signal


def _make_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    init_db(conn)
    return conn


def _make_pain_point(conn: sqlite3.Connection, pp_id: str = "PP-001") -> None:
    pp = PainPoint(
        id=pp_id,
        domain_candidate_id="cand-001",
        description="Manual photo culling takes hours",
        user_language=["tedious"],
        frequency=Score(value=0.9, reasoning="daily"),
        intensity=Score(value=0.8, reasoning="high"),
        current_solutions=[],
        willingness_to_pay=Estimate(
            low=20, mid=50, high=100, unit="USD/month", reasoning="est"
        ),
        persona=Persona(
            role="photographer", industry="photography", description="freelance"
        ),
        channels=[Channel(name="Reddit", type="community")],
        evidence=[],
    )
    store_model(conn, "pain_points", pp)


def _make_experiment(conn: sqlite3.Connection, pp_id: str = "PP-001") -> str:
    """Create pain point + experiment, return experiment ID."""
    _make_pain_point(conn, pp_id)
    exp = create_experiment(
        conn,
        pp_id,
        [KillCriteria(description="test", metric="x", threshold=0, timeframe_days=14)],
    )
    return exp.id


# --- Normalization tests ---


class TestNormalization:
    def test_single_bool_true(self):
        assert _normalize_signal_value({"offered_to_pay": True}, {}) == 1.0

    def test_single_bool_false(self):
        assert _normalize_signal_value({"offered_to_pay": False}, {}) == 0.0

    def test_single_rate(self):
        result = _normalize_signal_value({"conversion_rate": 0.35}, {})
        assert result == pytest.approx(0.35)

    def test_single_rate_zero(self):
        result = _normalize_signal_value({"rate": 0.0}, {})
        assert result == pytest.approx(0.0)

    def test_single_rate_one(self):
        result = _normalize_signal_value({"rate": 1.0}, {})
        assert result == pytest.approx(1.0)

    def test_single_count(self):
        # 10 out of default cap 20 = 0.5
        result = _normalize_signal_value({"signup_count": 10}, {"default": 20.0})
        assert result == pytest.approx(0.5)

    def test_count_at_cap(self):
        result = _normalize_signal_value({"signup_count": 20}, {"default": 20.0})
        assert result == pytest.approx(1.0)

    def test_count_above_cap(self):
        result = _normalize_signal_value({"signup_count": 50}, {"default": 20.0})
        assert result == pytest.approx(1.0)

    def test_multiple_numerics(self):
        # avg(10, 30) = 20, 20/20 = 1.0
        result = _normalize_signal_value(
            {"views": 10, "clicks": 30}, {"default": 20.0}
        )
        assert result == pytest.approx(1.0)

    def test_empty_value(self):
        assert _normalize_signal_value({}, {}) == pytest.approx(0.5)

    def test_non_numeric_value(self):
        assert _normalize_signal_value({"note": "interesting"}, {}) == pytest.approx(
            0.5
        )

    def test_mixed_bool_and_numeric(self):
        # bool is ignored when numerics present (bool not added to numerics list)
        result = _normalize_signal_value(
            {"offered": True, "amount": 10}, {"default": 20.0}
        )
        assert result == pytest.approx(0.5)  # 10/20 = 0.5


# --- Dimension scoring tests ---


class TestDimensionScoring:
    def test_no_signals(self):
        assert _compute_dimension_score([], {}) == 0.0

    def test_single_signal(self):
        conn = _make_conn()
        exp_id = _make_experiment(conn)
        sig = record_signal(
            conn,
            exp_id,
            SignalSource.OPERATOR_ANNOTATION,
            SignalType.DEMAND,
            {"signup_count": 10},
            "10 signups",
        )
        score = _compute_dimension_score([sig], {"default": 20.0})
        assert score == pytest.approx(0.5)

    def test_multiple_signals_averaged(self):
        conn = _make_conn()
        exp_id = _make_experiment(conn)
        s1 = record_signal(
            conn,
            exp_id,
            SignalSource.OPERATOR_ANNOTATION,
            SignalType.DEMAND,
            {"count": 10},
            "first",
        )
        s2 = record_signal(
            conn,
            exp_id,
            SignalSource.MVE_ANALYTICS,
            SignalType.DEMAND,
            {"count": 20},
            "second",
        )
        # normalized: 10/20=0.5, 20/20=1.0, avg=0.75
        score = _compute_dimension_score([s1, s2], {"default": 20.0})
        assert score == pytest.approx(0.75)


# --- Composite scoring tests ---


class TestCompositeScoring:
    def test_experiment_with_known_signals(self):
        conn = _make_conn()
        exp_id = _make_experiment(conn)

        # Record one signal per dimension with known values
        record_signal(
            conn, exp_id, SignalSource.OPERATOR_ANNOTATION, SignalType.DEMAND,
            {"count": 10}, "demand signal",
        )
        record_signal(
            conn, exp_id, SignalSource.MVE_ANALYTICS, SignalType.ENGAGEMENT,
            {"rate": 0.8}, "engagement signal",
        )
        record_signal(
            conn, exp_id, SignalSource.CONVERSATION, SignalType.WILLINGNESS_TO_PAY,
            {"offered_to_pay": True}, "wtp signal",
        )
        record_signal(
            conn, exp_id, SignalSource.OPERATOR_ANNOTATION, SignalType.ORGANIC_GROWTH,
            {"referrals": 5}, "growth signal",
        )

        result = score_experiment(conn, exp_id, normalization_caps={"default": 20.0})

        # demand: 10/20 = 0.5
        assert result.experiment.signal_score.demand == pytest.approx(0.5)
        # engagement: 0.8 (rate)
        assert result.experiment.signal_score.engagement == pytest.approx(0.8)
        # wtp: 1.0 (bool true)
        assert result.experiment.signal_score.willingness_to_pay == pytest.approx(1.0)
        # organic: 5/20 = 0.25
        assert result.experiment.signal_score.organic_growth == pytest.approx(0.25)
        # overall: (0.5 + 0.8 + 1.0 + 0.25) / 4 = 0.6375
        assert result.experiment.signal_score.overall == pytest.approx(0.6375)

    def test_experiment_no_signals(self):
        conn = _make_conn()
        exp_id = _make_experiment(conn)

        result = score_experiment(conn, exp_id)

        assert result.experiment.signal_score.demand == 0.0
        assert result.experiment.signal_score.engagement == 0.0
        assert result.experiment.signal_score.willingness_to_pay == 0.0
        assert result.experiment.signal_score.organic_growth == 0.0
        assert result.experiment.signal_score.overall == 0.0

    def test_scoring_updates_experiment(self):
        conn = _make_conn()
        exp_id = _make_experiment(conn)
        record_signal(
            conn, exp_id, SignalSource.OPERATOR_ANNOTATION, SignalType.DEMAND,
            {"count": 10}, "signal",
        )

        result = score_experiment(conn, exp_id, normalization_caps={"default": 20.0})

        # Reload from DB to verify persistence
        from bte.modules.signal_evaluator.experiments import get_experiment

        reloaded = get_experiment(conn, exp_id)
        assert reloaded.signal_score.demand == pytest.approx(0.5)
        assert reloaded.signal_score.overall == pytest.approx(
            result.experiment.signal_score.overall
        )

    def test_scoring_creates_snapshot(self):
        conn = _make_conn()
        exp_id = _make_experiment(conn)
        record_signal(
            conn, exp_id, SignalSource.OPERATOR_ANNOTATION, SignalType.DEMAND,
            {"count": 10}, "signal",
        )

        result = score_experiment(conn, exp_id, normalization_caps={"default": 20.0})

        assert result.snapshot.id == "SNAP-001"
        assert result.snapshot.experiment_id == exp_id
        assert result.snapshot.scores.demand == pytest.approx(0.5)
        assert result.snapshot.signal_count == 1


# --- Weight configuration tests ---


class TestWeightConfiguration:
    def test_equal_weights(self):
        conn = _make_conn()
        exp_id = _make_experiment(conn)
        record_signal(
            conn, exp_id, SignalSource.OPERATOR_ANNOTATION, SignalType.DEMAND,
            {"count": 20}, "demand",
        )
        record_signal(
            conn, exp_id, SignalSource.OPERATOR_ANNOTATION, SignalType.ENGAGEMENT,
            {"rate": 0.0}, "engagement",
        )

        result = score_experiment(conn, exp_id, normalization_caps={"default": 20.0})

        # demand=1.0, engagement=0.0, wtp=0.0, organic=0.0
        # overall = 0.25*1.0 + 0.25*0.0 + 0.25*0.0 + 0.25*0.0 = 0.25
        assert result.experiment.signal_score.overall == pytest.approx(0.25)

    def test_custom_weights_favor_demand(self):
        conn = _make_conn()
        exp_id = _make_experiment(conn)
        record_signal(
            conn, exp_id, SignalSource.OPERATOR_ANNOTATION, SignalType.DEMAND,
            {"count": 20}, "demand",
        )

        weights = {
            "demand": 0.7,
            "engagement": 0.1,
            "willingness_to_pay": 0.1,
            "organic_growth": 0.1,
        }
        result = score_experiment(
            conn, exp_id, weights=weights, normalization_caps={"default": 20.0}
        )

        # demand=1.0, all others=0.0
        # overall = 0.7*1.0 = 0.7
        assert result.experiment.signal_score.overall == pytest.approx(0.7)

    def test_weights_must_sum_to_one(self):
        conn = _make_conn()
        exp_id = _make_experiment(conn)

        bad_weights = {"demand": 0.5, "engagement": 0.5, "willingness_to_pay": 0.5, "organic_growth": 0.5}
        with pytest.raises(ValueError, match="Weights must sum to 1.0"):
            score_experiment(conn, exp_id, weights=bad_weights)


# --- Trajectory tests ---


class TestTrajectory:
    def test_rising(self):
        previous = ScoreSnapshot(
            id="SNAP-001",
            experiment_id="EXP-001",
            scores=CompositeScore(overall=0.3),
            signal_count=1,
        )
        result = _compute_trajectory(0.5, previous, 0.05)
        assert result == SignalTrajectory.RISING

    def test_declining(self):
        previous = ScoreSnapshot(
            id="SNAP-001",
            experiment_id="EXP-001",
            scores=CompositeScore(overall=0.5),
            signal_count=1,
        )
        result = _compute_trajectory(0.3, previous, 0.05)
        assert result == SignalTrajectory.DECLINING

    def test_flat(self):
        previous = ScoreSnapshot(
            id="SNAP-001",
            experiment_id="EXP-001",
            scores=CompositeScore(overall=0.5),
            signal_count=1,
        )
        result = _compute_trajectory(0.52, previous, 0.05)
        assert result == SignalTrajectory.FLAT

    def test_no_previous_snapshot(self):
        result = _compute_trajectory(0.5, None, 0.05)
        assert result == SignalTrajectory.FLAT

    def test_trajectory_updates_experiment(self):
        conn = _make_conn()
        exp_id = _make_experiment(conn)

        # First scoring — no previous, trajectory stays flat
        record_signal(
            conn, exp_id, SignalSource.OPERATOR_ANNOTATION, SignalType.DEMAND,
            {"count": 5}, "initial",
        )
        result1 = score_experiment(conn, exp_id, normalization_caps={"default": 20.0})
        assert result1.experiment.signal_trajectory == SignalTrajectory.FLAT

        # Add more signals, score again — should rise
        record_signal(
            conn, exp_id, SignalSource.OPERATOR_ANNOTATION, SignalType.DEMAND,
            {"count": 20}, "surge",
        )
        record_signal(
            conn, exp_id, SignalSource.OPERATOR_ANNOTATION, SignalType.ENGAGEMENT,
            {"rate": 0.9}, "high engagement",
        )
        record_signal(
            conn, exp_id, SignalSource.CONVERSATION, SignalType.WILLINGNESS_TO_PAY,
            {"offered_to_pay": True}, "wtp",
        )
        result2 = score_experiment(conn, exp_id, normalization_caps={"default": 20.0})
        assert result2.experiment.signal_trajectory == SignalTrajectory.RISING


# --- Score snapshot tests ---


class TestScoreSnapshots:
    def test_snapshot_sequential_ids(self):
        conn = _make_conn()
        exp_id = _make_experiment(conn)
        record_signal(
            conn, exp_id, SignalSource.OPERATOR_ANNOTATION, SignalType.DEMAND,
            {"count": 5}, "signal",
        )

        r1 = score_experiment(conn, exp_id, normalization_caps={"default": 20.0})
        r2 = score_experiment(conn, exp_id, normalization_caps={"default": 20.0})

        assert r1.snapshot.id == "SNAP-001"
        assert r2.snapshot.id == "SNAP-002"

    def test_list_snapshots_by_experiment(self):
        conn = _make_conn()
        exp1_id = _make_experiment(conn, "PP-001")
        _make_pain_point(conn, "PP-002")
        exp2 = create_experiment(
            conn, "PP-002",
            [KillCriteria(description="t", metric="x", threshold=0, timeframe_days=14)],
        )

        record_signal(
            conn, exp1_id, SignalSource.OPERATOR_ANNOTATION, SignalType.DEMAND,
            {"count": 5}, "a",
        )
        record_signal(
            conn, exp2.id, SignalSource.OPERATOR_ANNOTATION, SignalType.DEMAND,
            {"count": 10}, "b",
        )

        score_experiment(conn, exp1_id, normalization_caps={"default": 20.0})
        score_experiment(conn, exp2.id, normalization_caps={"default": 20.0})

        snaps1 = list_snapshots(conn, exp1_id)
        assert len(snaps1) == 1
        assert snaps1[0].experiment_id == exp1_id

        snaps2 = list_snapshots(conn, exp2.id)
        assert len(snaps2) == 1
        assert snaps2[0].experiment_id == exp2.id

    def test_get_latest_snapshot(self):
        conn = _make_conn()
        exp_id = _make_experiment(conn)
        record_signal(
            conn, exp_id, SignalSource.OPERATOR_ANNOTATION, SignalType.DEMAND,
            {"count": 5}, "signal",
        )

        score_experiment(conn, exp_id, normalization_caps={"default": 20.0})
        score_experiment(conn, exp_id, normalization_caps={"default": 20.0})

        latest = get_latest_snapshot(conn, exp_id)
        assert latest is not None
        assert latest.id == "SNAP-002"

    def test_no_snapshots(self):
        conn = _make_conn()
        _make_experiment(conn)
        assert get_latest_snapshot(conn, "EXP-001") is None


# --- Batch scoring tests ---


class TestBatchScoring:
    def test_scores_all_non_killed(self):
        conn = _make_conn()
        _make_experiment(conn, "PP-001")
        _make_pain_point(conn, "PP-002")
        create_experiment(
            conn, "PP-002",
            [KillCriteria(description="t", metric="x", threshold=0, timeframe_days=14)],
        )
        _make_pain_point(conn, "PP-003")
        create_experiment(
            conn, "PP-003",
            [KillCriteria(description="t", metric="x", threshold=0, timeframe_days=14)],
        )

        # Kill EXP-003
        update_experiment_stage(conn, "EXP-003", ExperimentStage.KILLED, "no traction")

        results = score_all_active(conn)
        assert len(results) == 2
        scored_ids = {r.experiment.id for r in results}
        assert "EXP-001" in scored_ids
        assert "EXP-002" in scored_ids
        assert "EXP-003" not in scored_ids

    def test_empty_experiments(self):
        conn = _make_conn()
        results = score_all_active(conn)
        assert results == []
