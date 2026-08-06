"""Portfolio Manager module-specific models.

These models stay in the module (not core/models.py) per file boundary
constraint for concurrent execution with T-002-03.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field

from bte.core.models import CompositeScore, KillCriteria, SignalTrajectory


class RecommendationType(str, Enum):
    DOUBLE_DOWN = "double_down"
    CONTINUE = "continue"
    PIVOT = "pivot"
    KILL = "kill"


class KillCriteriaStatus(BaseModel):
    """Evaluation result for a single KillCriteria against current scores."""

    criteria: KillCriteria
    metric_value: float | None  # None if metric can't be resolved
    breached: bool
    days_elapsed: int
    resolvable: bool


class PivotSuggestion(BaseModel):
    """LLM-generated suggestion for redirecting an experiment."""

    strong_dimension: str
    score: float
    suggestion: str


class Recommendation(BaseModel):
    """Per-experiment recommendation with evidence."""

    experiment_id: str
    recommendation: RecommendationType
    evidence: str
    scores: CompositeScore
    trajectory: SignalTrajectory
    kill_criteria_status: list[KillCriteriaStatus]
    days_active: int
    pivot_suggestion: PivotSuggestion | None = None


class PortfolioHealth(BaseModel):
    """Portfolio-level health metrics."""

    active_count: int
    max_concurrent: int
    pipeline_candidates: int
    experiments_created_30d: int
    experiments_killed_30d: int
    over_invested_experiments: list[str] = Field(default_factory=list)
    velocity_healthy: bool


class ResourceAllocation(BaseModel):
    """Recommended time allocation for a single experiment."""

    experiment_id: str
    percentage: float
    recommendation: RecommendationType


class PortfolioReview(BaseModel):
    """Complete weekly portfolio review."""

    review_date: datetime
    recommendations: list[Recommendation]
    portfolio_health: PortfolioHealth
    resource_allocation: list[ResourceAllocation]
    briefing: str


class ReviewDecision(BaseModel):
    """Operator's recorded decision for an experiment review."""

    id: str
    experiment_id: str
    review_date: datetime
    recommendation: RecommendationType
    decision: RecommendationType
    override_reason: str = ""
    notes: str = ""
