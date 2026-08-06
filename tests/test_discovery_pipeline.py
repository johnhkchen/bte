"""Tests for the customer discovery LLM pipeline functions."""

from __future__ import annotations

from unittest.mock import call, patch

from bte.core.models import (
    Channel,
    DomainCandidate,
    Estimate,
    Persona,
    Score,
    Solution,
)
from bte.modules.customer_discovery.models import (
    CommunityPost,
    ComplaintExtractionResult,
    ComplaintSnippet,
    DiscoveryAnalysisResult,
    PainPointAnalysis,
)
from bte.modules.customer_discovery.pipeline import (
    _cap_snippets,
    build_pain_points,
    extract_complaints,
)

# --- Fixtures ---

SAMPLE_DOMAIN_CANDIDATE = DomainCandidate(
    id="dc-001",
    industry="photography",
    role="wedding photographer",
    workflow="photo culling and editing",
    pain_intensity=Score(value=0.8, reasoning="high"),
    market_size=Estimate(low=1000, mid=5000, high=10000, unit="USD", reasoning="est"),
    capability_match=Score(value=0.7, reasoning="good"),
    competition_density=Score(value=0.5, reasoning="moderate"),
    evidence=[],
)


def _make_post(source: str = "reddit", title: str = "Test", content: str = "Pain") -> CommunityPost:
    return CommunityPost(
        source=source,
        url=f"https://example.com/{source}/{title.lower().replace(' ', '-')}",
        title=title,
        content=content,
    )


def _make_snippet(source: str = "reddit", desc: str = "It hurts") -> ComplaintSnippet:
    return ComplaintSnippet(
        pain_description=desc,
        user_language=["it hurts", "so frustrating"],
        current_solution="manual workaround",
        source=source,
        url=f"https://example.com/{source}/post",
    )


def _make_extraction_result(snippets: list[ComplaintSnippet]) -> ComplaintExtractionResult:
    return ComplaintExtractionResult(snippets=snippets)


def _make_analysis_result(count: int = 2) -> DiscoveryAnalysisResult:
    pain_points = []
    for i in range(count):
        pain_points.append(PainPointAnalysis(
            theme=f"Pain {i + 1}",
            description=f"Description of pain {i + 1}",
            user_language=[f"phrase {i + 1}a", f"phrase {i + 1}b"],
            frequency=Score(value=0.7, reasoning="common"),
            intensity=Score(value=0.8, reasoning="high"),
            current_solutions=[
                Solution(name="Manual", description="Do it by hand", shortcomings=["slow"])
            ],
            willingness_to_pay=Estimate(
                low=20, mid=50, high=100, unit="USD/month", reasoning="based on current spend"
            ),
            persona=Persona(
                role="Solo photographer",
                industry="Photography",
                description=f"Persona for pain {i + 1}",
            ),
            channels=[Channel(name="r/photography", type="community")],
            evidence_urls=["https://example.com/post1"],
            source_names=["reddit", "g2"],
        ))
    return DiscoveryAnalysisResult(pain_points=pain_points)


# --- extract_complaints ---


class TestExtractComplaints:
    def test_extracts_from_single_batch(self):
        posts = [_make_post() for _ in range(3)]
        snippet = _make_snippet()
        mock_result = _make_extraction_result([snippet])

        with patch(
            "bte.modules.customer_discovery.pipeline.llm.extract",
            return_value=mock_result,
        ) as mock_extract:
            result = extract_complaints(posts, batch_size=5)

        assert len(result) == 1
        assert result[0].pain_description == "It hurts"
        mock_extract.assert_called_once()

    def test_batching(self):
        posts = [_make_post(title=f"Post {i}") for i in range(12)]
        mock_result = _make_extraction_result([_make_snippet()])

        with patch(
            "bte.modules.customer_discovery.pipeline.llm.extract",
            return_value=mock_result,
        ) as mock_extract:
            result = extract_complaints(posts, batch_size=5)

        # 12 posts / batch_size 5 = 3 batches
        assert mock_extract.call_count == 3
        assert len(result) == 3  # one snippet per batch

    def test_empty_posts(self):
        with patch(
            "bte.modules.customer_discovery.pipeline.llm.extract",
        ) as mock_extract:
            result = extract_complaints([])

        assert result == []
        mock_extract.assert_not_called()

    def test_preserves_source_and_url(self):
        posts = [_make_post(source="g2", title="Review")]
        snippet = ComplaintSnippet(
            pain_description="Slow export",
            user_language=["takes forever to export"],
            source="g2",
            url="https://example.com/g2/review",
        )
        mock_result = _make_extraction_result([snippet])

        with patch(
            "bte.modules.customer_discovery.pipeline.llm.extract",
            return_value=mock_result,
        ):
            result = extract_complaints(posts)

        assert result[0].source == "g2"
        assert "g2" in result[0].url

    def test_aggregates_snippets_across_batches(self):
        posts = [_make_post(title=f"Post {i}") for i in range(8)]
        s1 = _make_snippet(desc="Pain A")
        s2 = _make_snippet(desc="Pain B")

        with patch(
            "bte.modules.customer_discovery.pipeline.llm.extract",
            side_effect=[
                _make_extraction_result([s1]),
                _make_extraction_result([s2]),
            ],
        ):
            result = extract_complaints(posts, batch_size=5)

        assert len(result) == 2
        assert result[0].pain_description == "Pain A"
        assert result[1].pain_description == "Pain B"


