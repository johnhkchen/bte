"""Tests for bte discover CLI command."""

from __future__ import annotations

import sqlite3
from unittest.mock import MagicMock, patch

from click.testing import CliRunner

from bte.cli.discover import discover
from bte.core.config import BTEConfig
from bte.core.db import init_db, store_model
from bte.core.models import (
    Channel,
    DomainCandidate,
    Estimate,
    Evidence,
    PainPoint,
    Persona,
    Score,
    Solution,
)
from bte.modules.customer_discovery.engine import DiscoveryError


def _make_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    init_db(conn)
    return conn


def _make_candidate(id: str = "cand_aaa11122") -> DomainCandidate:
    return DomainCandidate(
        id=id,
        industry="Real Estate",
        role="Agent",
        workflow="Document prep",
        pain_intensity=Score(value=0.8, reasoning="high"),
        market_size=Estimate(low=100, mid=500, high=1000, unit="businesses", reasoning="est"),
        willingness_to_pay=Score(value=0.6, reasoning="ok"),
        capability_match=Score(value=0.7, reasoning="good"),
        competition_density=Score(value=0.5, reasoning="moderate"),
        evidence=[Evidence(source="test", url="https://example.com", quote="q")],
    )


def _make_pain_point(id: str = "pp_aaa111bb22", candidate_id: str = "cand_aaa11122") -> PainPoint:
    return PainPoint(
        id=id,
        domain_candidate_id=candidate_id,
        description="Manual document assembly",
        user_language=["hours on this"],
        frequency=Score(value=0.8, reasoning="common"),
        intensity=Score(value=0.7, reasoning="frustrating"),
        current_solutions=[
            Solution(name="Manual", description="Copy paste", shortcomings=["slow"])
        ],
        willingness_to_pay=Estimate(low=20, mid=50, high=100, unit="USD/month", reasoning="est"),
        persona=Persona(role="Agent", industry="Real Estate", description="Solo agent"),
        channels=[Channel(name="reddit", type="community")],
        evidence=[Evidence(source="test", url="https://example.com", quote="q")],
    )


def _invoke(conn: sqlite3.Connection, args: list[str]):
    runner = CliRunner()
    return runner.invoke(
        discover,
        args,
        obj={"conn": conn, "config": BTEConfig()},
        catch_exceptions=False,
    )


@patch("bte.cli.discover.Scraper")
@patch("bte.cli.discover.DiscoveryEngine")
def test_discover_success(mock_engine_cls, mock_scraper_cls):
    conn = _make_conn()
    candidate = _make_candidate()
    store_model(conn, "domain_candidates", candidate)

    mock_engine = MagicMock()
    mock_engine.run.return_value = [_make_pain_point()]
    mock_engine_cls.return_value = mock_engine
    mock_scraper_cls.return_value.__enter__ = MagicMock(return_value=MagicMock())
    mock_scraper_cls.return_value.__exit__ = MagicMock(return_value=False)

    result = _invoke(conn, ["cand_aaa11122"])
    assert result.exit_code == 0
    assert "Found 1 pain point" in result.output
    assert "pp_aaa111bb22" in result.output


def test_discover_candidate_not_found():
    conn = _make_conn()
    result = _invoke(conn, ["doesnotexist"])
    assert result.exit_code != 0


@patch("bte.cli.discover.Scraper")
@patch("bte.cli.discover.DiscoveryEngine")
def test_discover_error(mock_engine_cls, mock_scraper_cls):
    conn = _make_conn()
    candidate = _make_candidate()
    store_model(conn, "domain_candidates", candidate)

    mock_engine = MagicMock()
    mock_engine.run.side_effect = DiscoveryError("All sources failed")
    mock_engine_cls.return_value = mock_engine
    mock_scraper_cls.return_value.__enter__ = MagicMock(return_value=MagicMock())
    mock_scraper_cls.return_value.__exit__ = MagicMock(return_value=False)

    result = _invoke(conn, ["cand_aaa11122"])
    assert result.exit_code != 0


@patch("bte.cli.discover.Scraper")
@patch("bte.cli.discover.DiscoveryEngine")
def test_discover_no_pain_points(mock_engine_cls, mock_scraper_cls):
    conn = _make_conn()
    candidate = _make_candidate()
    store_model(conn, "domain_candidates", candidate)

    mock_engine = MagicMock()
    mock_engine.run.return_value = []
    mock_engine_cls.return_value = mock_engine
    mock_scraper_cls.return_value.__enter__ = MagicMock(return_value=MagicMock())
    mock_scraper_cls.return_value.__exit__ = MagicMock(return_value=False)

    result = _invoke(conn, ["cand_aaa11122"])
    assert result.exit_code == 0
    assert "No pain points" in result.output
