"""Tests for bte pain-points CLI commands."""

from __future__ import annotations

import json
import sqlite3

from click.testing import CliRunner

from bte.cli.pain_points import pain_points
from bte.core.db import init_db, store_model
from bte.core.models import (
    Channel,
    Estimate,
    Evidence,
    PainPoint,
    Persona,
    Score,
    Solution,
)


def _make_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    init_db(conn)
    return conn


def _make_pain_point(
    id: str = "pp_aaa111bb22",
    candidate_id: str = "cand_aaa11122",
    freq: float = 0.8,
) -> PainPoint:
    return PainPoint(
        id=id,
        domain_candidate_id=candidate_id,
        description="Manual document assembly taking hours",
        user_language=["I spend hours on this", "so tedious"],
        frequency=Score(value=freq, reasoning="mentioned often"),
        intensity=Score(value=0.7, reasoning="frustration evident"),
        current_solutions=[
            Solution(
                name="Manual copy-paste",
                description="Copy from templates",
                shortcomings=["slow", "error-prone"],
                price="free",
            )
        ],
        willingness_to_pay=Estimate(
            low=20, mid=50, high=100, unit="USD/month", reasoning="based on alternatives"
        ),
        persona=Persona(
            role="Real estate agent",
            industry="Real Estate",
            description="Solo agent doing 20+ deals/year",
            budget_authority=True,
            technical_sophistication="low",
        ),
        channels=[
            Channel(name="r/realestate", type="community", url="https://reddit.com/r/realestate"),
        ],
        evidence=[Evidence(source="reddit", url="https://reddit.com/r/test", quote="test quote")],
    )


def _invoke(conn: sqlite3.Connection, args: list[str]):
    from bte.core.config import BTEConfig

    runner = CliRunner()
    return runner.invoke(
        pain_points,
        args,
        obj={"conn": conn, "config": BTEConfig()},
        catch_exceptions=False,
    )


def test_list_all():
    conn = _make_conn()
    store_model(conn, "pain_points", _make_pain_point(id="pp_aaa111bb22"))
    store_model(conn, "pain_points", _make_pain_point(id="pp_bbb222cc33", freq=0.5))

    result = _invoke(conn, ["list"])
    assert result.exit_code == 0
    assert "pp_aaa111bb22" in result.output
    assert "pp_bbb222cc33" in result.output


def test_list_sorted_by_frequency():
    conn = _make_conn()
    store_model(conn, "pain_points", _make_pain_point(id="low_freq00001", freq=0.3))
    store_model(conn, "pain_points", _make_pain_point(id="high_freq0001", freq=0.9))

    result = _invoke(conn, ["list"])
    assert result.exit_code == 0
    high_pos = result.output.index("high_freq0001")
    low_pos = result.output.index("low_freq00001")
    assert high_pos < low_pos


def test_list_filter_by_candidate():
    conn = _make_conn()
    store_model(conn, "pain_points", _make_pain_point(id="pp_match00001", candidate_id="cand_a"))
    store_model(conn, "pain_points", _make_pain_point(id="pp_other00001", candidate_id="cand_b"))

    result = _invoke(conn, ["list", "--candidate", "cand_a"])
    assert result.exit_code == 0
    assert "pp_match00001" in result.output
    assert "pp_other00001" not in result.output


def test_list_json():
    conn = _make_conn()
    store_model(conn, "pain_points", _make_pain_point())

    result = _invoke(conn, ["list", "--format", "json"])
    assert result.exit_code == 0
    data = json.loads(result.output)
    assert isinstance(data, list)
    assert len(data) == 1
    assert data[0]["id"] == "pp_aaa111bb22"


def test_list_empty():
    conn = _make_conn()
    result = _invoke(conn, ["list"])
    assert result.exit_code == 0
    assert "no results" in result.output


def test_show_found():
    conn = _make_conn()
    store_model(conn, "pain_points", _make_pain_point())

    result = _invoke(conn, ["show", "pp_aaa111bb22"])
    assert result.exit_code == 0
    assert "pp_aaa111bb22" in result.output
    assert "Manual document assembly" in result.output
    assert "I spend hours on this" in result.output
    assert "Real estate agent" in result.output
    assert "r/realestate" in result.output
    assert "Manual copy-paste" in result.output
    assert "0.80" in result.output  # frequency


def test_show_not_found():
    conn = _make_conn()
    result = _invoke(conn, ["show", "doesnotexist"])
    assert result.exit_code != 0