# --- build_pain_points ---


class TestBuildPainPoints:
    def test_clusters_into_pain_points(self):
        snippets = [
            _make_snippet(source="reddit", desc="Culling is slow"),
            _make_snippet(source="g2", desc="Export takes too long"),
        ]
        mock_result = _make_analysis_result(2)

        with patch(
            "bte.modules.customer_discovery.pipeline.llm.extract",
            return_value=mock_result,
        ):
            result = build_pain_points(snippets, SAMPLE_DOMAIN_CANDIDATE)

        assert len(result) == 2
        assert isinstance(result[0], PainPointAnalysis)
        assert result[0].theme == "Pain 1"

    def test_empty_snippets(self):
        with patch(
            "bte.modules.customer_discovery.pipeline.llm.extract",
        ) as mock_extract:
            result = build_pain_points([], SAMPLE_DOMAIN_CANDIDATE)

        assert result == []
        mock_extract.assert_not_called()

    def test_prompt_includes_domain_context(self):
        snippets = [_make_snippet()]
        mock_result = _make_analysis_result(1)

        with patch(
            "bte.modules.customer_discovery.pipeline.llm.extract",
            return_value=mock_result,
        ) as mock_extract:
            build_pain_points(snippets, SAMPLE_DOMAIN_CANDIDATE)

        prompt_arg = mock_extract.call_args[0][0]
        assert "photography" in prompt_arg
        assert "wedding photographer" in prompt_arg

    def test_prompt_includes_cross_source_instruction(self):
        """The analysis system prompt should instruct cross-source weighting."""
        snippets = [
            _make_snippet(source="reddit"),
            _make_snippet(source="g2"),
        ]
        mock_result = _make_analysis_result(1)

        with patch(
            "bte.modules.customer_discovery.pipeline.llm.extract",
            return_value=mock_result,
        ) as mock_extract:
            build_pain_points(snippets, SAMPLE_DOMAIN_CANDIDATE)

        # The system kwarg should mention cross-source
        system_arg = mock_extract.call_args[1].get("system", "")
        assert "cross-source" in system_arg.lower() or "multiple sources" in system_arg.lower()


# --- _cap_snippets ---


class TestCapSnippets:
    def test_no_cap_when_under_limit(self):
        snippets = [_make_snippet() for _ in range(5)]
        result = _cap_snippets(snippets, 10)
        assert len(result) == 5

    def test_caps_at_limit(self):
        snippets = [_make_snippet() for _ in range(300)]
        result = _cap_snippets(snippets, 200)
        assert len(result) == 200

    def test_round_robin_source_diversity(self):
        """When capping, snippets from different sources should be interleaved."""
        reddit_snippets = [_make_snippet(source="reddit", desc=f"r{i}") for i in range(100)]
        g2_snippets = [_make_snippet(source="g2", desc=f"g{i}") for i in range(100)]
        se_snippets = [_make_snippet(source="stackexchange", desc=f"s{i}") for i in range(100)]
        all_snippets = reddit_snippets + g2_snippets + se_snippets

        result = _cap_snippets(all_snippets, 9)
        sources = [s.source for s in result]
        # Round-robin should give 3 from each source
        assert sources.count("reddit") == 3
        assert sources.count("g2") == 3
        assert sources.count("stackexchange") == 3

    def test_handles_uneven_sources(self):
        """When one source has fewer items, other sources fill the cap."""
        reddit_snippets = [_make_snippet(source="reddit", desc=f"r{i}") for i in range(2)]
        g2_snippets = [_make_snippet(source="g2", desc=f"g{i}") for i in range(100)]
        all_snippets = reddit_snippets + g2_snippets

        result = _cap_snippets(all_snippets, 10)
        assert len(result) == 10
        sources = [s.source for s in result]
        assert sources.count("reddit") == 2
        assert sources.count("g2") == 8
