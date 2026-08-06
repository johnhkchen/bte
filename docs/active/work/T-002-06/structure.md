# T-002-06 Structure: Signal Infrastructure Validation

## Files to Create

### 1. `tests/test_integration_signal_pipeline.py`

The main deliverable. Single file, ~400-500 lines.

#### Module-scoped fixture: `pipeline_db`

Builds the entire scenario in one connection:
1. Init DB
2. Create PainPoint PP-001 and PP-002
3. Create Experiment EXP-001 (strong) and EXP-002 (weak) via `create_experiment`
4. Record round 1 signals for both via `record_signal`
5. Score both via `score_experiment` (creates snapshot 1)
6. Record round 2 signals for both
7. Score both again (creates snapshot 2, enables trajectory)
8. Returns the connection

This fixture runs once per module. All test classes read from it.

#### Test classes

```
TestExperimentCreation
  test_experiments_created_from_pain_points
  test_kill_criteria_attached

TestSignalRecording
  test_signals_recorded_per_experiment
  test_signal_mix_sources_and_types
  test_operator_annotations_included

TestScoring
  test_composite_scores_reasonable
  test_strong_experiment_scores_higher
  test_trajectory_rising_for_strong
  test_trajectory_declining_for_weak
  test_snapshots_created

TestThresholdEvaluation
  test_kill_alert_for_weak_experiment
  test_advance_alert_for_strong_experiment
  test_no_false_alerts

TestAssessments
  test_assessment_identifies_working_dimensions
  test_assessment_identifies_not_working_dimensions
  test_notable_signals_found

TestPortfolioReview  (mocks LLM)
  test_review_covers_all_active
  test_kill_recommendation_for_weak
  test_double_down_recommendation_for_strong
  test_portfolio_health_correct
  test_resource_allocation_reasonable
  test_briefing_generated

TestDecisionRecording  (own connection per test)
  test_accept_recommendation
  test_override_recommendation
```

#### Internal helpers

```python
def _make_conn() -> sqlite3.Connection
def _make_pain_point(conn, pp_id, description) -> PainPoint
```

Lean on `create_experiment` and `record_signal` from the public API rather than
`store_model` — this is an integration test, so it should use the real code paths.

### 2. `docs/active/work/T-002-06/results.md`

Written after running the tests. Structure:

```markdown
# Validation Results

## Scoring Quality
- Are composite scores intuitive?
- Are weights balanced?

## Threshold Calibration
- Kill criteria timing
- Advance threshold levels

## Recommendation Quality
- Do classifications match expectations?
- Edge cases found

## Follow-up Items
- Tickets to file
```

## Files to Modify

None. No production code changes expected unless validation reveals bugs.

## Module Boundaries

This ticket touches:
- `tests/` — new test file only
- `docs/active/work/T-002-06/` — artifacts only

No changes to `src/bte/`.

## Dependencies Between Files

```
test_integration_signal_pipeline.py
  imports from:
    bte.core.db (init_db, store_model)
    bte.core.models (PainPoint, Signal, Experiment, etc.)
    bte.modules.signal_evaluator (create_experiment, record_signal,
      score_experiment, evaluate_thresholds, generate_assessment, etc.)
    bte.modules.portfolio_manager (generate_review, record_decision,
      list_decisions, classify_experiment)
    bte.modules.portfolio_manager.models (RecommendationType, PivotSuggestion)
    bte.modules.signal_evaluator.models (AlertType)
  mocks:
    bte.modules.portfolio_manager.review.llm.complete
    bte.modules.portfolio_manager.review.llm.extract
```

## Ordering

1. Write the test file (all classes)
2. Run tests, verify passing
3. Write results.md based on observations
4. File follow-up tickets if needed
