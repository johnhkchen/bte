# Structure: T-002-03 Threshold System and Assessments

## Files Modified

### `src/bte/modules/signal_evaluator/models.py`

Add new models and defaults. Existing models unchanged.

```
+ AlertType (StrEnum): "kill", "advance"

+ ThresholdAlert(BaseModel):
    experiment_id: str
    alert_type: AlertType
    reason: str
    details: dict[str, Any]
    triggered_at: datetime = now()

+ AdvanceThreshold(BaseModel):
    dimension_minimums: dict[str, float]   # dimension name → minimum score

+ DimensionAnalysis(BaseModel):
    dimension: str
    score: float
    trajectory: SignalTrajectory
    evidence: list[Signal]                 # Top supporting signals

+ ExperimentAssessment(BaseModel):
    experiment_id: str
    generated_at: datetime = now()
    working: list[DimensionAnalysis]
    not_working: list[DimensionAnalysis]
    notable_signals: list[Signal]
    rank: int
    total_active: int
    overall_score: float
    trajectory: SignalTrajectory

+ DEFAULT_ADVANCE_THRESHOLDS: dict[ExperimentStage, AdvanceThreshold]
    MVE: {demand: 0.3, willingness_to_pay: 0.2}
    PROTOTYPE: {engagement: 0.4, willingness_to_pay: 0.4, organic_growth: 0.2}

+ SCORE_DIMENSIONS: list[str]
    ["demand", "engagement", "willingness_to_pay", "organic_growth"]

+ STRONG_THRESHOLD: float = 0.4
+ WEAK_THRESHOLD: float = 0.3
+ MAX_EVIDENCE_PER_DIMENSION: int = 5
+ MAX_NOTABLE_SIGNALS: int = 10
```

### `src/bte/modules/signal_evaluator/__init__.py`

Add re-exports for new public API:

```
+ from .thresholds import evaluate_thresholds
+ from .assessments import generate_assessment, generate_all_assessments
+ from .models import ThresholdAlert, ExperimentAssessment, AdvanceThreshold, DimensionAnalysis
```

Update `__all__` accordingly.

## Files Created

### `src/bte/modules/signal_evaluator/thresholds.py`

Threshold evaluation logic. Two responsibilities:
1. Check kill criteria against current scores + time elapsed.
2. Check advance thresholds against current scores.

```
Public functions:
    evaluate_thresholds(
        conn, experiment_id,
        advance_thresholds: dict[ExperimentStage, AdvanceThreshold] | None = None,
        now: datetime | None = None,   # injectable for testing
    ) → list[ThresholdAlert]

Internal functions:
    _check_kill_criteria(experiment, now) → list[ThresholdAlert]
        For each KillCriteria in experiment.kill_criteria:
            - Map metric to CompositeScore field (skip unrecognized)
            - If elapsed >= timeframe_days AND score < threshold → kill alert

    _check_advance_threshold(experiment, advance_thresholds) → ThresholdAlert | None
        Look up advance threshold for experiment.stage.
        If all dimension_minimums are met → advance alert.
        KILLED/PRODUCT stages have no advance threshold.

    _get_dimension_score(experiment, dimension) → float
        Read CompositeScore field by dimension name string.
```

Dependencies: experiments.get_experiment, models (ThresholdAlert, AdvanceThreshold,
DEFAULT_ADVANCE_THRESHOLDS), core.models (ExperimentStage).

### `src/bte/modules/signal_evaluator/assessments.py`

Assessment generation. Computes structured analysis from scored data.

```
Public functions:
    generate_assessment(
        conn, experiment_id,
        sensitivity: float = DEFAULT_SENSITIVITY,
    ) → ExperimentAssessment

    generate_all_assessments(
        conn,
        sensitivity: float = DEFAULT_SENSITIVITY,
    ) → list[ExperimentAssessment]

Internal functions:
    _analyze_dimension(
        dimension, current_score, previous_score, signals, sensitivity
    ) → DimensionAnalysis
        Compute per-dimension trajectory from current vs previous snapshot.
        Select top evidence signals (most recent, by that dimension type).

    _classify_dimension(score, trajectory) → "working" | "not_working" | None
        ≥ STRONG_THRESHOLD or RISING → "working"
        < WEAK_THRESHOLD and not RISING → "not_working"
        Otherwise → None (omitted)

    _find_notable_signals(signals) → list[Signal]
        Filter for WTP type, organic_growth type.
        Cap at MAX_NOTABLE_SIGNALS, most recent first.

    _rank_experiment(conn, experiment_id) → tuple[int, int]
        List all active experiments, sort by overall score descending.
        Return (rank, total_active). rank is 1-based.
```

Dependencies: experiments (get_experiment, list_experiments), signals (list_signals),
scoring (get_latest_snapshot), models (ExperimentAssessment, DimensionAnalysis, etc.),
core.models (Signal, ExperimentStage, SignalTrajectory).

### `tests/test_thresholds.py`

Test classes:

```
TestCheckKillCriteria:
    - test_kill_triggered: score below threshold, past timeframe → kill alert
    - test_no_kill_within_grace_period: score below threshold, before timeframe → no alert
    - test_no_kill_above_threshold: score above threshold, past timeframe → no alert
    - test_multiple_kill_criteria_one_triggers: only breached one triggers
    - test_unrecognized_metric_skipped: unknown metric → no alert
    - test_overall_metric: metric="overall" checks overall score

TestCheckAdvanceThreshold:
    - test_advance_triggered: all dimensions above minimums → advance alert
    - test_advance_not_triggered: one dimension below → no advance
    - test_no_advance_for_killed: KILLED stage → no advance alert
    - test_no_advance_for_product: PRODUCT stage → no advance alert (terminal)
    - test_custom_advance_thresholds: operator overrides defaults

TestEvaluateThresholds:
    - test_both_kill_and_advance: can produce both alert types
    - test_no_alerts: healthy experiment, no triggers
    - test_injectable_now: time injection for deterministic tests
```

### `tests/test_assessments.py`

Test classes:

```
TestDimensionAnalysis:
    - test_strong_dimension: high score → in working list
    - test_weak_dimension: low score + not rising → in not_working
    - test_rising_low_score: low score but rising → in working (not not_working)
    - test_middle_ground_omitted: medium score, flat → neither list
    - test_evidence_capped: only top N signals included

TestNotableSignals:
    - test_wtp_signals_notable: WTP type signals always included
    - test_organic_growth_notable: organic_growth type always included
    - test_demand_not_notable: demand signals not auto-notable
    - test_capped_at_max: no more than MAX_NOTABLE_SIGNALS

TestRanking:
    - test_single_experiment: rank 1 of 1
    - test_multiple_experiments: correct rank ordering
    - test_killed_excluded: killed experiments not in ranking

TestGenerateAssessment:
    - test_full_assessment: end-to-end with known signal data
    - test_assessment_with_no_signals: empty experiment → empty lists
```

## Module Boundary

All new code stays within `src/bte/modules/signal_evaluator/` and `tests/`.
No changes to `core/models.py`, `core/db.py`, or `core/config.py`.

## Dependency Graph (within signal_evaluator)

```
models.py (data contracts, defaults)
    ↑
experiments.py ← thresholds.py → models.py
    ↑                ↑
signals.py      scoring.py
    ↑                ↑
assessments.py ──────┘
    ↑
__init__.py (re-exports)
```

No circular dependencies. thresholds.py and assessments.py are siblings that both
depend on experiments, signals, scoring, and models.
