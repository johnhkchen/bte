# T-002-06 Research: Signal Infrastructure Validation

## What This Ticket Is

End-to-end validation of Sub-Project 2 (Signal Infrastructure). The spec asks:
"Does the Signal Evaluator produce assessments the operator agrees with? Does the
Portfolio Manager make recommendations the operator finds useful?"

This is not feature work. It's a wiring + verification pass that proves the pipeline
works with realistic data, and an integration test that locks in the behavior for CI.

## What Exists

### Signal Evaluator (Module 2C) — 6 files, ~920 lines

| File | Purpose | Key Functions |
|------|---------|---------------|
| `experiments.py` | Experiment CRUD | `create_experiment`, `get_experiment`, `list_experiments`, `update_experiment_stage` |
| `signals.py` | Signal recording | `record_signal`, `list_signals` |
| `scoring.py` | Composite scores + trajectory | `score_experiment`, `score_all_active`, `list_snapshots`, `get_latest_snapshot` |
| `thresholds.py` | Kill/advance threshold checks | `evaluate_thresholds` |
| `assessments.py` | Per-experiment assessment | `generate_assessment`, `generate_all_assessments` |
| `models.py` | Module types + defaults | `ScoreSnapshot`, `ThresholdAlert`, `ExperimentAssessment`, etc. |

### Portfolio Manager (Module 4A) — 4 files, ~695 lines

| File | Purpose | Key Functions |
|------|---------|---------------|
| `recommendations.py` | Rules-based classification | `classify_experiment`, `classify_all_active` |
| `analysis.py` | Portfolio health + allocation | `compute_portfolio_health`, `compute_resource_allocation` |
| `review.py` | Weekly review orchestrator | `generate_review`, `record_decision`, `list_decisions` |
| `models.py` | Module types | `Recommendation`, `PortfolioReview`, `ReviewDecision`, etc. |

### Data Flow

```
PainPoint (from S-001)
  → create_experiment(conn, pain_point_id, kill_criteria)
    → record_signal(conn, experiment_id, ...)  ×N
      → score_experiment(conn, experiment_id)  → CompositeScore + ScoreSnapshot
        → evaluate_thresholds(conn, experiment_id) → ThresholdAlert[]
        → generate_assessment(conn, experiment_id) → ExperimentAssessment
        → classify_experiment(conn, experiment_id) → Recommendation
          → generate_review(conn) → PortfolioReview (with LLM briefing)
            → record_decision(conn, ...) → ReviewDecision
```

### Existing Test Coverage

| Test File | Tests | Lines | Coverage |
|-----------|-------|-------|----------|
| `test_experiments.py` | ~12 | 260 | CRUD, stage transitions |
| `test_signals.py` | ~10 | 236 | Recording, filtering |
| `test_scoring.py` | ~15 | 489 | Normalization, trajectory, snapshots |
| `test_thresholds.py` | ~18 | 458 | Kill criteria, advance thresholds |
| `test_assessments.py` | ~12 | 342 | Dimension classification, ranking |
| `test_portfolio_manager.py` | ~25 | 809 | Recommendations, health, review, decisions |

All tests are **unit-level**: they test individual functions with pre-constructed inputs.
No test exercises the full pipeline end-to-end.

### Core Patterns

- **Stateless functions**: All take `conn` as first parameter, no class state
- **JSON blob storage**: `(id TEXT, data TEXT)` tables, Python-side filtering
- **Sequential IDs**: `EXP-001`, `SIG-001`, `SNAP-001`, `RD-001`
- **LLM isolation**: Only `review.py` calls LLM (for briefing + pivot suggestions)
- **Time injection**: All time-dependent functions accept `now` parameter for testing
- **Shape-based normalization**: Bool→1/0, rate [0,1]→direct, count→saturated

### Key Thresholds and Defaults

- **Kill criteria**: Time-gated — only enforced after `timeframe_days` from creation
- **Advance thresholds**: MVE→Prototype needs demand≥0.3, WTP≥0.2; Prototype→Product needs engagement≥0.4, WTP≥0.4, organic_growth≥0.2
- **Recommendation rules** (priority order):
  1. Kill criteria breached → KILL
  2. Declining + overall<0.3 → KILL
  3. Overall≥0.6 + RISING → DOUBLE_DOWN
  4. Overall<0.6 + any dimension≥0.6 → PIVOT
  5. Default → CONTINUE (early experiments <7 days always here unless kill triggered)
