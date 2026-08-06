"""Internal pipeline types for customer discovery.

These are intermediate data models used within the discovery pipeline.
Only the final PainPoint objects (from core.models) are persisted to the DB.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from bte.core.models import (
    Channel,
    Estimate,
    Persona,
    Score,
    Solution,
)


class CommunityPost(BaseModel):
    """Normalized text unit from any community source."""

    source: str  # "reddit", "g2", "capterra", "stackexchange"
    url: str
    title: str
    content: str  # body text; comments flattened for Reddit
    author_role: str | None = None
    metadata: dict[str, Any] = {}


class ComplaintSnippet(BaseModel):
    """Single complaint extracted from community text (LLM Phase 1 output)."""

    pain_description: str
    user_language: list[str]  # exact phrases from the source
    current_solution: str | None = None
    source: str
    url: str


class ComplaintExtractionResult(BaseModel):
    """Wrapper for llm.extract() — extracts a list of complaint snippets."""

    snippets: list[ComplaintSnippet]


class PainPointAnalysis(BaseModel):
    """Clustered pain point analysis (LLM Phase 2 output).

    Maps directly to the final PainPoint model from core.models,
    with source tracking for cross-source validation.
    """

    theme: str
    description: str
    user_language: list[str]
    frequency: Score
    intensity: Score
    current_solutions: list[Solution]
    willingness_to_pay: Estimate
    persona: Persona
    channels: list[Channel]
    evidence_urls: list[str]
    source_names: list[str]  # which sources contributed to this cluster


class DiscoveryAnalysisResult(BaseModel):
    """Wrapper for Phase 2 llm.extract() — returns clustered pain points."""

    pain_points: list[PainPointAnalysis]
