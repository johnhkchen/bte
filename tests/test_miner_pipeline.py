"""Tests for the workflow miner LLM pipeline functions."""

from __future__ import annotations

from unittest.mock import patch

from bte.core.config import Capability, OperatorProfile
from bte.core.models import Estimate, Score
from bte.modules.workflow_miner.models import (
    MinerAnalysisResult,
    ScoredCandidate,
    SignalExtractionResult,
    SourceDocument,
    WorkflowSignal,
)
from bte.modules.workflow_miner.pipeline import (
    _cap_signals,
    extract_signals,
    score_candidates,
)

# --- Fixtures ---


def _make_doc(source: str = "indeed", title: str = "Job", content: str = "Manual work") -> SourceDocument:
    return SourceDocument(
        source=source,
        url=f"https://example.com/{source}/{title.lower().replace(' ', '-')}",
        title=title,
        content=content,
    )


def _make_signal(
    source: str = "indeed", workflow: str = "photo culling"
) -> WorkflowSignal:
    return WorkflowSignal(
        industry="photography",
        role="photographer",
        workflow=workflow,
        pain_indicators=["takes hours", "tedious"],
        automation_potential="LLM could classify images",
        source=source,
        url=f"https://example.com/{source}/post",
    )


def _make_scored(workflow: str = "photo culling") -> ScoredCandidate:
    return ScoredCandidate(
        industry="photography",
        role="photographer",
        workflow=workflow,
        pain_intensity=Score(value=0.8, reasoning="high pain"),
        market_size=Estimate(low=1000, mid=5000, high=10000, unit="businesses", reasoning="est"),
        willingness_to_pay=Score(value=0.7, reasoning="paying for tools"),
        capability_match=Score(value=0.9, reasoning="strong match"),
        competition_density=Score(value=0.3, reasoning="few competitors"),
        evidence_quotes=["takes hours"],
        evidence_urls=["https://example.com/post"],
        reasoning="Strong opportunity",
    )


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


# --- extract_signals ---


class TestExtractSignals:
    def test_extracts_from_single_batch(self):
        docs = [_make_doc() for _ in range(3)]
        signal = _make_signal()
        mock_result = SignalExtractionResult(signals=[signal])

        with patch(
            "bte.modules.workflow_miner.pipeline.llm.extract",
            return_value=mock_result,
        ) as mock_extract:
            result = extract_signals(docs, batch_size=5)

        assert len(result) == 1
        assert result[0].workflow == "photo culling"
        mock_extract.assert_called_once()

    def test_batching(self):
        docs = [_make_doc(title=f"Job {i}") for i in range(12)]
        mock_result = SignalExtractionResult(signals=[_make_signal()])

        with patch(
            "bte.modules.workflow_miner.pipeline.llm.extract",
            return_value=mock_result,
        ) as mock_extract:
            result = extract_signals(docs, batch_size=5)

        # 12 docs / batch_size 5 = 3 batches
        assert mock_extract.call_count == 3
        assert len(result) == 3  # one signal per batch

    def test_empty_docs(self):
        with patch(
            "bte.modules.workflow_miner.pipeline.llm.extract",
        ) as mock_extract:
            result = extract_signals([])

        assert result == []
        mock_extract.assert_not_called()

    def test_aggregates_signals_across_batches(self):
        docs = [_make_doc(title=f"Job {i}") for i in range(8)]
        s1 = _make_signal(workflow="photo culling")
        s2 = _make_signal(workflow="video editing")

        with patch(
            "bte.modules.workflow_miner.pipeline.llm.extract",
            side_effect=[
                SignalExtractionResult(signals=[s1]),
                SignalExtractionResult(signals=[s2]),
            ],
        ):
            result = extract_signals(docs, batch_size=5)

        assert len(result) == 2
        assert result[0].workflow == "photo culling"
        assert result[1].workflow == "video editing"


# --- score_candidates ---


