"""Tests for core kill operations."""

from __future__ import annotations

import sqlite3

import pytest

from bte.core.db import init_db, load_model, store_model
from bte.core.kill import kill_candidate, list_killed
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


class TestKillCandidate:
    def test_kill_candidate(self):
        conn = _make_conn()
        candidate = _make_candidate()
        store_model(conn, "domain_candidates", candidate)

        reason = KillReason(category=KillCategory.MARKET_TOO_SMALL, detail="TAM under $100k")
        result = kill_candidate(conn, "cand-001", reason)

        assert result.status == DomainStatus.KILLED
        assert result.kill_reason is not None
        assert result.kill_reason.category == KillCategory.MARKET_TOO_SMALL
        assert result.kill_reason.detail == "TAM under $100k"
        assert result.killed_at is not None

        # Verify persisted
        reloaded = load_model(conn, "domain_candidates", "cand-001", DomainCandidate)
        assert reloaded is not None
        assert reloaded.status == DomainStatus.KILLED
        assert reloaded.kill_reason is not None
        assert reloaded.kill_reason.category == KillCategory.MARKET_TOO_SMALL

    def test_kill_candidate_not_found(self):
        conn = _make_conn()
        reason = KillReason(category=KillCategory.OTHER, detail="gone")
        with pytest.raises(ValueError, match="not found"):
            kill_candidate(conn, "nonexistent", reason)

    def test_kill_already_killed(self):
        conn = _make_conn()
        candidate = _make_candidate(status=DomainStatus.KILLED)
        candidate.kill_reason = KillReason(category=KillCategory.OTHER, detail="old")
        store_model(conn, "domain_candidates", candidate)

        reason = KillReason(category=KillCategory.OTHER, detail="again")
        with pytest.raises(ValueError, match="already killed"):
            kill_candidate(conn, "cand-001", reason)

    def test_kill_reason_categories(self):
        conn = _make_conn()
        for i, cat in enumerate(KillCategory):
            cid = f"cand-{i:03d}"
            store_model(conn, "domain_candidates", _make_candidate(id=cid))
            reason = KillReason(category=cat, detail=f"reason for {cat.value}")
            result = kill_candidate(conn, cid, reason)
            assert result.kill_reason is not None
            assert result.kill_reason.category == cat

            reloaded = load_model(conn, "domain_candidates", cid, DomainCandidate)
            assert reloaded is not None
            assert reloaded.kill_reason is not None
            assert reloaded.kill_reason.category == cat


class TestListKilled:
    def test_list_killed(self):
        conn = _make_conn()
        # Store 3 candidates, kill 2
        for i in range(3):
            store_model(conn, "domain_candidates", _make_candidate(id=f"c-{i}"))

        kill_candidate(conn, "c-0", KillReason(category=KillCategory.MARKET_TOO_SMALL))
        kill_candidate(conn, "c-2", KillReason(category=KillCategory.TOO_COMPETITIVE))

        killed = list_killed(conn)
        assert len(killed) == 2
        # Most recently killed first
        assert killed[0].id == "c-2"
        assert killed[1].id == "c-0"

    def test_list_killed_empty(self):
        conn = _make_conn()
        store_model(conn, "domain_candidates", _make_candidate())
        assert list_killed(conn) == []
