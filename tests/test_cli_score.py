"""Tests for bte score CLI command."""

from __future__ import annotations

import sqlite3

from click.testing import CliRunner

from bte.cli.score import score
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


def _seed(conn: sqlite3.Connection, num_experiments: int = 1) -> None:
    """Create pain point, experiments, and a signal per experiment."""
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

    for i in range(1, num_experiments + 1):
        exp = Experiment(
            id=f"EXP-{i:03d}",
            pain_point_id="PP-001",
            stage=ExperimentStage.MVE,
            kill_criteria=[
                KillCriteria(description="Min demand", metric="demand", threshold=0.2, timeframe_days=14),
            ],
        )
        store_model(conn, "experiments", exp)

        sig = Signal(
            id=f"SIG-{i:03d}",
            experiment_id=f"EXP-{i:03d}",
            source=SignalSource.OPERATOR_ANNOTATION,
            type=SignalType.DEMAND,
            value={"description": "inquiry", "numeric": 0.8},
            raw_evidence="Got an inquiry",
        )
        store_model(conn, "signals", sig)


def _invoke(conn: sqlite3.Connection, args: list[str]):
    from bte.core.config import BTEConfig

    runner = CliRunner()
    return runner.invoke(
        score,
        args,
        obj={"conn": conn, "config": BTEConfig()},
        catch_exceptions=False,
    )


def test_score_single():
    conn = _make_conn()
    _seed(conn)

    result = _invoke(conn, ["EXP-001"])

    assert result.exit_code == 0
    assert "Scored EXP-001" in result.output
    assert "Overall:" in result.output
    assert "Demand:" in result.output


def test_score_all():
    conn = _make_conn()
    _seed(conn, num_experiments=2)

    result = _invoke(conn, ["--all"])

    assert result.exit_code == 0
    assert "EXP-001" in result.output
    assert "EXP-002" in result.output


def test_score_no_active():
    conn = _make_conn()

    result = _invoke(conn, ["--all"])

    assert result.exit_code == 0
    assert "No active experiments" in result.output


def test_score_neither_arg_nor_all():
    conn = _make_conn()

    result = _invoke(conn, [])

    assert result.exit_code == 1
    assert "Error" in result.output


def test_score_both_arg_and_all():
    conn = _make_conn()

    result = _invoke(conn, ["EXP-001", "--all"])

    assert result.exit_code == 1
    assert "Error" in result.output


def test_score_missing_experiment():
    conn = _make_conn()

    result = _invoke(conn, ["EXP-999"])

    assert result.exit_code == 1
    assert "Error" in result.output
