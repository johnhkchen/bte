"""Tests for bte mine CLI command."""

from __future__ import annotations

import sqlite3
from unittest.mock import MagicMock, patch

from click.testing import CliRunner

from bte.cli.mine import mine
from bte.core.config import BTEConfig, Capability, OperatorProfile
from bte.core.db import init_db
from bte.core.models import (
    DomainCandidate,
    Estimate,
    Evidence,
    Score,
)
from bte.modules.workflow_miner.miner import MinerError


def _make_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    init_db(conn)
    return conn


def _configured_config() -> BTEConfig:
    return BTEConfig(
        operator=OperatorProfile(
            name="Test Operator",
            capabilities=[
                Capability(
                    category="software",
                    subcategories=["web"],
                    proficiency="advanced",
                )
            ],
            tools=["python"],
        )
    )


def _make_candidate(id: str = "aaa111bbb222") -> DomainCandidate:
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


def _invoke(conn: sqlite3.Connection, args: list[str], config: BTEConfig | None = None):
    runner = CliRunner()
    return runner.invoke(
        mine,
        args,
        obj={"conn": conn, "config": config or _configured_config()},
        catch_exceptions=False,
    )


@patch("bte.cli.mine.Scraper")
@patch("bte.cli.mine.WorkflowMiner")
def test_mine_success(mock_miner_cls, mock_scraper_cls):
    conn = _make_conn()
    mock_miner = MagicMock()
    mock_miner.run.return_value = [_make_candidate()]
    mock_miner_cls.return_value = mock_miner
    mock_scraper_cls.return_value.__enter__ = MagicMock(return_value=MagicMock())
    mock_scraper_cls.return_value.__exit__ = MagicMock(return_value=False)

    result = _invoke(conn, [])
    assert result.exit_code == 0
    assert "Found 1 candidate" in result.output
    assert "aaa111bbb222" in result.output


@patch("bte.cli.mine.Scraper")
@patch("bte.cli.mine.WorkflowMiner")
def test_mine_limit(mock_miner_cls, mock_scraper_cls):
    conn = _make_conn()
    mock_miner = MagicMock()
    mock_miner.run.return_value = [
        _make_candidate(id="cand_0000001"),
        _make_candidate(id="cand_0000002"),
        _make_candidate(id="cand_0000003"),
    ]
    mock_miner_cls.return_value = mock_miner
    mock_scraper_cls.return_value.__enter__ = MagicMock(return_value=MagicMock())
    mock_scraper_cls.return_value.__exit__ = MagicMock(return_value=False)

    result = _invoke(conn, ["--limit", "2"])
    assert result.exit_code == 0
    assert "Found 2 candidate" in result.output


def test_mine_no_profile():
    conn = _make_conn()
    config = BTEConfig()  # empty profile, name=""

    result = _invoke(conn, [], config=config)
    assert result.exit_code != 0


@patch("bte.cli.mine.Scraper")
@patch("bte.cli.mine.WorkflowMiner")
def test_mine_error(mock_miner_cls, mock_scraper_cls):
    conn = _make_conn()
    mock_miner = MagicMock()
    mock_miner.run.side_effect = MinerError("All sources failed")
    mock_miner_cls.return_value = mock_miner
    mock_scraper_cls.return_value.__enter__ = MagicMock(return_value=MagicMock())
    mock_scraper_cls.return_value.__exit__ = MagicMock(return_value=False)

    result = _invoke(conn, [])
    assert result.exit_code != 0


def test_mine_unknown_source():
    conn = _make_conn()
    result = _invoke(conn, ["--sources", "badname"])
    assert result.exit_code != 0


@patch("bte.cli.mine.Scraper")
@patch("bte.cli.mine.WorkflowMiner")
def test_mine_no_candidates(mock_miner_cls, mock_scraper_cls):
    conn = _make_conn()
    mock_miner = MagicMock()
    mock_miner.run.return_value = []
    mock_miner_cls.return_value = mock_miner
    mock_scraper_cls.return_value.__enter__ = MagicMock(return_value=MagicMock())
    mock_scraper_cls.return_value.__exit__ = MagicMock(return_value=False)

    result = _invoke(conn, [])
    assert result.exit_code == 0
    assert "No new candidates" in result.output
