"""Internal pipeline types for the Workflow Miner.

These are intermediate data models used within the mining pipeline.
Only the final DomainCandidate objects (from core.models) are persisted to the DB.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from bte.core.models import Estimate, Score


class SourceDocument(BaseModel):
    """Normalized raw input from any data source."""

    source: str  # "indeed", "upwork", "reddit"
    url: str
    title: str
    content: str
    metadata: dict[str, Any] = {}


class WorkflowSignal(BaseModel):
    """A manual/expensive workflow identified from source data (Phase 1 output)."""

    industry: str
    role: str
    workflow: str
    pain_indicators: list[str]
    automation_potential: str
    source: str
    url: str


class SignalExtractionResult(BaseModel):
    """Wrapper for llm.extract() — extracts workflow signals from source docs."""

    signals: list[WorkflowSignal]


class ScoredCandidate(BaseModel):
    """Scored and deduplicated candidate (Phase 2 output)."""

    industry: str
    role: str
    workflow: str
    pain_intensity: Score
    market_size: Estimate
    willingness_to_pay: Score
    capability_match: Score
    competition_density: Score
    evidence_quotes: list[str]
    evidence_urls: list[str]
    reasoning: str


class MinerAnalysisResult(BaseModel):
    """Wrapper for Phase 2 llm.extract() — returns scored candidates."""

    candidates: list[ScoredCandidate]


class KillMatchResult(BaseModel):
    """Per-candidate result from LLM fuzzy kill matching."""

    candidate_workflow: str
    is_similar: bool
    matched_killed_workflow: str = ""
    reasoning: str = ""


class KillFilterResult(BaseModel):
    """Wrapper for LLM fuzzy kill filter — one result per candidate."""

    matches: list[KillMatchResult]
