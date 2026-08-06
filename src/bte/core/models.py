"""Core data contracts for BTE modules.

Derived from specification section 5.1. These Pydantic models define the
structured data interfaces between modules.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, model_validator


# --- Enums ---


class DomainStatus(str, Enum):
    NEW = "new"
    INVESTIGATING = "investigating"
    TESTING = "testing"
    ACTIVE = "active"
    KILLED = "killed"


class KillCategory(str, Enum):
    NO_CAPABILITY_MATCH = "no capability match"
    MARKET_TOO_SMALL = "market too small"
    TOO_COMPETITIVE = "too competitive"
    NO_WILLINGNESS_TO_PAY = "no willingness to pay"
    OTHER = "other"


class ExperimentStage(str, Enum):
    MVE = "mve"
    PROTOTYPE = "prototype"
    PRODUCT = "product"
    KILLED = "killed"


class SignalTrajectory(str, Enum):
    RISING = "rising"
    FLAT = "flat"
    DECLINING = "declining"


class SignalSource(str, Enum):
    MVE_ANALYTICS = "mve_analytics"
    PROTOTYPE_USAGE = "prototype_usage"
    OUTREACH_RESPONSE = "outreach_response"
    CONVERSATION = "conversation"
    PARTNERSHIP = "partnership"
    OPERATOR_ANNOTATION = "operator_annotation"


class SignalType(str, Enum):
    DEMAND = "demand"
    ENGAGEMENT = "engagement"
    WILLINGNESS_TO_PAY = "willingness_to_pay"
    ORGANIC_GROWTH = "organic_growth"


class RelationshipState(str, Enum):
    NEW = "new"
    OUTREACH = "outreach"
    ENGAGED = "engaged"
    WARM = "warm"
    COLD = "cold"
    CONVERTED = "converted"


# --- Supporting types ---


class Evidence(BaseModel):
    source: str
    url: str | None = None
    quote: str
    retrieved_at: datetime = Field(default_factory=datetime.now)


class Estimate(BaseModel):
    low: float
    mid: float
    high: float
    unit: str
    reasoning: str


class Score(BaseModel):
    value: float = Field(ge=0.0, le=1.0)
    reasoning: str


class KillReason(BaseModel):
    category: KillCategory
    detail: str = ""


class Solution(BaseModel):
    name: str
    description: str
    shortcomings: list[str]
    price: str | None = None


class Persona(BaseModel):
    role: str
    industry: str
    description: str
    budget_authority: bool = False
    technical_sophistication: str = "medium"


class Channel(BaseModel):
    name: str
    type: str  # "community", "social", "direct", "event", etc.
    url: str | None = None
    estimated_reach: str | None = None


# --- Core domain types (spec section 5.1) ---


class DomainCandidate(BaseModel):
    id: str
    industry: str
    role: str
    workflow: str
    pain_intensity: Score
    market_size: Estimate
    willingness_to_pay: Score = Field(
        default_factory=lambda: Score(value=0.0, reasoning="not assessed")
    )
    capability_match: Score
    competition_density: Score
    evidence: list[Evidence]
    status: DomainStatus = DomainStatus.NEW
    kill_reason: KillReason | None = None
    killed_at: datetime | None = None
    created_at: datetime = Field(default_factory=datetime.now)

    @model_validator(mode="before")
    @classmethod
    def migrate_kill_reason(cls, data: dict) -> dict:
        """Migrate old plain-string kill_reason to KillReason model."""
        if isinstance(data, dict) and isinstance(data.get("kill_reason"), str):
            data["kill_reason"] = {"category": "other", "detail": data["kill_reason"]}
        return data


class PainPoint(BaseModel):
    id: str
    domain_candidate_id: str
    description: str
    user_language: list[str]
    frequency: Score
    intensity: Score
    current_solutions: list[Solution]
    willingness_to_pay: Estimate
    persona: Persona
    channels: list[Channel]
    evidence: list[Evidence]
    created_at: datetime = Field(default_factory=datetime.now)


class KillCriteria(BaseModel):
    description: str
    metric: str
    threshold: float
    timeframe_days: int


class StageTransition(BaseModel):
    from_stage: ExperimentStage
    to_stage: ExperimentStage
    reason: str
    timestamp: datetime = Field(default_factory=datetime.now)


class CompositeScore(BaseModel):
    demand: float = 0.0
    engagement: float = 0.0
    willingness_to_pay: float = 0.0
    organic_growth: float = 0.0
    overall: float = 0.0


class Experiment(BaseModel):
    id: str
    pain_point_id: str
    stage: ExperimentStage = ExperimentStage.MVE
    kill_criteria: list[KillCriteria]
    signal_score: CompositeScore = Field(default_factory=CompositeScore)
    signal_trajectory: SignalTrajectory = SignalTrajectory.FLAT
    created_at: datetime = Field(default_factory=datetime.now)
    stage_transitions: list[StageTransition] = Field(default_factory=list)


class Signal(BaseModel):
    id: str
    experiment_id: str
    source: SignalSource
    type: SignalType
    value: dict[str, Any]
    timestamp: datetime = Field(default_factory=datetime.now)
    raw_evidence: str


class Interaction(BaseModel):
    date: datetime
    type: str  # "email", "call", "meeting", "dm", etc.
    notes: str
    experiment_id: str | None = None


class Match(BaseModel):
    experiment_id: str
    score: float
    rationale: str


class Contact(BaseModel):
    id: str
    name: str
    role: str
    industry: str
    interests: list[str] = Field(default_factory=list)
    interaction_history: list[Interaction] = Field(default_factory=list)
    experiment_matches: list[Match] = Field(default_factory=list)
    relationship_state: RelationshipState = RelationshipState.NEW


class Template(BaseModel):
    variant: str
    subject: str | None = None
    body: str


class PlatformCopy(BaseModel):
    platform: str
    copy: str


class CaseStudy(BaseModel):
    experiment_id: str
    title: str
    summary: str
    outcome: str


class PitchMaterials(BaseModel):
    experiment_id: str
    domain: str
    value_proposition: str
    elevator_pitch: str
    email_templates: list[Template] = Field(default_factory=list)
    social_copy: list[PlatformCopy] = Field(default_factory=list)
    capability_overview: str = ""
    roi_framing: str = ""
    social_proof: list[CaseStudy] = Field(default_factory=list)
