"""Integration tests for the WorkflowMiner orchestrator."""

from __future__ import annotations

import sqlite3
from unittest.mock import patch

import httpx

from bte.core.config import Capability, OperatorProfile
from bte.core.db import init_db, list_models, store_model
from bte.core.models import (
    DomainCandidate,
    DomainStatus,
    Estimate,
    Evidence,
    Score,
)
from bte.core.scraper import Scraper
from bte.modules.workflow_miner.adapters import MinerSourceAdapter
from bte.modules.workflow_miner.miner import MinerError, WorkflowMiner
from bte.modules.workflow_miner.models import (
    KillFilterResult,
    KillMatchResult,
    MinerAnalysisResult,
    ScoredCandidate,
    SignalExtractionResult,
    SourceDocument,
    WorkflowSignal,
)

# --- Fixtures ---

SAMPLE_PROFILE = OperatorProfile(
    name="TestOp",
    capabilities=[
        Capability(category="software", subcategories=["web apps", "automation"], proficiency="expert"),
    ],
    tools=["Python", "Claude API"],
    delivery_speed="days",
    quality_tier="professional",
    domain_experience=["SaaS"],
    strengths=["fast prototyping"],
    constraints=["no mobile"],
)


def _make_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    init_db(conn)
    return conn


def _make_scraper():
    def handler(request):
        return httpx.Response(200, text="<html><body>test</body></html>")

    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport)
    return Scraper(db_path=":memory:", _client=client)


def _make_signal(
    source: str = "hackernews", workflow: str = "photo culling"
) -> WorkflowSignal:
    return WorkflowSignal(
        industry="photography",
        role="photographer",
        workflow=workflow,
        pain_indicators=["takes hours"],
        automation_potential="LLM could classify images",
        source=source,
        url=f"https://example.com/{source}",
    )


def _make_scored(
    workflow: str = "photo culling",
    industry: str = "photography",
) -> ScoredCandidate:
    return ScoredCandidate(
        industry=industry,
        role="photographer",
        workflow=workflow,
        pain_intensity=Score(value=0.8, reasoning="high pain"),
        market_size=Estimate(low=1000, mid=5000, high=10000, unit="businesses", reasoning="est"),
        willingness_to_pay=Score(value=0.7, reasoning="paying for tools"),
        capability_match=Score(value=0.9, reasoning="strong match"),
        competition_density=Score(value=0.3, reasoning="few competitors"),
        evidence_quotes=["takes hours", "so tedious"],
        evidence_urls=["https://example.com/hackernews", "https://example.com/stackexchange"],
        reasoning="Strong opportunity",
    )


class FakeAdapter:
    """Test adapter that returns predetermined documents."""

    def __init__(self, source_name: str, docs: list[SourceDocument]):
        self.source_name = source_name
        self._docs = docs

    def make_queries(self, profile: OperatorProfile) -> list[str]:
        return [f"https://example.com/{self.source_name}/search"]

    def fetch(self, scraper: Scraper, queries: list[str]) -> list[SourceDocument]:
        return self._docs


class FailingAdapter:
    """Test adapter that raises an exception."""

    source_name = "failing"

    def make_queries(self, profile: OperatorProfile) -> list[str]:
        raise RuntimeError("Source unavailable")

    def fetch(self, scraper: Scraper, queries: list[str]) -> list[SourceDocument]:
        return []


# --- Tests ---


