"""Tests for bte candidates CLI commands."""

from __future__ import annotations

import json
import sqlite3

from click.testing import CliRunner

from bte.cli.candidates import candidates
from bte.core.db import init_db, store_model
from bte.core.models import (
    DomainCandidate,
    DomainStatus,
    Estimate,
    Evidence,
    Score,
)


def _make_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    init_db(conn)
    return conn


def _make_candidate(
    id: str = "aaa111bbb222",
    industry: str = "Real Estate",
    workflow: str = "Document prep",
    status: DomainStatus = DomainStatus.NEW,
    pain: float = 0.8,
    cap: float = 0.7,
    wtp: float = 0.6,
    comp: float = 0.5,
) -> DomainCandidate:
    return DomainCandidate(
        id=id,
        industry=industry,
        role="Agent",
        workflow=workflow,
        pain_intensity=Score(value=pain, reasoning="high pain"),
        market_size=Estimate(low=100, mid=500, high=1000, unit="businesses", reasoning="est"),
        willingness_to_pay=Score(value=wtp, reasoning="paying for bad tools"),
        capability_match=Score(value=cap, reasoning="good match"),
        competition_density=Score(value=comp, reasoning="moderate"),
        evidence=[Evidence(source="test", url="https://example.com", quote="quote")],
        status=status,
    )


def _invoke(conn: sqlite3.Connection, args: list[str]):
    from bte.core.config import BTEConfig

    runner = CliRunner()
    return runner.invoke(
        candidates,
        args,
        obj={"conn": conn, "config": BTEConfig()},
        catch_exceptions=False,
    )


def test_list_default_excludes_killed():
    conn = _make_conn()
    store_model(conn, "domain_candidates", _make_candidate(id="aaa111bbb222"))
    store_model(
        conn,
        "domain_candidates",
        _make_candidate(id="killed000001", status=DomainStatus.KILLED),
    )

    result = _invoke(conn, ["list"])
    assert result.exit_code == 0
    assert "aaa111bbb222" in result.output
    assert "killed000001" not in result.output


def test_list_status_filter():
    conn = _make_conn()
    store_model(conn, "domain_candidates", _make_candidate(id="new000000001"))
    store_model(
        conn,
        "domain_candidates",
        _make_candidate(id="inv000000001", status=DomainStatus.INVESTIGATING),
    )

    result = _invoke(conn, ["list", "--status", "investigating"])
    assert result.exit_code == 0
    assert "inv000000001" in result.output
    assert "new000000001" not in result.output


def test_list_sorted_by_composite_score():
    conn = _make_conn()
    store_model(
        conn,
        "domain_candidates",
        _make_candidate(id="low_score0001", pain=0.2, cap=0.2, wtp=0.2, comp=0.2),
    )
    store_model(
        conn,
        "domain_candidates",
        _make_candidate(id="high_score001", pain=0.9, cap=0.9, wtp=0.9, comp=0.9),
    )

    result = _invoke(conn, ["list"])
    assert result.exit_code == 0
    high_pos = result.output.index("high_score001")
    low_pos = result.output.index("low_score0001")
    assert high_pos < low_pos


def test_list_json_format():
    conn = _make_conn()
    store_model(conn, "domain_candidates", _make_candidate())

    result = _invoke(conn, ["list", "--format", "json"])
    assert result.exit_code == 0
    data = json.loads(result.output)
    assert isinstance(data, list)
    assert len(data) == 1
    assert data[0]["id"] == "aaa111bbb222"


def test_list_empty():
    conn = _make_conn()
    result = _invoke(conn, ["list"])
    assert result.exit_code == 0
    assert "no results" in result.output


def test_show_found():
    conn = _make_conn()
    store_model(conn, "domain_candidates", _make_candidate())

    result = _invoke(conn, ["show", "aaa111bbb222"])
    assert result.exit_code == 0
    assert "aaa111bbb222" in result.output
    assert "Real Estate" in result.output
    assert "Document prep" in result.output
    assert "0.80" in result.output  # pain_intensity
    assert "high pain" in result.output


def test_show_not_found():
    conn = _make_conn()
    result = _invoke(conn, ["show", "doesnotexist"])
    assert result.exit_code != 0


def test_promote_success():
    conn = _make_conn()
    store_model(conn, "domain_candidates", _make_candidate())

    result = _invoke(conn, ["promote", "aaa111bbb222"])
    assert result.exit_code == 0
    assert "investigating" in result.output

    from bte.core.db import load_model

    updated = load_model(conn, "domain_candidates", "aaa111bbb222", DomainCandidate)
    assert updated is not None
    assert updated.status == DomainStatus.INVESTIGATING


def test_promote_not_new():
    conn = _make_conn()
    store_model(
        conn,
        "domain_candidates",
        _make_candidate(status=DomainStatus.INVESTIGATING),
    )

    result = _invoke(conn, ["promote", "aaa111bbb222"])
    assert result.exit_code != 0


def test_promote_not_found():
    conn = _make_conn()
    result = _invoke(conn, ["promote", "doesnotexist"])
    assert result.exit_code != 0
