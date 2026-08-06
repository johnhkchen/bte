"""Signal evaluator module-specific models and defaults."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field

from bte.core.models import CompositeScore, Experiment, ExperimentStage, Signal, SignalTrajectory


class ScoreSnapshot(BaseModel):
    id: str
    experiment_id: str
    scored_at: datetime = Field(default_factory=datetime.now)
    scores: CompositeScore
    signal_count: int


class ScoringResult(BaseModel):
    experiment: Experiment
    snapshot: ScoreSnapshot


# --- Threshold and assessment models ---


class AlertType(str, Enum):
    KILL = "kill"
    ADVANCE = "advance"


class ThresholdAlert(BaseModel):
    experiment_id: str
    alert_type: AlertType
    reason: str
    details: dict[str, Any] = Field(default_factory=dict)
    triggered_at: datetime = Field(default_factory=datetime.now)


class AdvanceThreshold(BaseModel):
    dimension_minimums: dict[str, float]


class DimensionAnalysis(BaseModel):
    dimension: str
    score: float
    trajectory: SignalTrajectory
    evidence: list[Signal]


class ExperimentAssessment(BaseModel):
    experiment_id: str
    generated_at: datetime = Field(default_factory=datetime.now)
    working: list[DimensionAnalysis]
    not_working: list[DimensionAnalysis]
    notable_signals: list[Signal]
    rank: int
    total_active: int
    overall_score: float
    trajectory: SignalTrajectory


# --- Defaults ---

DEFAULT_WEIGHTS: dict[str, float] = {
    "demand": 0.25,
    "engagement": 0.25,
    "willingness_to_pay": 0.25,
    "organic_growth": 0.25,
}

DEFAULT_CAPS: dict[str, float] = {
    "default": 20.0,
}

DEFAULT_SENSITIVITY: float = 0.05

SCORE_DIMENSIONS: list[str] = [
    "demand",
    "engagement",
    "willingness_to_pay",
    "organic_growth",
]

STRONG_THRESHOLD: float = 0.4
WEAK_THRESHOLD: float = 0.3
MAX_EVIDENCE_PER_DIMENSION: int = 5
MAX_NOTABLE_SIGNALS: int = 10

DEFAULT_ADVANCE_THRESHOLDS: dict[ExperimentStage, AdvanceThreshold] = {
    ExperimentStage.MVE: AdvanceThreshold(
        dimension_minimums={"demand": 0.3, "willingness_to_pay": 0.2},
    ),
    ExperimentStage.PROTOTYPE: AdvanceThreshold(
        dimension_minimums={
            "engagement": 0.4,
            "willingness_to_pay": 0.4,
            "organic_growth": 0.2,
        },
    ),
}
