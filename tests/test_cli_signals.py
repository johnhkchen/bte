"""Tests for bte signals CLI commands."""

from __future__ import annotations

import sqlite3

from click.testing import CliRunner

from bte.cli.signals import signals
from bte.core.db import init_db, store_model
from bte.core.models import (
    Experiment,
    ExperimentStage,
    KillCriteria,
    PainPoint,
    Signal,
    SignalSource,
    SignalType,
)


def _make_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    init_db(conn)
    return conn


def _seed(conn: sqlite3.Connection) -> Experiment:
    """Create a pain point and experiment for signal tests."""
    from bte.core.models import Estimate, Evidence, Score, Persona

    pp = PainPoint(
        id="PP-001",
        domain_candidate_id="DC-001",
        description="Slow invoicing",
        user_language=["invoicing is painful"],
        frequency=Score(value=0.8, reasoning="daily"),
        intensity=Score(value=0.7, reasoning="high"),
        current_solutions=[],
        willingness_to_pay=Estimate(low=50, mid=200, high=500, unit="USD/mo", reasoning="est"),
        persona=Persona(
            role="accountant",
            industry="finance",
            description="handles invoices",
            budget_authority=True,
            technical_sophistication="low",
        ),
        channels=[],
        evidence=[Evidence(source="test", url="https://example.com", quote="quote")],
    )
    store_model(conn, "pain_points", pp)

    exp = Experiment(
        id="EXP-001",
        pain_point_id="PP-001",
        stage=ExperimentStage.MVE,
        kill_criteria=[
            KillCriteria(description="Min demand", metric="demand", threshold=0.2, timeframe_days=14),
        ],
    )
    store_model(conn, "experiments", exp)
    return exp


def _invoke(conn: sqlite3.Connection, args: list[str], input: str | None = None):
    from bte.core.config import BTEConfig

    runner = CliRunner()
    return runner.invoke(
        signals,
        args,
        obj={"conn": conn, "config": BTEConfig()},
        input=input,
        catch_exceptions=False,
    )


# --- record ---


def test_record_signal():
    conn = _make_conn()
    _seed(conn)

    # Interactive: "What happened?" + "Numeric value (enter to skip)"
    input_text = "User asked about pricing\n\n"
    result = _invoke(
        conn,
        ["record", "EXP-001", "--type", "demand"],
        input=input_text,
    )

    assert result.exit_code == 0
    assert "Recorded signal SIG-001" in result.output
    assert "demand" in result.output


def test_record_signal_with_all_options():
    conn = _make_conn()
    _seed(conn)

    input_text = "Signed up for trial\n5\n"
    result = _invoke(
        conn,
        ["record", "EXP-001", "--type", "engagement", "--source", "mve_analytics", "--evidence", "Trial signup log"],
        input=input_text,
    )

    assert result.exit_code == 0
    assert "Recorded signal SIG-001" in result.output
    assert "engagement" in result.output
    assert "mve_analytics" in result.output


def test_record_signal_missing_experiment():
    conn = _make_conn()

    input_text = "Something happened\n\n"
    result = _invoke(
        conn,
        ["record", "EXP-999", "--type", "demand"],
        input=input_text,
    )

    assert result.exit_code == 1
    assert "Error" in result.output


# --- list ---


def test_list_signals_empty():
    conn = _make_conn()
    _seed(conn)

    result = _invoke(conn, ["list", "EXP-001"])

    assert result.exit_code == 0
    assert "no results" in result.output


def test_list_signals_with_data():
    conn = _make_conn()
    _seed(conn)

    sig = Signal(
        id="SIG-001",
        experiment_id="EXP-001",
        source=SignalSource.OPERATOR_ANNOTATION,
        type=SignalType.DEMAND,
        value={"description": "inquiry"},
        raw_evidence="Got an inquiry about pricing",
    )
    store_model(conn, "signals", sig)

    result = _invoke(conn, ["list", "EXP-001"])

    assert result.exit_code == 0
    assert "SIG-001" in result.output
    assert "demand" in result.output


def test_list_signals_type_filter():
    conn = _make_conn()
    _seed(conn)

    sig1 = Signal(
        id="SIG-001",
        experiment_id="EXP-001",
        source=SignalSource.OPERATOR_ANNOTATION,
        type=SignalType.DEMAND,
        value={"description": "inquiry"},
        raw_evidence="demand signal",
    )
    sig2 = Signal(
        id="SIG-002",
        experiment_id="EXP-001",
        source=SignalSource.OPERATOR_ANNOTATION,
        type=SignalType.ENGAGEMENT,
        value={"description": "signup"},
        raw_evidence="engagement signal",
    )
    store_model(conn, "signals", sig1)
    store_model(conn, "signals", sig2)

    result = _invoke(conn, ["list", "EXP-001", "--type", "demand"])

    assert result.exit_code == 0
    assert "SIG-001" in result.output
    assert "SIG-002" not in result.output
