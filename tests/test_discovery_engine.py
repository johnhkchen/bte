"""Integration tests for the DiscoveryEngine orchestrator."""

from __future__ import annotations

import sqlite3
from unittest.mock import MagicMock, patch

import pytest

from bte.core.db import init_db, list_models, load_model, store_model
from bte.core.models import (
    Channel,
    DomainCandidate,
    DomainStatus,
    Estimate,
    Evidence,
    PainPoint,
    Persona,
    Score,
    Solution,
)
from bte.modules.customer_discovery.engine import DiscoveryEngine, DiscoveryError
from bte.modules.customer_discovery.models import (
    CommunityPost,
    ComplaintExtractionResult,
    ComplaintSnippet,
    DiscoveryAnalysisResult,
    PainPointAnalysis,
)


# --- Helpers ---


def _make_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    init_db(conn)
    return conn


def _make_candidate() -> DomainCandidate:
    return DomainCandidate(
        id="dc-test",
        industry="photography",
        role="wedding photographer",
        workflow="photo culling and editing",
        pain_intensity=Score(value=0.8, reasoning="high"),
        market_size=Estimate(low=1000, mid=5000, high=10000, unit="USD", reasoning="est"),
        capability_match=Score(value=0.7, reasoning="good"),
        competition_density=Score(value=0.5, reasoning="moderate"),
        evidence=[],
    )


def _make_adapter(source: str, posts: list[CommunityPost] | None = None, fail: bool = False):
    """Create a mock adapter."""
    adapter = MagicMock()
    adapter.source_name = source
    adapter.make_queries.return_value = [f"https://example.com/{source}/query"]
    if fail:
        adapter.fetch.side_effect = RuntimeError(f"{source} adapter failure")
    else:
        adapter.fetch.return_value = posts or []
    return adapter


def _sample_posts(source: str = "reddit") -> list[CommunityPost]:
    return [
        CommunityPost(
            source=source,
            url=f"https://example.com/{source}/post1",
            title="Pain post",
            content="Culling takes 3 hours per wedding. It's a nightmare.",
        ),
    ]


def _sample_snippets() -> list[ComplaintSnippet]:
    return [
        ComplaintSnippet(
            pain_description="Culling is extremely slow",
            user_language=["takes 3 hours", "nightmare"],
            current_solution="Manual sorting in Lightroom",
            source="reddit",
            url="https://example.com/reddit/post1",
        ),
    ]


def _sample_analysis() -> DiscoveryAnalysisResult:
    return DiscoveryAnalysisResult(pain_points=[
        PainPointAnalysis(
            theme="Slow culling workflow",
            description="Wedding photographers spend 3+ hours per event on photo culling",
            user_language=["takes 3 hours", "nightmare", "so frustrating"],
            frequency=Score(value=0.8, reasoning="mentioned frequently"),
            intensity=Score(value=0.9, reasoning="strong emotional language"),
            current_solutions=[
                Solution(
                    name="Lightroom manual sort",
                    description="Manual star rating in Lightroom",
                    shortcomings=["slow", "tedious", "inconsistent"],
                )
            ],
            willingness_to_pay=Estimate(
                low=20, mid=50, high=100, unit="USD/month",
                reasoning="current Lightroom subscription is $10/month",
            ),
            persona=Persona(
                role="Solo wedding photographer",
                industry="Photography",
                description="Shoots 30+ events/year, spends 3+ hours/event culling",
            ),
            channels=[
                Channel(name="r/WeddingPhotography", type="community"),
                Channel(name="G2 Photography Tools", type="social"),
            ],
            evidence_urls=["https://example.com/reddit/post1"],
            source_names=["reddit"],
        ),
    ])


# --- Tests ---


