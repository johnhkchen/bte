"""Tests for bte review CLI commands."""

from __future__ import annotations

import sqlite3
from datetime import datetime
from unittest.mock import patch

from click.testing import CliRunner

from bte.cli.review import review
from bte.core.db import init_db, store_model
from bte.core.models import CompositeScore, SignalTrajectory
from bte.modules.portfolio_manager.models import (
    PortfolioHealth,
    PortfolioReview,
    Recommendation,
    RecommendationType,
    ResourceAllocation,
    ReviewDecision,
)


def _make_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    init_db(conn)
    return conn


def _invoke(conn: sqlite3.Connection, args: list[str], input: str | None = None):
    from bte.core.config import BTEConfig

    runner = CliRunner()
    return runner.invoke(
        review,
        args,
        obj={"conn": conn, "config": BTEConfig()},
        input=input,
        catch_exceptions=False,
    )


def _make_review() -> PortfolioReview:
    """Build a fake PortfolioReview for testing."""
    scores = CompositeScore(demand=0.6, engagement=0.4, willingness_to_pay=0.3, organic_growth=0.2, overall=0.38)
    rec = Recommendation(
        experiment_id="EXP-001",
        recommendation=RecommendationType.CONTINUE,
        evidence="Steady demand signals, moderate engagement.",
        scores=scores,
        trajectory=SignalTrajectory.RISING,
        kill_criteria_status=[],
        days_active=10,
    )
    health = PortfolioHealth(
        active_count=1,
        max_concurrent=5,
        pipeline_candidates=3,
        experiments_created_30d=1,
        experiments_killed_30d=0,
        velocity_healthy=True,
    )
    alloc = ResourceAllocation(
        experiment_id="EXP-001",
        percentage=100.0,
        recommendation=RecommendationType.CONTINUE,
    )
    return PortfolioReview(
        review_date=datetime(2025, 1, 15),
        recommendations=[rec],
        portfolio_health=health,
        resource_allocation=[alloc],
        briefing="## Weekly Briefing\n\nPortfolio is on track. EXP-001 showing early promise.",
    )


# --- review (default action) ---


@patch("bte.cli.review.generate_review")
def test_review_accept_all(mock_gen):
    conn = _make_conn()
    mock_gen.return_value = _make_review()

    # Accept recommendation for EXP-001, no notes
    input_text = "y\n\n"
    result = _invoke(conn, [], input=input_text)

    assert result.exit_code == 0
    assert "PORTFOLIO REVIEW" in result.output
    assert "Weekly Briefing" in result.output
    assert "EXP-001" in result.output
    assert "Recorded: continue" in result.output
    assert "Resource Allocation" in result.output


@patch("bte.cli.review.generate_review")
def test_review_override(mock_gen):
    conn = _make_conn()
    mock_gen.return_value = _make_review()

    # Reject recommendation, override with "double_down" (choice 1), reason, notes
    input_text = "n\n1\nStrong founder signal\nWatch closely\n"
    result = _invoke(conn, [], input=input_text)

    assert result.exit_code == 0
    assert "Recorded: double_down" in result.output


@patch("bte.cli.review.generate_review")
def test_review_no_experiments(mock_gen):
    conn = _make_conn()
    mock_gen.return_value = PortfolioReview(
        review_date=datetime(2025, 1, 15),
        recommendations=[],
        portfolio_health=PortfolioHealth(
            active_count=0,
            max_concurrent=5,
            pipeline_candidates=0,
            experiments_created_30d=0,
            experiments_killed_30d=0,
            velocity_healthy=True,
        ),
        resource_allocation=[],
        briefing="No active experiments.",
    )

    result = _invoke(conn, [])

    assert result.exit_code == 0
    assert "No active experiments to review" in result.output


# --- review history ---


def test_history_empty():
    conn = _make_conn()
    result = _invoke(conn, ["history"])

    assert result.exit_code == 0
    assert "no results" in result.output


def test_history_with_data():
    conn = _make_conn()
    rd = ReviewDecision(
        id="RD-001",
        experiment_id="EXP-001",
        review_date=datetime(2025, 1, 15),
        recommendation=RecommendationType.CONTINUE,
        decision=RecommendationType.CONTINUE,
        notes="Looks good",
    )
    store_model(conn, "review_decisions", rd)

    result = _invoke(conn, ["history"])

    assert result.exit_code == 0
    assert "RD-001" in result.output
    assert "EXP-001" in result.output
    assert "continue" in result.output


def test_history_experiment_filter():
    conn = _make_conn()
    rd1 = ReviewDecision(
        id="RD-001",
        experiment_id="EXP-001",
        review_date=datetime(2025, 1, 15),
        recommendation=RecommendationType.CONTINUE,
        decision=RecommendationType.CONTINUE,
    )
    rd2 = ReviewDecision(
        id="RD-002",
        experiment_id="EXP-002",
        review_date=datetime(2025, 1, 15),
        recommendation=RecommendationType.KILL,
        decision=RecommendationType.KILL,
    )
    store_model(conn, "review_decisions", rd1)
    store_model(conn, "review_decisions", rd2)

    result = _invoke(conn, ["history", "--experiment", "EXP-001"])

    assert result.exit_code == 0
    assert "RD-001" in result.output
    assert "RD-002" not in result.output