class TestWorkflowMiner:
    def test_run_produces_candidates(self):
        conn = _make_conn()
        scraper = _make_scraper()

        docs = [
            SourceDocument(
                source="hackernews",
                url="https://example.com/hackernews/1",
                title="Data Entry Clerk",
                content="Manual data entry 500 invoices/day",
            ),
        ]
        adapter = FakeAdapter("hackernews", docs)

        signal = _make_signal()
        scored = _make_scored()

        with patch(
            "bte.modules.workflow_miner.pipeline.llm.extract",
            side_effect=[
                SignalExtractionResult(signals=[signal]),
                MinerAnalysisResult(candidates=[scored]),
            ],
        ):
            miner = WorkflowMiner(scraper, conn, SAMPLE_PROFILE, adapters=[adapter])
            result = miner.run()

        assert len(result) == 1
        assert result[0].industry == "photography"
        assert result[0].workflow == "photo culling"
        assert result[0].status == DomainStatus.NEW

        # Verify stored in DB
        stored = list_models(conn, "domain_candidates", DomainCandidate)
        assert len(stored) == 1
        assert stored[0].workflow == "photo culling"

        scraper.close()

    def test_all_scoring_dimensions(self):
        conn = _make_conn()
        scraper = _make_scraper()

        docs = [SourceDocument(source="hackernews", url="https://x.com", title="Job", content="Manual")]
        adapter = FakeAdapter("hackernews", docs)
        scored = _make_scored()

        with patch(
            "bte.modules.workflow_miner.pipeline.llm.extract",
            side_effect=[
                SignalExtractionResult(signals=[_make_signal()]),
                MinerAnalysisResult(candidates=[scored]),
            ],
        ):
            miner = WorkflowMiner(scraper, conn, SAMPLE_PROFILE, adapters=[adapter])
            result = miner.run()

        c = result[0]
        assert 0.0 <= c.pain_intensity.value <= 1.0
        assert c.market_size.low <= c.market_size.mid <= c.market_size.high
        assert 0.0 <= c.willingness_to_pay.value <= 1.0
        assert 0.0 <= c.capability_match.value <= 1.0
        assert 0.0 <= c.competition_density.value <= 1.0

        scraper.close()

    def test_evidence_trails(self):
        conn = _make_conn()
        scraper = _make_scraper()

        docs = [SourceDocument(source="hackernews", url="https://x.com", title="Job", content="Manual")]
        adapter = FakeAdapter("hackernews", docs)
        scored = _make_scored()

        with patch(
            "bte.modules.workflow_miner.pipeline.llm.extract",
            side_effect=[
                SignalExtractionResult(signals=[_make_signal()]),
                MinerAnalysisResult(candidates=[scored]),
            ],
        ):
            miner = WorkflowMiner(scraper, conn, SAMPLE_PROFILE, adapters=[adapter])
            result = miner.run()

        assert len(result[0].evidence) == 2
        assert result[0].evidence[0].url == "https://example.com/hackernews"
        assert result[0].evidence[0].quote == "takes hours"
        assert result[0].evidence[1].quote == "so tedious"

        scraper.close()

    def test_kill_list_filtering(self):
        conn = _make_conn()
        scraper = _make_scraper()

        # Pre-store a killed candidate
        killed = DomainCandidate(
            id="killed-001",
            industry="photography",
            role="photographer",
            workflow="photo culling",
            pain_intensity=Score(value=0.5, reasoning="ok"),
            market_size=Estimate(low=100, mid=500, high=1000, unit="people", reasoning="est"),
            capability_match=Score(value=0.5, reasoning="ok"),
            competition_density=Score(value=0.5, reasoning="ok"),
            evidence=[],
            status=DomainStatus.KILLED,
            kill_reason="not viable",
        )
        store_model(conn, "domain_candidates", killed)

        docs = [SourceDocument(source="hackernews", url="https://x.com", title="Job", content="Manual")]
        adapter = FakeAdapter("hackernews", docs)

        # One matching killed workflow, one new workflow
        scored_killed = _make_scored(workflow="photo culling", industry="photography")
        scored_new = _make_scored(workflow="video editing", industry="video production")

        # Fuzzy filter says "video editing" is NOT similar to killed "photo culling"
        fuzzy_result = KillFilterResult(matches=[
            KillMatchResult(
                candidate_workflow="video editing",
                is_similar=False,
                reasoning="different media type",
            ),
        ])

        with patch(
            "bte.modules.workflow_miner.pipeline.llm.extract",
            side_effect=[
                SignalExtractionResult(signals=[_make_signal()]),
                MinerAnalysisResult(candidates=[scored_killed, scored_new]),
                fuzzy_result,
            ],
        ):
            miner = WorkflowMiner(scraper, conn, SAMPLE_PROFILE, adapters=[adapter])
            result = miner.run()

        # Only the non-killed candidate should survive
        assert len(result) == 1
        assert result[0].workflow == "video editing"

        scraper.close()

    def test_deduplication(self):
        """Signals from multiple sources for the same workflow should be merged by Phase 2."""
        conn = _make_conn()
        scraper = _make_scraper()

        # Two adapters with docs about the same workflow
        indeed_docs = [SourceDocument(
            source="hackernews", url="https://hn.algolia.com/1", title="Data Entry", content="Manual entry"
        )]
        reddit_docs = [SourceDocument(
            source="stackexchange", url="https://api.stackexchange.com/1", title="Tedious entry", content="Manual data entry"
        )]
        adapter1 = FakeAdapter("hackernews", indeed_docs)
        adapter2 = FakeAdapter("stackexchange", reddit_docs)

        signal1 = _make_signal(source="hackernews", workflow="data entry")
        signal2 = _make_signal(source="stackexchange", workflow="data entry")

        # Phase 2 should merge them into one candidate
        merged = _make_scored(workflow="data entry")

        # Phase 1: all 2 docs fit in one batch (batch_size=5), returns both signals
        # Phase 2: scores and merges into one candidate
        with patch(
            "bte.modules.workflow_miner.pipeline.llm.extract",
            side_effect=[
                SignalExtractionResult(signals=[signal1, signal2]),
                MinerAnalysisResult(candidates=[merged]),
            ],
        ):
            miner = WorkflowMiner(scraper, conn, SAMPLE_PROFILE, adapters=[adapter1, adapter2])
            result = miner.run()

        # Dedup means one candidate, not two
        assert len(result) == 1
        assert result[0].workflow == "data entry"

        scraper.close()

    def test_no_sources_raises_error(self):
        conn = _make_conn()
        scraper = _make_scraper()

        adapter = FakeAdapter("empty", [])

        miner = WorkflowMiner(scraper, conn, SAMPLE_PROFILE, adapters=[adapter])

        try:
            miner.run()
            assert False, "Should have raised MinerError"
        except MinerError:
            pass

        scraper.close()

    def test_failing_adapter_continues(self):
        """A failing adapter shouldn't prevent other adapters from running."""
        conn = _make_conn()
        scraper = _make_scraper()

        good_docs = [SourceDocument(
            source="hackernews", url="https://x.com", title="Job", content="Manual"
        )]
        good_adapter = FakeAdapter("hackernews", good_docs)
        bad_adapter = FailingAdapter()

        scored = _make_scored()

        with patch(
            "bte.modules.workflow_miner.pipeline.llm.extract",
            side_effect=[
                SignalExtractionResult(signals=[_make_signal()]),
                MinerAnalysisResult(candidates=[scored]),
            ],
        ):
            miner = WorkflowMiner(scraper, conn, SAMPLE_PROFILE, adapters=[bad_adapter, good_adapter])
            result = miner.run()

        assert len(result) == 1

        scraper.close()

    def test_no_signals_returns_empty(self):
        """If Phase 1 finds no signals, return empty without calling Phase 2."""
        conn = _make_conn()
        scraper = _make_scraper()

        docs = [SourceDocument(source="hackernews", url="https://x.com", title="Job", content="Nothing")]
        adapter = FakeAdapter("hackernews", docs)

        with patch(
            "bte.modules.workflow_miner.pipeline.llm.extract",
            return_value=SignalExtractionResult(signals=[]),
        ) as mock_extract:
            miner = WorkflowMiner(scraper, conn, SAMPLE_PROFILE, adapters=[adapter])
            result = miner.run()

        assert result == []
        # Only Phase 1 should be called, not Phase 2
        mock_extract.assert_called_once()

        scraper.close()