class TestDiscoveryEngine:
    def test_run_end_to_end(self):
        """Full pipeline: mock adapters + LLM → PainPoints stored in DB."""
        conn = _make_conn()
        candidate = _make_candidate()
        store_model(conn, "domain_candidates", candidate)

        reddit_adapter = _make_adapter("reddit", _sample_posts("reddit"))
        g2_adapter = _make_adapter("g2", _sample_posts("g2"))

        extraction = ComplaintExtractionResult(snippets=_sample_snippets())
        analysis = _sample_analysis()

        with patch(
            "bte.modules.customer_discovery.pipeline.llm.extract",
            side_effect=[extraction, analysis],
        ):
            scraper = MagicMock()
            engine = DiscoveryEngine(scraper, conn, adapters=[reddit_adapter, g2_adapter])
            result = engine.run(candidate)

        assert len(result) == 1
        assert isinstance(result[0], PainPoint)
        assert result[0].domain_candidate_id == "dc-test"
        assert "culling" in result[0].description.lower() or "Culling" in result[0].description
        assert result[0].persona.role == "Solo wedding photographer"

        # Verify stored in DB
        stored = list_models(conn, "pain_points", PainPoint)
        assert len(stored) == 1
        assert stored[0].id == result[0].id
        conn.close()

    def test_source_failure_continues(self):
        """If one adapter raises, others still produce results."""
        conn = _make_conn()
        candidate = _make_candidate()
        store_model(conn, "domain_candidates", candidate)

        failing_adapter = _make_adapter("reddit", fail=True)
        working_adapter = _make_adapter("g2", _sample_posts("g2"))

        extraction = ComplaintExtractionResult(snippets=_sample_snippets())
        analysis = _sample_analysis()

        with patch(
            "bte.modules.customer_discovery.pipeline.llm.extract",
            side_effect=[extraction, analysis],
        ):
            scraper = MagicMock()
            engine = DiscoveryEngine(
                scraper, conn, adapters=[failing_adapter, working_adapter]
            )
            result = engine.run(candidate)

        assert len(result) == 1  # g2 adapter succeeded
        conn.close()

    def test_all_sources_fail_raises(self):
        """When all adapters fail, DiscoveryError is raised."""
        conn = _make_conn()
        candidate = _make_candidate()

        adapter1 = _make_adapter("reddit", fail=True)
        adapter2 = _make_adapter("g2", fail=True)

        scraper = MagicMock()
        engine = DiscoveryEngine(scraper, conn, adapters=[adapter1, adapter2])

        with pytest.raises(DiscoveryError, match="All sources failed"):
            engine.run(candidate)
        conn.close()

    def test_all_sources_return_empty_raises(self):
        """When all adapters return no posts, DiscoveryError is raised."""
        conn = _make_conn()
        candidate = _make_candidate()

        adapter1 = _make_adapter("reddit", posts=[])
        adapter2 = _make_adapter("g2", posts=[])

        scraper = MagicMock()
        engine = DiscoveryEngine(scraper, conn, adapters=[adapter1, adapter2])

        with pytest.raises(DiscoveryError, match="All sources failed"):
            engine.run(candidate)
        conn.close()

    def test_candidate_status_updated(self):
        """After successful run, candidate status is INVESTIGATING."""
        conn = _make_conn()
        candidate = _make_candidate()
        store_model(conn, "domain_candidates", candidate)

        adapter = _make_adapter("reddit", _sample_posts())

        extraction = ComplaintExtractionResult(snippets=_sample_snippets())
        analysis = _sample_analysis()

        with patch(
            "bte.modules.customer_discovery.pipeline.llm.extract",
            side_effect=[extraction, analysis],
        ):
            scraper = MagicMock()
            engine = DiscoveryEngine(scraper, conn, adapters=[adapter])
            engine.run(candidate)

        updated = load_model(conn, "domain_candidates", "dc-test", DomainCandidate)
        assert updated is not None
        assert updated.status == DomainStatus.INVESTIGATING
        conn.close()

    def test_no_complaints_returns_empty(self):
        """When LLM finds no complaints, return empty list (not an error)."""
        conn = _make_conn()
        candidate = _make_candidate()
        store_model(conn, "domain_candidates", candidate)

        adapter = _make_adapter("reddit", _sample_posts())

        # Phase 1 extraction returns empty snippets
        empty_extraction = ComplaintExtractionResult(snippets=[])

        with patch(
            "bte.modules.customer_discovery.pipeline.llm.extract",
            return_value=empty_extraction,
        ):
            scraper = MagicMock()
            engine = DiscoveryEngine(scraper, conn, adapters=[adapter])
            result = engine.run(candidate)

        assert result == []
        # No pain points stored
        stored = list_models(conn, "pain_points", PainPoint)
        assert len(stored) == 0
        conn.close()

    def test_pain_point_has_evidence(self):
        """Each PainPoint should have evidence tracing back to sources."""
        conn = _make_conn()
        candidate = _make_candidate()
        store_model(conn, "domain_candidates", candidate)

        adapter = _make_adapter("reddit", _sample_posts())

        extraction = ComplaintExtractionResult(snippets=_sample_snippets())
        analysis = _sample_analysis()

        with patch(
            "bte.modules.customer_discovery.pipeline.llm.extract",
            side_effect=[extraction, analysis],
        ):
            scraper = MagicMock()
            engine = DiscoveryEngine(scraper, conn, adapters=[adapter])
            result = engine.run(candidate)

        assert len(result[0].evidence) > 0
        assert result[0].evidence[0].url == "https://example.com/reddit/post1"
        conn.close()

    def test_public_api_importable(self):
        """DiscoveryEngine and DiscoveryError should be importable from the package."""
        from bte.modules.customer_discovery import DiscoveryEngine, DiscoveryError

        assert DiscoveryEngine is not None
        assert DiscoveryError is not None
