"""Tests for bte experiments CLI commands."""

from __future__ import annotations

import json
import sqlite3

from click.testing import CliRunner

from bte.cli.experiments import experiments
from bte.core.db import init_db, store_model
from bte.core.models import (
    CompositeScore,
    Experiment,
    ExperimentStage,
    KillCriteria,
    PainPoint,
    SignalTrajectory,
)


def _make_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    init_db(conn)
    return conn


def _make_pain_point(conn: sqlite3.Connection, id: str = "PP-001") -> PainPoint:
    from bte.core.models import Estimate, Evidence, Score, Persona

    pp = PainPoint(
        id=id,
        domain_candidate_id="DC-001",
        description="Slow invoice processing",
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
    return pp


def _make_experiment(
    conn: sqlite3.Connection,
    id: str = "EXP-001",
    pain_point_id: str = "PP-001",
    stage: ExperimentStage = ExperimentStage.MVE,
    overall: float = 0.5,
) -> Experiment:
    exp = Experiment(
        id=id,
        pain_point_id=pain_point_id,
        stage=stage,
        kill_criteria=[
            KillCriteria(description="Min demand", metric="demand", threshold=0.2, timeframe_days=14),
        ],
        signal_score=CompositeScore(
            demand=overall,
            engagement=overall,
            willingness_to_pay=overall,
            organic_growth=overall,
            overall=overall,
        ),
        signal_trajectory=SignalTrajectory.RISING if overall > 0.3 else SignalTrajectory.FLAT,
    )
    store_model(conn, "experiments", exp)
    return exp


def _invoke(conn: sqlite3.Connection, args: list[str], input: str | None = None):
    from bte.core.config import BTEConfig

    runner = CliRunner()
    return runner.invoke(
        experiments,
        args,
        obj={"conn": conn, "config": BTEConfig()},
        input=input,
        catch_exceptions=False,
    )


# --- create ---


def test_create_experiment():
    conn = _make_conn()
    _make_pain_point(conn)

    # Interactive input: description, metric choice (1=demand), threshold, timeframe, no more
    input_text = "Min demand signal\n1\n0.2\n14\nn\n"
    result = _invoke(conn, ["create", "PP-001"], input=input_text)

    assert result.exit_code == 0
    assert "Created experiment EXP-001" in result.output
    assert "Min demand signal" in result.output


def test_create_experiment_multiple_criteria():
    conn = _make_conn()
    _make_pain_point(conn)

    # Two criteria: first, then "add another? y", second, then "add another? n"
    input_text = (
        "Min demand\n1\n0.2\n14\n"   # first criterion
        "y\n"                          # add another?
        "Min WTP\n3\n0.3\n30\n"       # second criterion
        "n\n"                          # add another?
    )
    result = _invoke(conn, ["create", "PP-001"], input=input_text)

    assert result.exit_code == 0
    assert "Created experiment EXP-001" in result.output
    assert "Kill criteria: 2" in result.output


def test_create_experiment_missing_pain_point():
    conn = _make_conn()

    input_text = "Min demand\n1\n0.2\n14\nn\n"
    result = _invoke(conn, ["create", "PP-999"], input=input_text)

    assert result.exit_code == 1
    assert "Error" in result.output


# --- list ---


def test_list_empty():
    conn = _make_conn()
    result = _invoke(conn, ["list"])

    assert result.exit_code == 0
    assert "no results" in result.output


def test_list_with_experiments():
    conn = _make_conn()
    _make_pain_point(conn)
    _make_experiment(conn, "EXP-001", overall=0.7)
    _make_experiment(conn, "EXP-002", overall=0.3)

    result = _invoke(conn, ["list"])

    assert result.exit_code == 0
    assert "EXP-001" in result.output
    assert "EXP-002" in result.output
    # EXP-001 should appear before EXP-002 (higher score)
    assert result.output.index("EXP-001") < result.output.index("EXP-002")


def test_list_stage_filter():
    conn = _make_conn()
    _make_pain_point(conn)
    _make_experiment(conn, "EXP-001", stage=ExperimentStage.MVE)
    _make_experiment(conn, "EXP-002", stage=ExperimentStage.KILLED)

    result = _invoke(conn, ["list", "--stage", "killed"])

    assert result.exit_code == 0
    assert "EXP-002" in result.output
    assert "EXP-001" not in result.output


def test_list_excludes_killed_by_default():
    conn = _make_conn()
    _make_pain_point(conn)
    _make_experiment(conn, "EXP-001", stage=ExperimentStage.MVE)
    _make_experiment(conn, "EXP-002", stage=ExperimentStage.KILLED)

    result = _invoke(conn, ["list"])

    assert result.exit_code == 0
    assert "EXP-001" in result.output
    assert "EXP-002" not in result.output


def test_list_json_format():
    conn = _make_conn()
    _make_pain_point(conn)
    _make_experiment(conn)

    result = _invoke(conn, ["list", "--format", "json"])

    assert result.exit_code == 0
    data = json.loads(result.output)
    assert len(data) == 1
    assert data[0]["id"] == "EXP-001"


# --- show ---


def test_show_experiment():
    conn = _make_conn()
    _make_pain_point(conn)
    _make_experiment(conn)

    result = _invoke(conn, ["show", "EXP-001"])

    assert result.exit_code == 0
    assert "Experiment: EXP-001" in result.output
    assert "Scores:" in result.output
    assert "Kill criteria:" in result.output
    assert "Min demand" in result.output


def test_show_missing_experiment():
    conn = _make_conn()
    result = _invoke(conn, ["show", "EXP-999"])

    assert result.exit_code == 1
    assert "Error" in result.output
