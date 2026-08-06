"""Tests for the candidates CLI kill and killed commands."""

from __future__ import annotations

import sqlite3

from click.testing import CliRunner

from bte.cli.candidates import candidates
from bte.core.config import BTEConfig
from bte.core.db import init_db, store_model
from bte.core.models import (
    DomainCandidate,
    DomainStatus,
    Estimate,
    KillCategory,
    KillReason,
    Score,
)


def _make_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    init_db(conn)
    return conn


def _make_candidate(id: str = "cand-001", status: DomainStatus = DomainStatus.NEW) -> DomainCandidate:
    return DomainCandidate(
        id=id,
        industry="photography",
        role="photographer",
        workflow="photo culling",
        pain_intensity=Score(value=0.8, reasoning="high pain"),
        market_size=Estimate(low=1000, mid=5000, high=10000, unit="businesses", reasoning="est"),
        capability_match=Score(value=0.9, reasoning="strong match"),
        competition_density=Score(value=0.3, reasoning="few competitors"),
        evidence=[],
        status=status,
    )


def _invoke(conn: sqlite3.Connection, args: list[str], input: str | None = None):
    runner = CliRunner()
    return runner.invoke(
        candidates,
        args,
        obj={"conn": conn, "config": BTEConfig()},
        input=input,
    )


class TestCandidatesKill:
    def test_kill_with_flags(self):
        conn = _make_conn()
        store_model(conn, "domain_candidates", _make_candidate())

        result = _invoke(conn, [
            "kill", "cand-001",
            "--category", "market too small",
            "--reason", "TAM under 100k",
        ])

        assert result.exit_code == 0
        assert "Killed candidate cand-001" in result.output
        assert "market too small" in result.output
        assert "TAM under 100k" in result.output

    def test_kill_interactive(self):
        conn = _make_conn()
        store_model(conn, "domain_candidates", _make_candidate())

        # Input: choose category 2 ("market too small"), then provide detail
        result = _invoke(
            conn,
            ["kill", "cand-001"],
            input="2\nTAM under 100k\n",
        )

        assert result.exit_code == 0
        assert "Killed candidate cand-001" in result.output
        assert "market too small" in result.output

    def test_kill_not_found(self):
        conn = _make_conn()

        result = _invoke(conn, [
            "kill", "nonexistent",
            "--category", "other",
            "--reason", "gone",
        ])

        assert result.exit_code != 0
        assert "not found" in result.output

    def test_kill_already_killed(self):
        conn = _make_conn()
        candidate = _make_candidate(status=DomainStatus.KILLED)
        candidate.kill_reason = KillReason(category=KillCategory.OTHER, detail="old")
        store_model(conn, "domain_candidates", candidate)

        result = _invoke(conn, [
            "kill", "cand-001",
            "--category", "other",
            "--reason", "again",
        ])

        assert result.exit_code != 0
        assert "already killed" in result.output


class TestCandidatesKilled:
    def test_killed_empty(self):
        conn = _make_conn()
        store_model(conn, "domain_candidates", _make_candidate())

        result = _invoke(conn, ["killed"])

        assert result.exit_code == 0
        assert "No killed candidates" in result.output

    def test_killed_shows_entries(self):
        conn = _make_conn()
        store_model(conn, "domain_candidates", _make_candidate("c1"))
        store_model(conn, "domain_candidates", _make_candidate("c2"))

        # Kill both
        _invoke(conn, [
            "kill", "c1",
            "--category", "market too small",
            "--reason", "tiny market",
        ])
        _invoke(conn, [
            "kill", "c2",
            "--category", "too competitive",
            "--reason", "crowded space",
        ])

        result = _invoke(conn, ["killed"])

        assert result.exit_code == 0
        assert "c1" in result.output
        assert "c2" in result.output
        assert "market too small" in result.output
        assert "too competitive" in result.output
