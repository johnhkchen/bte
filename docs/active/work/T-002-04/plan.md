# T-002-04 Plan: Portfolio Manager Core

## Step 1: Models + DB schema

Create `src/bte/modules/portfolio_manager/models.py` with all Pydantic models:
`RecommendationType`, `KillCriteriaStatus`, `PivotSuggestion`, `Recommendation`,
`PortfolioHealth`, `ResourceAllocation`, `PortfolioReview`, `ReviewDecision`.

Add `review_decisions` table to `core/db.py` schema string.

**Verify**: `uv run python -c "from bte.modules.portfolio_manager.models import *"`

## Step 2: Recommendation logic (`recommendations.py`)

Implement kill criteria checking:
- `_resolve_metric(metric_name, scores)` maps metric string to CompositeScore field.
- `_check_kill_criteria(experiment, now)` evaluates each KillCriteria against current
  scores and elapsed time.

Implement classification:
- `classify_experiment(conn, experiment_id)` applies rules in priority order:
  1. Kill criteria breached → KILL
  2. Declining trajectory + overall < 0.3 → KILL
  3. Overall ≥ 0.6 + RISING → DOUBLE_DOWN
  4. Overall < 0.6 + any dimension ≥ 0.6 → PIVOT
  5. Everything else → CONTINUE
  6. Early experiments (< 7 days) default to CONTINUE unless kill criteria breached.
- `classify_all_active(conn)` iterates non-killed experiments.

**Verify**: unit tests for each recommendation type (step 5).

## Step 3: Portfolio analysis (`analysis.py`)

Implement:
- `_count_pipeline_candidates(conn)` — count DomainCandidates with NEW/INVESTIGATING status.
- `_detect_over_investment(experiments)` — flag experiments > 2× median age.
- `compute_portfolio_health(conn, max_concurrent)` — assembles PortfolioHealth from
  experiment list + pipeline + velocity (created/killed in last 30 days).
- `compute_resource_allocation(recommendations)` — proportional allocation.
  double_down=2 shares, continue=1, pivot=1, kill=0. Normalize to percentages.

**Verify**: unit tests for portfolio analysis (step 5).

## Step 4: Review orchestrator (`review.py`)

Implement:
- `_generate_pivot_suggestion(experiment, scores)` — calls `llm.extract()` with
  experiment data to get structured `PivotSuggestion`.
- `_generate_briefing(recommendations, health, allocations)` — calls `llm.complete()`
  with structured data, returns markdown briefing.
- `generate_review(conn, max_concurrent=5)` — orchestrates: score all active → classify
  each → generate pivot suggestions for pivot recs → analyze portfolio → compute
  resource allocation → generate briefing → return `PortfolioReview`.
- `record_decision(conn, ...)` — creates and stores `ReviewDecision`.
- `list_decisions(conn, experiment_id=None)` — loads decisions, optionally filtered.
- `_next_decision_id(conn)` — sequential RD-001 pattern.

Update `__init__.py` to re-export public API.

**Verify**: unit tests with mocked LLM (step 5).

## Step 5: Tests (`tests/test_portfolio_manager.py`)

Test helpers: `_make_conn()`, `_make_pain_point()`, `_make_experiment()` (creates
pain point + experiment with specified kill criteria and scores).

Test classes:

**TestKillCriteriaChecking**:
- Metric resolves to known dimension → correct value returned.
- Unknown metric → returns None, not resolvable.
- Breached: past timeframe + below threshold → breached=True.
- Not breached: past timeframe but above threshold → breached=False.
- Not breached: below threshold but within timeframe → breached=False.

**TestClassifyExperiment**:
- Kill: criteria breached → KILL.
- Kill: declining + low score → KILL.
- Double down: high score + rising → DOUBLE_DOWN.
- Pivot: low overall but one strong dimension → PIVOT.
- Continue: moderate scores, flat trajectory → CONTINUE.
- Early experiment: < 7 days, low score → CONTINUE (not kill, unless criteria breached).
- Early experiment with breached kill criteria → still KILL.

**TestClassifyAllActive**:
- Skips killed experiments.
- Returns recommendation for each active experiment.

**TestPortfolioHealth**:
- Over-investment detection with one old experiment.
- Pipeline candidate counting.
- Velocity: healthy and unhealthy scenarios.
- Respects max_concurrent.

**TestResourceAllocation**:
- Proportional math: double_down gets 2×, kill gets 0×.
- Single experiment → 100%.
- All kills → empty allocation (or equal minimal).

**TestGenerateReview**:
- Mocks `llm.complete` and `llm.extract`.
- Verifies PortfolioReview has all expected fields populated.
- Verifies pivot suggestions only generated for pivot recommendations.

**TestRecordDecision**:
- Decision persists and reloads from DB.
- Override: decision ≠ recommendation, override_reason populated.
- List decisions filtered by experiment_id.
- Sequential ID generation.

## Step 6: Lint + full test suite

Run `uv run ruff check src/` and `uv run pytest` to verify nothing is broken.

## Commit Strategy

- Single commit after all steps complete and tests pass.
- If intermediate verification fails, fix before proceeding.