class TestScoreCandidates:
    def test_scores_signals(self):
        signals = [_make_signal()]
        scored = _make_scored()
        mock_result = MinerAnalysisResult(candidates=[scored])

        with patch(
            "bte.modules.workflow_miner.pipeline.llm.extract",
            return_value=mock_result,
        ) as mock_extract:
            result = score_candidates(signals, SAMPLE_PROFILE)

        assert len(result) == 1
        assert result[0].workflow == "photo culling"
        assert result[0].pain_intensity.value == 0.8
        mock_extract.assert_called_once()

    def test_empty_signals(self):
        with patch(
            "bte.modules.workflow_miner.pipeline.llm.extract",
        ) as mock_extract:
            result = score_candidates([], SAMPLE_PROFILE)

        assert result == []
        mock_extract.assert_not_called()

    def test_prompt_includes_profile(self):
        signals = [_make_signal()]
        mock_result = MinerAnalysisResult(candidates=[_make_scored()])

        with patch(
            "bte.modules.workflow_miner.pipeline.llm.extract",
            return_value=mock_result,
        ) as mock_extract:
            score_candidates(signals, SAMPLE_PROFILE)

        prompt_arg = mock_extract.call_args[0][0]
        assert "TestOp" in prompt_arg
        assert "software" in prompt_arg
        assert "Python" in prompt_arg
        assert "fast prototyping" in prompt_arg

    def test_prompt_includes_signals(self):
        signals = [_make_signal(workflow="document processing")]
        mock_result = MinerAnalysisResult(candidates=[_make_scored()])

        with patch(
            "bte.modules.workflow_miner.pipeline.llm.extract",
            return_value=mock_result,
        ) as mock_extract:
            score_candidates(signals, SAMPLE_PROFILE)

        prompt_arg = mock_extract.call_args[0][0]
        assert "document processing" in prompt_arg
        assert "photography" in prompt_arg

    def test_all_five_scoring_dimensions(self):
        signals = [_make_signal()]
        scored = _make_scored()
        mock_result = MinerAnalysisResult(candidates=[scored])

        with patch(
            "bte.modules.workflow_miner.pipeline.llm.extract",
            return_value=mock_result,
        ):
            result = score_candidates(signals, SAMPLE_PROFILE)

        c = result[0]
        assert 0.0 <= c.pain_intensity.value <= 1.0
        assert c.market_size.low <= c.market_size.mid <= c.market_size.high
        assert 0.0 <= c.willingness_to_pay.value <= 1.0
        assert 0.0 <= c.capability_match.value <= 1.0
        assert 0.0 <= c.competition_density.value <= 1.0


# --- _cap_signals ---


class TestCapSignals:
    def test_no_cap_when_under_limit(self):
        signals = [_make_signal() for _ in range(5)]
        result = _cap_signals(signals, 10)
        assert len(result) == 5

    def test_caps_at_limit(self):
        signals = [_make_signal() for _ in range(300)]
        result = _cap_signals(signals, 200)
        assert len(result) == 200

    def test_round_robin_source_diversity(self):
        indeed = [_make_signal(source="indeed", workflow=f"i{i}") for i in range(100)]
        upwork = [_make_signal(source="upwork", workflow=f"u{i}") for i in range(100)]
        reddit = [_make_signal(source="reddit", workflow=f"r{i}") for i in range(100)]
        all_signals = indeed + upwork + reddit

        result = _cap_signals(all_signals, 9)
        sources = [s.source for s in result]
        assert sources.count("indeed") == 3
        assert sources.count("upwork") == 3
        assert sources.count("reddit") == 3

    def test_handles_uneven_sources(self):
        indeed = [_make_signal(source="indeed", workflow=f"i{i}") for i in range(2)]
        upwork = [_make_signal(source="upwork", workflow=f"u{i}") for i in range(100)]
        all_signals = indeed + upwork

        result = _cap_signals(all_signals, 10)
        assert len(result) == 10
        sources = [s.source for s in result]
        assert sources.count("indeed") == 2
        assert sources.count("upwork") == 8
