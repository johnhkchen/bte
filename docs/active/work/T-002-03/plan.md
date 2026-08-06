# Plan: T-002-03 Threshold System and Assessments

## Step 1: Add models and defaults to `models.py`

Add to `src/bte/modules/signal_evaluator/models.py`:
- `AlertType` enum (kill, advance)
- `ThresholdAlert` model
- `AdvanceThreshold` model
- `DimensionAnalysis` model
- `ExperimentAssessment` model
- `DEFAULT_ADVANCE_THRESHOLDS` dict
- Constants: `SCORE_DIMENSIONS`, `STRONG_THRESHOLD`, `WEAK_THRESHOLD`,
  `MAX_EVIDENCE_PER_DIMENSION`, `MAX_NOTABLE_SIGNALS`

Verify: `uv run python -c "from bte.modules.signal_evaluator.models import ThresholdAlert, ExperimentAssessment"`

## Step 2: Implement `thresholds.py`

Create `src/bte/modules/signal_evaluator/thresholds.py`:
- `_get_dimension_score(experiment, dimension)`: Read CompositeScore field by name.
- `_check_kill_criteria(experiment, now)`: Loop kill_criteria, check timeframe + score.
- `_check_advance_threshold(experiment, thresholds)`: Check all dimension minimums met.
- `evaluate_thresholds(conn, experiment_id, ...)`: Public entry point combining both.

Injectable `now` parameter for deterministic testing.

Verify: `uv run python -c "from bte.modules.signal_evaluator.thresholds import evaluate_thresholds"`

## Step 3: Write threshold tests

Create `tests/test_thresholds.py`:
- TestCheckKillCriteria: kill triggered, grace period, above threshold, multiple
  criteria, unrecognized metric, overall metric.
- TestCheckAdvanceThreshold: triggered, not triggered, killed stage, product stage,
  custom thresholds.
- TestEvaluateThresholds: both alerts, no alerts, injectable now.

Use same fixtures as existing tests (_make_conn, _make_pain_point, _make_experiment).
Create experiments with specific kill_criteria and pre-set signal_score values.

Verify: `uv run pytest tests/test_thresholds.py -v`

## Step 4: Implement `assessments.py`

Create `src/bte/modules/signal_evaluator/assessments.py`:
- `_analyze_dimension(dimension, current, previous, signals, sensitivity)`:
  Compute per-dimension trajectory, select top evidence signals.
- `_classify_dimension(score, trajectory)`: Working/not_working/None.
- `_find_notable_signals(signals)`: Filter WTP + organic_growth signals.
- `_rank_experiment(conn, experiment_id)`: Position among active experiments.
- `generate_assessment(conn, experiment_id, ...)`: Public entry, builds full assessment.
- `generate_all_assessments(conn, ...)`: Batch for all active experiments.

Verify: `uv run python -c "from bte.modules.signal_evaluator.assessments import generate_assessment"`

## Step 5: Write assessment tests

Create `tests/test_assessments.py`:
- TestDimensionAnalysis: strong, weak, rising-low, middle-ground, evidence cap.
- TestNotableSignals: WTP notable, organic notable, demand not notable, capped.
- TestRanking: single, multiple, killed excluded.
- TestGenerateAssessment: full end-to-end, no signals case.

Seed experiments with known signals and scores for deterministic assertions.

Verify: `uv run pytest tests/test_assessments.py -v`

## Step 6: Update `__init__.py` exports

Add re-exports for new public API:
- `evaluate_thresholds`, `generate_assessment`, `generate_all_assessments`
- `ThresholdAlert`, `ExperimentAssessment`, `AdvanceThreshold`, `DimensionAnalysis`

Update `__all__`.

Verify: `uv run python -c "from bte.modules.signal_evaluator import evaluate_thresholds, generate_assessment, ThresholdAlert, ExperimentAssessment"`

## Step 7: Full test suite + lint

Run complete verification:
- `uv run pytest` (all tests pass, including existing)
- `uv run ruff check src/` (no lint errors)

## Testing Strategy

- All tests use `:memory:` SQLite.
- Threshold tests manipulate `experiment.signal_score` directly (store_model) to set
  known CompositeScore values, avoiding dependency on scoring engine.
- Assessment tests record actual signals and run `score_experiment()` first to ensure
  realistic data, then verify assessment output.
- Time-based tests inject `now` parameter (thresholds) or use fixed `created_at` times.
- Float comparisons via `pytest.approx()`.
