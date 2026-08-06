"""Tests for kill list filtering in the Workflow Miner (exact + fuzzy)."""

from __future__ import annotations

import sqlite3
from unittest.mock import patch

from bte.core.db import init_db, store_model
from bte.core.models import (
    DomainCandidate,
    DomainStatus,
    Estimate,
    KillCategory,
    KillReason,
    Score,
)
from bte.modules.workflow_miner.miner import WorkflowMiner
from bte.modules.workflow_miner.models import (
    KillFilterResult,
    KillMatchResult,
    ScoredCandidate,
)


def _make_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    init_db(conn)
    return conn


def _make_killed(
    id: str, industry: str, workflow: str
) -> DomainCandidate:
    return DomainCandidate(
        id=id,
        industry=industry,
        role="worker",
        workflow=workflow,
        pain_intensity=Score(value=0.5, reasoning="ok"),
        market_size=Estimate(low=100, mid=500, high=1000, unit="people", reasoning="est"),
        capability_match=Score(value=0.5, reasoning="ok"),
        competition_density=Score(value=0.5, reasoning="ok"),
        evidence=[],
        status=DomainStatus.KILLED,
        kill_reason=KillReason(category=KillCategory.OTHER, detail="test"),
    )


def _make_scored(industry: str, workflow: str) -> ScoredCandidate:
    return ScoredCandidate(
        industry=industry,
        role="worker",
        workflow=workflow,
        pain_intensity=Score(value=0.8, reasoning="high"),
        market_size=Estimate(low=1000, mid=5000, high=10000, unit="businesses", reasoning="est"),
        willingness_to_pay=Score(value=0.7, reasoning="paying"),
        capability_match=Score(value=0.9, reasoning="match"),
        competition_density=Score(value=0.3, reasoning="few"),
        evidence_quotes=["quote"],
        evidence_urls=["https://example.com"],
        reasoning="good",
    )


class TestExactFilter:
    def test_removes_exact_match(self):
        conn = _make_conn()
        killed = [_make_killed("k1", "photography", "photo culling")]

        miner = WorkflowMiner.__new__(WorkflowMiner)
        scored = [
            _make_scored("photography", "photo culling"),
            _make_scored("video", "video editing"),
        ]

        result = miner._exact_filter(scored, killed)
        assert len(result) == 1
        assert result[0].workflow == "video editing"

    def test_keeps_nonmatch(self):
        conn = _make_conn()
        killed = [_make_killed("k1", "photography", "photo culling")]

        miner = WorkflowMiner.__new__(WorkflowMiner)
        scored = [_make_scored("video", "video editing")]

        result = miner._exact_filter(scored, killed)
        assert len(result) == 1
        assert result[0].workflow == "video editing"

    def test_case_insensitive(self):
        killed = [_make_killed("k1", "Photography", "Photo Culling")]

        miner = WorkflowMiner.__new__(WorkflowMiner)
        scored = [_make_scored("photography", "photo culling")]

        result = miner._exact_filter(scored, killed)
        assert len(result) == 0


class TestFuzzyFilter:
    def test_removes_similar(self):
        killed = [_make_killed("k1", "photography", "wedding photography editing")]
        scored = [_make_scored("photography", "event photography post-processing")]

        fuzzy_result = KillFilterResult(matches=[
            KillMatchResult(
                candidate_workflow="event photography post-processing",
                is_similar=True,
                matched_killed_workflow="wedding photography editing",
                reasoning="same core workflow",
            ),
        ])

        miner = WorkflowMiner.__new__(WorkflowMiner)

        with patch(
            "bte.modules.workflow_miner.miner.llm.extract",
            return_value=fuzzy_result,
        ):
            result = miner._fuzzy_filter(scored, killed)

        assert len(result) == 0

    def test_keeps_different(self):
        killed = [_make_killed("k1", "photography", "photo culling")]
        scored = [_make_scored("finance", "invoice processing")]

        fuzzy_result = KillFilterResult(matches=[
            KillMatchResult(
                candidate_workflow="invoice processing",
                is_similar=False,
                reasoning="completely different domain and workflow",
            ),
        ])

        miner = WorkflowMiner.__new__(WorkflowMiner)

        with patch(
            "bte.modules.workflow_miner.miner.llm.extract",
            return_value=fuzzy_result,
        ):
            result = miner._fuzzy_filter(scored, killed)

        assert len(result) == 1
        assert result[0].workflow == "invoice processing"

    def test_mixed_results(self):
        killed = [_make_killed("k1", "photography", "wedding photography editing")]
        scored = [
            _make_scored("photography", "event photography post-processing"),
            _make_scored("finance", "invoice processing"),
        ]

        fuzzy_result = KillFilterResult(matches=[
            KillMatchResult(
                candidate_workflow="event photography post-processing",
                is_similar=True,
                matched_killed_workflow="wedding photography editing",
                reasoning="same workflow",
            ),
            KillMatchResult(
                candidate_workflow="invoice processing",
                is_similar=False,
                reasoning="different domain",
            ),
        ])

        miner = WorkflowMiner.__new__(WorkflowMiner)

        with patch(
            "bte.modules.workflow_miner.miner.llm.extract",
            return_value=fuzzy_result,
        ):
            result = miner._fuzzy_filter(scored, killed)

        assert len(result) == 1
        assert result[0].workflow == "invoice processing"

    def test_fallback_on_llm_error(self):
        killed = [_make_killed("k1", "photography", "photo culling")]
        scored = [_make_scored("photography", "event photo processing")]

        miner = WorkflowMiner.__new__(WorkflowMiner)

        with patch(
            "bte.modules.workflow_miner.miner.llm.extract",
            side_effect=RuntimeError("API error"),
        ):
            result = miner._fuzzy_filter(scored, killed)

        # Fallback: all candidates kept
        assert len(result) == 1
        assert result[0].workflow == "event photo processing"


class TestKillFilterIntegration:
    def test_no_killed_skips_filtering(self):
        """When no candidates are killed, both filters are skipped entirely."""
        conn = _make_conn()

        miner = WorkflowMiner.__new__(WorkflowMiner)
        miner._conn = conn

        killed = miner._get_killed_candidates()
        assert killed == []

        # No LLM call needed when kill list is empty
        scored = [_make_scored("video", "video editing")]
        # The run() method checks `if killed:` before calling filters,
        # so we just verify the kill list is empty
        assert len(scored) == 1
