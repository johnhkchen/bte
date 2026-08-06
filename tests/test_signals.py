"""Tests for signal recording and retrieval."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta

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
    Signal,
    SignalSource,
    SignalType,
)
from bte.modules.signal_evaluator.experiments import create_experiment
from bte.modules.signal_evaluator.signals import list_signals, record_signal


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
        user_language=["tedious"],
        frequency=Score(value=0.9, reasoning="daily"),
        intensity=Score(value=0.8, reasoning="high"),
        current_solutions=[],
        willingness_to_pay=Estimate(
            low=20, mid=50, high=100, unit="USD/month", reasoning="est"
        ),
        persona=Persona(role="photographer", industry="photography", description="freelance"),
        channels=[Channel(name="Reddit", type="community")],
        evidence=[],
    )
    store_model(conn, "pain_points", pp)
    return pp


def _make_experiment(conn: sqlite3.Connection, pp_id: str = "PP-001") -> Experiment:
    """Create a pain point and experiment, return the experiment."""
    _make_pain_point(conn, pp_id)
    return create_experiment(
        conn,
        pp_id,
        [KillCriteria(description="test", metric="x", threshold=0, timeframe_days=14)],
    )


class TestRecordSignal:
    def test_record_signal(self):
        conn = _make_conn()
        exp = _make_experiment(conn)

        sig = record_signal(
            conn,
            experiment_id=exp.id,
            source=SignalSource.OPERATOR_ANNOTATION,
            signal_type=SignalType.DEMAND,
            value={"signup_count": 5},
            raw_evidence="5 people signed up in the first day",
        )

        assert sig.id == "SIG-001"
        assert sig.experiment_id == exp.id
        assert sig.source == SignalSource.OPERATOR_ANNOTATION
        assert sig.type == SignalType.DEMAND
        assert sig.value == {"signup_count": 5}
        assert sig.raw_evidence == "5 people signed up in the first day"

        # Verify persisted
        reloaded = load_model(conn, "signals", "SIG-001", Signal)
        assert reloaded is not None
        assert reloaded.experiment_id == exp.id

    def test_sequential_ids(self):
        conn = _make_conn()
        exp = _make_experiment(conn)

        s1 = record_signal(
            conn, exp.id, SignalSource.OPERATOR_ANNOTATION, SignalType.DEMAND,
            {"count": 1}, "first",
        )
        s2 = record_signal(
            conn, exp.id, SignalSource.MVE_ANALYTICS, SignalType.ENGAGEMENT,
            {"count": 2}, "second",
        )
        s3 = record_signal(
            conn, exp.id, SignalSource.CONVERSATION, SignalType.WILLINGNESS_TO_PAY,
            {"count": 3}, "third",
        )

        assert s1.id == "SIG-001"
        assert s2.id == "SIG-002"
        assert s3.id == "SIG-003"

    def test_experiment_not_found(self):
        conn = _make_conn()
        with pytest.raises(ValueError, match="Experiment not found"):
            record_signal(
                conn, "EXP-999", SignalSource.OPERATOR_ANNOTATION,
                SignalType.DEMAND, {}, "test",
            )


class TestListSignals:
    def test_list_by_experiment(self):
        conn = _make_conn()
        _make_pain_point(conn, "PP-001")
        _make_pain_point(conn, "PP-002")
        exp1 = create_experiment(
            conn, "PP-001",
            [KillCriteria(description="t", metric="x", threshold=0, timeframe_days=14)],
        )
        exp2 = create_experiment(
            conn, "PP-002",
            [KillCriteria(description="t", metric="x", threshold=0, timeframe_days=14)],
        )

        record_signal(conn, exp1.id, SignalSource.OPERATOR_ANNOTATION, SignalType.DEMAND, {}, "a")
        record_signal(conn, exp2.id, SignalSource.OPERATOR_ANNOTATION, SignalType.DEMAND, {}, "b")
        record_signal(conn, exp1.id, SignalSource.MVE_ANALYTICS, SignalType.ENGAGEMENT, {}, "c")

        signals_exp1 = list_signals(conn, exp1.id)
        assert len(signals_exp1) == 2
        assert all(s.experiment_id == exp1.id for s in signals_exp1)

        signals_exp2 = list_signals(conn, exp2.id)
        assert len(signals_exp2) == 1
        assert signals_exp2[0].experiment_id == exp2.id

    def test_filter_by_source(self):
        conn = _make_conn()
        exp = _make_experiment(conn)

        record_signal(conn, exp.id, SignalSource.OPERATOR_ANNOTATION, SignalType.DEMAND, {}, "a")
        record_signal(conn, exp.id, SignalSource.MVE_ANALYTICS, SignalType.DEMAND, {}, "b")
        record_signal(conn, exp.id, SignalSource.OPERATOR_ANNOTATION, SignalType.ENGAGEMENT, {}, "c")

        filtered = list_signals(conn, exp.id, source=SignalSource.OPERATOR_ANNOTATION)
        assert len(filtered) == 2
        assert all(s.source == SignalSource.OPERATOR_ANNOTATION for s in filtered)

        filtered_mve = list_signals(conn, exp.id, source=SignalSource.MVE_ANALYTICS)
        assert len(filtered_mve) == 1

    def test_filter_by_type(self):
        conn = _make_conn()
        exp = _make_experiment(conn)

        record_signal(conn, exp.id, SignalSource.OPERATOR_ANNOTATION, SignalType.DEMAND, {}, "a")
        record_signal(conn, exp.id, SignalSource.OPERATOR_ANNOTATION, SignalType.ENGAGEMENT, {}, "b")
        record_signal(conn, exp.id, SignalSource.MVE_ANALYTICS, SignalType.DEMAND, {}, "c")

        demand_only = list_signals(conn, exp.id, signal_type=SignalType.DEMAND)
        assert len(demand_only) == 2
        assert all(s.type == SignalType.DEMAND for s in demand_only)

    def test_filter_by_time_range(self):
        conn = _make_conn()
        exp = _make_experiment(conn)

        now = datetime.now()
        past = now - timedelta(hours=2)
        future = now + timedelta(hours=2)

        # Create signals with explicit timestamps
        sig1 = record_signal(
            conn, exp.id, SignalSource.OPERATOR_ANNOTATION, SignalType.DEMAND,
            {}, "old signal",
        )
        sig2 = record_signal(
            conn, exp.id, SignalSource.OPERATOR_ANNOTATION, SignalType.DEMAND,
            {}, "new signal",
        )

        # Both signals should be within a reasonable time range
        all_signals = list_signals(conn, exp.id, after=past, before=future)
        assert len(all_signals) == 2

        # Filtering with a future 'after' should return nothing
        far_future = now + timedelta(days=1)
        none_signals = list_signals(conn, exp.id, after=far_future)
        assert len(none_signals) == 0

        # Filtering with a past 'before' should return nothing
        far_past = now - timedelta(days=1)
        none_signals2 = list_signals(conn, exp.id, before=far_past)
        assert len(none_signals2) == 0

    def test_combined_filters(self):
        conn = _make_conn()
        exp = _make_experiment(conn)

        now = datetime.now()
        past = now - timedelta(hours=1)
        future = now + timedelta(hours=1)

        record_signal(conn, exp.id, SignalSource.OPERATOR_ANNOTATION, SignalType.DEMAND, {}, "a")
        record_signal(conn, exp.id, SignalSource.OPERATOR_ANNOTATION, SignalType.ENGAGEMENT, {}, "b")
        record_signal(conn, exp.id, SignalSource.MVE_ANALYTICS, SignalType.DEMAND, {}, "c")

        # Filter: operator_annotation + demand + time range
        filtered = list_signals(
            conn, exp.id,
            source=SignalSource.OPERATOR_ANNOTATION,
            signal_type=SignalType.DEMAND,
            after=past,
            before=future,
        )
        assert len(filtered) == 1
        assert filtered[0].source == SignalSource.OPERATOR_ANNOTATION
        assert filtered[0].type == SignalType.DEMAND

    def test_list_empty(self):
        conn = _make_conn()
        exp = _make_experiment(conn)

        signals = list_signals(conn, exp.id)
        assert signals == []
