# T-002-06 Plan: Signal Infrastructure Validation

## Step 1: Write integration test — setup and experiment creation

Write the file header, imports, helper functions, module-scoped `pipeline_db` fixture,
and `TestExperimentCreation` class.

The fixture must:
- Create `:memory:` DB via `init_db`
- Store two PainPoints directly (they're S-001 outputs, not created by signal infra)
- Call `create_experiment` for EXP-001 and EXP-002 with realistic kill criteria
- Record round 1 signals for both experiments
- Score both experiments (snapshot 1)
- Record round 2 signals
- Score both experiments again (snapshot 2)
- Return the connection

Tests:
- `test_experiments_exist`: both experiments retrievable
- `test_kill_criteria_set`: correct kill criteria on each

Verify: `uv run pytest tests/test_integration_signal_pipeline.py::TestExperimentCreation -v`

## Step 2: Write signal recording tests

Add `TestSignalRecording` class. Tests read from `pipeline_db` fixture.

Tests:
- `test_signal_count_per_experiment`: ≥5 signals each
- `test_signal_sources_diverse`: multiple source types present
- `test_signal_types_diverse`: multiple type dimensions present
- `test_operator_annotations_present`: at least one operator_annotation per experiment

Verify: `uv run pytest tests/test_integration_signal_pipeline.py::TestSignalRecording -v`

## Step 3: Write scoring tests

Add `TestScoring` class.

Tests:
- `test_strong_experiment_overall_score`: EXP-001 overall > 0.5
- `test_weak_experiment_overall_score`: EXP-002 overall < 0.2
- `test_strong_scores_higher`: EXP-001 overall > EXP-002 overall
- `test_trajectory_rising`: EXP-001 trajectory is RISING
- `test_trajectory_declining`: EXP-002 trajectory is DECLINING
- `test_two_snapshots_per_experiment`: list_snapshots returns 2 each

Verify: `uv run pytest tests/test_integration_signal_pipeline.py::TestScoring -v`

## Step 4: Write threshold evaluation tests

Add `TestThresholdEvaluation` class.

Tests:
- `test_kill_alert_fires`: EXP-002 has kill alert (demand below threshold past timeframe)
- `test_advance_alert_fires`: EXP-001 meets MVE→Prototype advance thresholds
- `test_no_kill_alert_for_strong`: EXP-001 has no kill alerts

Verify: `uv run pytest tests/test_integration_signal_pipeline.py::TestThresholdEvaluation -v`

## Step 5: Write assessment tests

Add `TestAssessments` class.

Tests:
- `test_strong_has_working_dimensions`: EXP-001 assessment has working list populated
- `test_weak_has_not_working_dimensions`: EXP-002 assessment has not_working populated
- `test_notable_signals_found`: EXP-001 notable_signals includes WTP signal
- `test_ranking`: EXP-001 ranks higher than EXP-002

Verify: `uv run pytest tests/test_integration_signal_pipeline.py::TestAssessments -v`

## Step 6: Write portfolio review tests

Add `TestPortfolioReview` class with LLM mocking.

Tests:
- `test_review_has_two_recommendations`: both experiments present
- `test_strong_gets_double_down`: EXP-001 recommendation
- `test_weak_gets_kill`: EXP-002 recommendation
- `test_portfolio_health`: active_count=2
- `test_resource_allocation_nonzero`: at least one allocation
- `test_briefing_present`: briefing string is non-empty

Verify: `uv run pytest tests/test_integration_signal_pipeline.py::TestPortfolioReview -v`

## Step 7: Write decision recording tests

Add `TestDecisionRecording` class with isolated connections.

Tests:
- `test_accept_recommendation`: record where decision == recommendation
- `test_override_recommendation`: record where decision != recommendation, verify override_reason

Verify: `uv run pytest tests/test_integration_signal_pipeline.py::TestDecisionRecording -v`

## Step 8: Run full test suite

Run `uv run pytest` to verify no regressions. Run `uv run ruff check src/` for lint.

## Step 9: Write results document

Create `docs/active/work/T-002-06/results.md` documenting:
- What the actual scores were
- Whether thresholds calibrated well
- Whether recommendations matched expectations
- Any quality issues → follow-up tickets

## Step 10: Update ticket phase to done

Update frontmatter to `status: done` and `phase: done` when complete.

## Testing Strategy

- **Integration test**: `tests/test_integration_signal_pipeline.py` — the main deliverable
- **Mocking**: Only LLM calls (briefing + pivot suggestion)
- **No mocking of**: DB, scoring, thresholds, assessments, recommendations
- **Determinism**: All signals use fixed values; scores are computed deterministically
- **Time control**: Use `created_at` backdating and `now` injection
- **Verification**: Each step runs the relevant test class independently before moving on
