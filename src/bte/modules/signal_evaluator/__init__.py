"""Module 2C: Signal Evaluator.

Central nervous system of the BTE. Maintains scored ranking of all active
experiments across all domains.
"""

from bte.modules.signal_evaluator.assessments import (
    generate_all_assessments,
    generate_assessment,
)
from bte.modules.signal_evaluator.experiments import (
    create_experiment,
    get_experiment,
    list_experiments,
    update_experiment_stage,
)
from bte.modules.signal_evaluator.models import (
    AdvanceThreshold,
    DimensionAnalysis,
    ExperimentAssessment,
    ScoreSnapshot,
    ScoringResult,
    ThresholdAlert,
)
from bte.modules.signal_evaluator.scoring import (
    get_latest_snapshot,
    list_snapshots,
    score_all_active,
    score_experiment,
)
from bte.modules.signal_evaluator.signals import (
    list_signals,
    record_signal,
)
from bte.modules.signal_evaluator.thresholds import (
    evaluate_thresholds,
)

__all__ = [
    "AdvanceThreshold",
    "DimensionAnalysis",
    "ExperimentAssessment",
    "ScoreSnapshot",
    "ScoringResult",
    "ThresholdAlert",
    "create_experiment",
    "evaluate_thresholds",
    "generate_all_assessments",
    "generate_assessment",
    "get_experiment",
    "get_latest_snapshot",
    "list_experiments",
    "list_signals",
    "list_snapshots",
    "record_signal",
    "score_all_active",
    "score_experiment",
    "update_experiment_stage",
]
