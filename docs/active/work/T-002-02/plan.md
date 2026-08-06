# T-002-02 Plan: Composite Scoring and Trajectory

## Step 1: Add score_snapshots table to core/db.py

Add the table definition to the `_SCHEMA` string in core/db.py:
```sql
CREATE TABLE IF NOT EXISTS score_snapshots (
    id TEXT PRIMARY KEY,
    data TEXT NOT NULL
);
```

**Verify**: `uv run pytest` — existing tests still pass (schema is additive).

## Step 2: Create models.py with ScoreSnapshot, ScoringResult, and defaults

New file: `src/bte/modules/signal_evaluator/models.py`

Contents:
- `ScoreSnapshot(BaseModel)`: id, experiment_id, scored_at, scores (CompositeScore),
  signal_count
- `ScoringResult(BaseModel)`: experiment, snapshot
- `DEFAULT_WEIGHTS` dict: equal 0.25 per dimension
- `DEFAULT_CAPS` dict: `{"default": 20.0}`
- `DEFAULT_SENSITIVITY`: 0.05

No tests for this step alone — models are exercised by scoring tests.

**Verify**: `uv run ruff check src/` — no lint errors.

## Step 3: Create scoring.py with normalization functions

New file: `src/bte/modules/signal_evaluator/scoring.py`

Implement internal helpers first:
- `_normalize_signal_value(value: dict[str, Any], caps: dict[str, float]) -> float`
- `_compute_dimension_score(signals: list[Signal], caps: dict[str, float]) -> float`

**Verify**: Write normalization tests in Step 4 before moving on.

## Step 4: Write normalization and dimension scoring tests

New file: `tests/test_scoring.py`

Test classes:
- `TestNormalization`:
  - `test_single_bool_true` → 1.0
  - `test_single_bool_false` → 0.0
  - `test_single_rate` (value in [0,1]) → use directly
  - `test_single_count` (value > 1) → saturating with cap
  - `test_count_at_cap` → 1.0
  - `test_count_above_cap` → 1.0 (clamped)
  - `test_multiple_numerics` → average then normalize
  - `test_empty_value` → 0.5 (signal exists, unknown shape)
  - `test_non_numeric_value` → 0.5
- `TestDimensionScoring`:
  - `test_single_signal` → that signal's normalized value
  - `test_multiple_signals_averaged` → mean of normalized values
  - `test_no_signals` → 0.0

**Verify**: `uv run pytest tests/test_scoring.py` — all pass.

## Step 5: Implement score_experiment

Add to scoring.py:
- `_next_snapshot_id(conn)` — sequential SNAP-001, SNAP-002, ...
- `list_snapshots(conn, experiment_id)` — load and filter
- `get_latest_snapshot(conn, experiment_id)` — most recent by scored_at
- `_compute_trajectory(current, previous, sensitivity)` → SignalTrajectory
- `score_experiment(conn, experiment_id, *, weights, normalization_caps)` → ScoringResult

This is the main pipeline: load signals → normalize → aggregate → weight → trajectory
→ persist snapshot → update experiment → return result.

**Verify**: Write composite scoring tests in Step 6.

## Step 6: Write composite scoring and trajectory tests

Add to `tests/test_scoring.py`:

- `TestCompositeScoring`:
  - `test_experiment_with_known_signals` — record specific signals, score, verify
    each dimension and overall
  - `test_experiment_no_signals` — all zeros
  - `test_mixed_signal_types` — different types produce correct dimension scores
  - `test_scoring_updates_experiment` — after scoring, experiment.signal_score matches
  - `test_scoring_creates_snapshot` — snapshot stored with correct values

- `TestWeightConfiguration`:
  - `test_equal_weights` — default behavior
  - `test_custom_weights_favor_demand` — demand=0.7 shifts overall
  - `test_weights_must_sum_to_one` — raises ValueError if not

- `TestTrajectory`:
  - `test_rising` — current > previous + sensitivity
  - `test_declining` — current < previous - sensitivity
  - `test_flat` — within sensitivity band
  - `test_no_previous_snapshot` — stays flat
  - `test_trajectory_updates_experiment` — experiment.signal_trajectory updated

- `TestScoreSnapshots`:
  - `test_snapshot_sequential_ids` — SNAP-001, SNAP-002
  - `test_list_snapshots_by_experiment` — only returns snapshots for that experiment
  - `test_get_latest_snapshot` — returns most recent

**Verify**: `uv run pytest tests/test_scoring.py` — all pass.

## Step 7: Implement score_all_active

Add to scoring.py:
```python
def score_all_active(conn, *, weights=None, normalization_caps=None) -> list[ScoringResult]:
```

Lists all experiments, filters out KILLED, scores each.

Add test:
- `TestBatchScoring`:
  - `test_scores_all_non_killed` — creates 3 experiments (2 active, 1 killed),
    verifies only 2 results
  - `test_empty_experiments` — returns empty list

**Verify**: `uv run pytest tests/test_scoring.py` — all pass.

## Step 8: Update __init__.py re-exports

Add to `src/bte/modules/signal_evaluator/__init__.py`:
- `score_experiment`, `score_all_active` from scoring
- `ScoreSnapshot`, `ScoringResult` from models
- `list_snapshots`, `get_latest_snapshot` from scoring

Update `__all__` list.

**Verify**: `uv run pytest` — full suite passes. `uv run ruff check src/` — clean.

## Testing strategy

- All tests use `:memory:` SQLite via `_make_conn()` helper (same pattern as
  test_experiments.py and test_signals.py)
- Reuse `_make_pain_point()` and `_make_experiment()` helpers
- Test scoring with precisely constructed signals → verify exact expected scores
- Test trajectory with manually created snapshots → verify classification
- No mocks needed — all logic is pure computation over DB data

## Commit plan

1. Steps 1–2: schema + models (small, foundational)
2. Steps 3–4: normalization (self-contained, testable)
3. Steps 5–6: scoring engine + tests (bulk of the work)
4. Steps 7–8: batch scoring + re-exports (finishing touches)
