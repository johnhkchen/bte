# T-002-04 Structure: Portfolio Manager Core

## Files Created

### `src/bte/modules/portfolio_manager/models.py`

Module-specific Pydantic models (NOT in core/models.py per file boundary constraint).

```python
class RecommendationType(str, Enum):
    DOUBLE_DOWN = "double_down"
    CONTINUE = "continue"
    PIVOT = "pivot"
    KILL = "kill"

class KillCriteriaStatus(BaseModel):
    criteria: KillCriteria       # the original criteria
    metric_value: float | None   # current score for that metric, None if unresolvable
    breached: bool               # threshold exceeded AND timeframe elapsed
    days_elapsed: int            # how long experiment has been running
    resolvable: bool             # whether metric maps to a known dimension

class PivotSuggestion(BaseModel):
    strong_dimension: str        # which dimension shows promise
    score: float                 # that dimension's score
    suggestion: str              # LLM-generated pivot direction

class Recommendation(BaseModel):
    experiment_id: str
    recommendation: RecommendationType
    evidence: str                        # structured summary of why
    scores: CompositeScore               # current scores
    trajectory: SignalTrajectory          # current trajectory
    kill_criteria_status: list[KillCriteriaStatus]
    days_active: int
    pivot_suggestion: PivotSuggestion | None  # only for pivot recommendations

class PortfolioHealth(BaseModel):
    active_count: int
    max_concurrent: int
    pipeline_candidates: int             # NEW/INVESTIGATING domain candidates
    experiments_created_30d: int
    experiments_killed_30d: int
    over_invested_experiments: list[str]  # experiment IDs flagged
    velocity_healthy: bool

class ResourceAllocation(BaseModel):
    experiment_id: str
    percentage: float                    # recommended % of operator time
    recommendation: RecommendationType   # the underlying recommendation

class PortfolioReview(BaseModel):
    review_date: datetime
    recommendations: list[Recommendation]
    portfolio_health: PortfolioHealth
    resource_allocation: list[ResourceAllocation]
    briefing: str                        # LLM-generated markdown narrative

class ReviewDecision(BaseModel):
    id: str
    experiment_id: str
    review_date: datetime
    recommendation: RecommendationType   # what PM recommended
    decision: RecommendationType         # what operator decided
    override_reason: str                 # why operator disagreed (empty if no override)
    notes: str                           # optional operator notes
```

### `src/bte/modules/portfolio_manager/recommendations.py`

Pure functions for per-experiment recommendation classification.

Public interface:
- `classify_experiment(conn, experiment_id) → Recommendation`
- `classify_all_active(conn) → list[Recommendation]`

Internal:
- `_check_kill_criteria(experiment, now) → list[KillCriteriaStatus]`
- `_resolve_metric(metric_name, scores) → float | None`
- `_find_strong_dimension(scores) → tuple[str, float] | None`

Constants (module-level):
- `KILL_SCORE_THRESHOLD = 0.3`
- `DOUBLE_DOWN_SCORE_THRESHOLD = 0.6`
- `PIVOT_DIMENSION_THRESHOLD = 0.6`
- `EARLY_EXPERIMENT_DAYS = 7`

### `src/bte/modules/portfolio_manager/analysis.py`

Pure functions for portfolio-level analysis.

Public interface:
- `compute_portfolio_health(conn, max_concurrent) → PortfolioHealth`
- `compute_resource_allocation(recommendations) → list[ResourceAllocation]`

Internal:
- `_detect_over_investment(experiments) → list[str]`
- `_count_pipeline_candidates(conn) → int`

### `src/bte/modules/portfolio_manager/review.py`

Orchestrator that combines recommendations, analysis, and LLM briefing generation.

Public interface:
- `generate_review(conn, max_concurrent=5) → PortfolioReview`
- `record_decision(conn, experiment_id, review_date, recommendation, decision, override_reason, notes) → ReviewDecision`
- `list_decisions(conn, experiment_id=None) → list[ReviewDecision]`

Internal:
- `_generate_briefing(recommendations, health, allocations) → str` (calls `llm.complete`)
- `_generate_pivot_suggestion(experiment, scores) → PivotSuggestion` (calls `llm.extract`)
- `_next_decision_id(conn) → str`

### `src/bte/modules/portfolio_manager/__init__.py`

Re-export public API:
```python
from .recommendations import classify_experiment, classify_all_active
from .analysis import compute_portfolio_health, compute_resource_allocation
from .review import generate_review, record_decision, list_decisions
```

## Files Modified

### `src/bte/core/db.py`

Add to `_SCHEMA` string:
```sql
CREATE TABLE IF NOT EXISTS review_decisions (
    id TEXT PRIMARY KEY,
    data TEXT NOT NULL
);
```

No other changes to db.py.

## Files NOT Modified

- `core/models.py` — new models go in `portfolio_manager/models.py`
- Any signal_evaluator files — read-only imports
- Any other module files

## Test File

### `tests/test_portfolio_manager.py`

Test classes:
- `TestKillCriteriaChecking` — metric resolution, breached/not-breached, timeframe enforcement
- `TestClassifyExperiment` — each recommendation type triggered by correct conditions
- `TestClassifyAllActive` — batch classification, killed experiments excluded
- `TestPortfolioHealth` — over-investment, pipeline counts, velocity
- `TestResourceAllocation` — proportional allocation math
- `TestGenerateReview` — end-to-end with mocked LLM
- `TestRecordDecision` — decision persistence, override tracking, listing

## Dependency Graph

```
models.py ← (no deps beyond core/models)
recommendations.py ← models.py, signal_evaluator (read-only)
analysis.py ← models.py, signal_evaluator.experiments, core/db
review.py ← recommendations.py, analysis.py, models.py, core/llm
__init__.py ← recommendations.py, analysis.py, review.py
```

## Interface Contracts

### recommendations.py reads from signal_evaluator:
- `get_experiment(conn, experiment_id)` → Experiment
- `list_experiments(conn)` → list[Experiment]
- `get_latest_snapshot(conn, experiment_id)` → ScoreSnapshot | None

### analysis.py reads from DB:
- `list_models(conn, "domain_candidates", DomainCandidate)` → pipeline candidates
- `list_experiments(conn)` from signal_evaluator

### review.py calls LLM:
- `llm.complete(prompt, system=...)` → markdown briefing
- `llm.extract(prompt, PivotSuggestion, system=...)` → structured pivot suggestion
