# T-002-04 Research: Portfolio Manager Core

## What Exists

### Signal Evaluator (upstream dependency, read-only)

The signal evaluator (`src/bte/modules/signal_evaluator/`) provides everything the
portfolio manager needs to assess individual experiments:

- **`scoring.py`**: `score_experiment(conn, experiment_id)` → `ScoringResult` with
  updated `Experiment` and `ScoreSnapshot`. `score_all_active(conn)` → scores every
  non-killed experiment. `list_snapshots(conn, experiment_id)` → historical snapshots
  newest-first. `get_latest_snapshot(conn, experiment_id)` → most recent snapshot.
- **`experiments.py`**: `list_experiments(conn, stage=None)` → all experiments,
  optionally filtered. `get_experiment(conn, experiment_id)`. `update_experiment_stage(conn, id, new_stage, reason)` with validated transitions.
- **`signals.py`**: `list_signals(conn, experiment_id)` → all signals for an experiment.
- **`models.py`**: `ScoreSnapshot(id, experiment_id, scored_at, scores: CompositeScore,
  signal_count)`. `ScoringResult(experiment, snapshot)`. Default weights (equal 0.25),
  caps (20.0), sensitivity (0.05).

### Core Models (`core/models.py`)

Key types the portfolio manager consumes:

- **`Experiment`**: `id, pain_point_id, stage: ExperimentStage, kill_criteria: list[KillCriteria], signal_score: CompositeScore, signal_trajectory: SignalTrajectory, created_at, stage_transitions: list[StageTransition]`.
- **`KillCriteria`**: `description, metric, threshold: float, timeframe_days: int`.
- **`CompositeScore`**: `demand, engagement, willingness_to_pay, organic_growth, overall` — all floats 0.0–1.0.
- **`SignalTrajectory`**: enum of `RISING`, `FLAT`, `DECLINING`.
- **`ExperimentStage`**: `MVE`, `PROTOTYPE`, `PRODUCT`, `KILLED`.
- **`DomainCandidate`**: has `status: DomainStatus` — used for pipeline health (count NEW/INVESTIGATING candidates).
- **`PainPoint`**: linked to domain candidates via `domain_candidate_id`.

### Database Layer (`core/db.py`)

JSON blob pattern: every table is `(id TEXT PRIMARY KEY, data TEXT NOT NULL)`.

- `store_model(conn, table, model)` — upserts by id.
- `load_model(conn, table, model_id, model_class)` → `T | None`.
- `list_models(conn, table, model_class)` → `list[T]`.
- Existing tables: `domain_candidates`, `pain_points`, `experiments`, `signals`,
  `contacts`, `pitch_materials`, `config`, `score_snapshots`, `scrape_cache`.
- **This ticket adds**: `review_decisions` table (same id/data pattern).

### LLM Wrapper (`core/llm.py`)

Two functions:
- `complete(prompt, system=None, ...)` → `str` — free-form text generation.
- `extract(prompt, model_class, system=None, ...)` → `T` — structured JSON output
  parsed into Pydantic model.

Used via `from bte.core import llm`, then `llm.extract(...)` or `llm.complete(...)`.
Tests mock with `@patch("bte.core.llm.extract")` or `@patch("bte.core.llm.complete")`.

### Config (`core/config.py`)

- `BTEConfig.max_concurrent_experiments` (default 5) — relevant for over-investment
  detection and portfolio health.
- `OperatorProfile` — not directly consumed by portfolio manager but available.

### Current Portfolio Manager (`src/bte/modules/portfolio_manager/`)

Empty module. Only `__init__.py` with a docstring.

## Key Data Relationships

```
DomainCandidate (status: NEW/INVESTIGATING = pipeline candidates)
  └─ PainPoint
       └─ Experiment (has KillCriteria, CompositeScore, SignalTrajectory)
            └─ Signal (raw data)
            └─ ScoreSnapshot (historical scores)
```

The portfolio manager reads experiments + their scores/trajectories, checks kill
criteria, compares across the portfolio, and counts pipeline candidates from
domain_candidates table.

## Kill Criteria Evaluation

`KillCriteria` has `metric`, `threshold`, and `timeframe_days`. The spec says the PM
checks these, but the current `KillCriteria` model is abstract — `metric` is a string
like "conversion_rate" and `threshold` is a float. There's no standardized mapping from
metric names to actual score dimensions.

Practical approach: map known metric names to `CompositeScore` dimension names
(`demand`, `engagement`, `willingness_to_pay`, `organic_growth`, `overall`), and check
if the experiment has been running longer than `timeframe_days` with the relevant score
below `threshold`. Unrecognized metrics get flagged but don't auto-trigger kill.

## Time-Based Calculations

`Experiment.created_at` gives experiment age. `KillCriteria.timeframe_days` needs
comparison against experiment age. `ScoreSnapshot.scored_at` timestamps give trajectory
history.

## Portfolio-Level Inputs

- **Active experiments**: `list_experiments(conn)` filtered to non-KILLED.
- **Pipeline candidates**: `list_models(conn, "domain_candidates", DomainCandidate)`
  filtered to `status in (NEW, INVESTIGATING)`.
- **Max concurrent**: `BTEConfig.max_concurrent_experiments` (default 5).
- **Resource allocation**: not explicitly tracked anywhere currently. The PM can
  approximate from experiment count and recommend allocation without historical tracking.

## Testing Patterns

- `_make_conn()`: in-memory SQLite with `init_db`.
- `_make_pain_point()`: creates prerequisite data for experiment creation.
- `create_experiment()` requires pain point to exist.
- LLM mocking: `@patch("bte.modules.<module>.llm.extract")`.
- All assertions on Pydantic model attributes; `pytest.approx()` for floats.

## Module Patterns

All existing modules follow stateless-functions style:
- First parameter is `conn: sqlite3.Connection`.
- Return Pydantic models.
- Module-specific models go in `module/models.py`.
- Pipeline/orchestration in a separate file from data access.

## File Boundary Constraints (Concurrent with T-002-03)

- New models → `portfolio_manager/models.py` (NOT `core/models.py`).
- DB schema change → `core/db.py` (add `review_decisions` table).
- All logic → `portfolio_manager/` directory.
- Signal evaluator → import read-only.
- Tests → `tests/test_portfolio_manager.py`.

## Open Questions for Design Phase

1. **Kill criteria metric mapping**: how to resolve arbitrary `metric` strings against
   `CompositeScore` dimensions? Direct name matching seems most pragmatic.
2. **Pivot suggestions**: the LLM needs to identify which dimension is strong when
   overall signal is mixed. This is a structured-data-in → reasoning-out pattern.
3. **Resource allocation**: no existing tracking of operator hours. The PM can only
   recommend allocation ratios, not track actual time spent.
4. **Review decision ID format**: follow `RD-001` sequential pattern like other entities.
5. **Weekly review scope**: "weekly" is a business concept. The code generates a review
   on demand; scheduling is external.