- **Dimension classification**: ≥0.4 or RISING → "working"; <0.3 and not RISING → "not_working"
- **Trajectory sensitivity**: 5% delta threshold between snapshots

## What the Acceptance Criteria Require

### AC1: Create test experiments from pain points
Need 2+ experiments with realistic kill criteria. Can create PainPoints directly (no
need to run workflow_miner/customer_discovery — those are S-001 outputs stored in DB).

### AC2: Record 5+ signals per experiment
Mix of sources (mve_analytics, conversation, operator_annotation, etc.) and types
(demand, engagement, willingness_to_pay, organic_growth). Include positive and negative.

### AC3: Run scoring and verify
- Score both experiments, verify composite scores match expectations
- Create multiple scoring rounds to test trajectory detection
- Verify stronger experiment scores higher

### AC4: Run threshold evaluation and verify
- Need one experiment that breaches kill criteria → alert
- Need one experiment that meets advance threshold → alert
- Assessments identify working/not_working dimensions correctly

### AC5: Run portfolio review and verify
- Briefing covers all experiments (LLM call — must mock)
- Kill recommendations for underperformer
- Double-down for strong experiment
- Portfolio analysis is actionable

### AC6: Decision recording flow
- Accept a recommendation (decision == recommendation)
- Override a recommendation (decision != recommendation, with reason)

### AC7: Document results
- What worked, what needs tuning — goes in progress.md or a results doc

### AC8: Integration tests for CI
- Full pipeline test with mocked LLM
- Must be deterministic, reproducible

### AC9: Follow-up tickets
- File tickets for scoring/recommendation quality issues found

## Key Observations

1. **No cross-module wiring needed.** The modules already call each other correctly.
   `generate_review` calls `classify_all_active` which calls `classify_experiment`
   which calls `get_experiment`. The pipeline is wired. What's missing is a test that
   exercises the full chain with realistic data.

2. **LLM is only in two places**: `_generate_briefing` and `_generate_pivot_suggestion`
   in `review.py`. Both are already mockable (existing tests show the pattern). The
   integration test needs to mock `llm.complete` and `llm.extract`.

3. **Time control is solid.** All relevant functions take `now` parameter. We can
   simulate experiments aging over time by controlling `created_at` and `now`.

4. **Trajectory requires multiple scoring rounds.** `_compute_trajectory` compares
   current overall to `get_latest_snapshot`. We need to call `score_experiment` at
   least twice per experiment to test trajectory, adding signals between rounds.

5. **The test helpers in `test_portfolio_manager.py` are reusable.** `_make_conn`,
   `_make_pain_point`, `_make_experiment`, `_make_domain_candidate` cover most setup
   needs. The integration test can use similar patterns but go through the public API
   (e.g., `create_experiment` instead of directly `store_model`).

6. **Realistic signal shapes** should include:
   - Boolean: `{"converted": True}` (WTP)
   - Rate: `{"open_rate": 0.35}` (demand)
   - Count: `{"signups": 12}` (demand)
   - Qualitative: `{"feedback": "would pay for this"}` (→ 0.5 normalization)
   - Multi-value: `{"clicks": 45, "conversions": 3}` (averaged then normalized)

7. **Kill criteria metric names** must be valid CompositeScore fields (demand,
   engagement, willingness_to_pay, organic_growth, overall). Unknown metrics are
   silently skipped by both threshold evaluation and recommendation classification.

## Files to Create/Modify

- **Create**: `tests/test_integration_signal_pipeline.py` — the integration test
- **Create**: `docs/active/work/T-002-06/results.md` — validation findings
- **Modify**: None expected unless validation reveals bugs

## Risks and Constraints

- **LLM mocking scope**: The briefing text is generated by LLM. The integration test
  can only verify structure (recommendations, health, allocation), not briefing quality.
  Briefing quality is a manual validation concern.
- **Scoring determinism**: With the same signals, `score_experiment` is deterministic.
  The test can make exact assertions on scores.
- **Snapshot ordering**: `list_snapshots` sorts by `scored_at` descending. If two
  snapshots have the same timestamp (possible in fast tests), ordering could be
  unstable. Use distinct timestamps in test setup.
