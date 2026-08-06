# T-002-02 Progress: Composite Scoring and Trajectory

## Completed

### Step 1: score_snapshots table
- Added `score_snapshots` table to `core/db.py` schema (standard blob pattern)
- All existing tests pass

### Step 2: Module models
- Created `modules/signal_evaluator/models.py`
- `ScoreSnapshot`: id, experiment_id, scored_at, scores (CompositeScore), signal_count
- `ScoringResult`: experiment + snapshot
- Constants: DEFAULT_WEIGHTS (equal 0.25), DEFAULT_CAPS (20.0), DEFAULT_SENSITIVITY (0.05)

### Step 3: Normalization functions
- Created `modules/signal_evaluator/scoring.py`
- `_normalize_signal_value`: shape-based detection (bool → 1/0, rate → direct, count → cap, empty → 0.5)
- `_compute_dimension_score`: mean of normalized signals, 0.0 for empty

### Step 4: Normalization tests
- 12 normalization tests + 3 dimension scoring tests, all pass

### Step 5: score_experiment
- Full pipeline: load signals → group by type → normalize → aggregate → weight → trajectory → persist
- `list_snapshots`, `get_latest_snapshot` for snapshot retrieval
- `_compute_trajectory`: two-point comparison with sensitivity threshold
- `_next_snapshot_id`: sequential SNAP-001, SNAP-002, ...

### Step 6: Composite scoring and trajectory tests
- 4 composite scoring tests (known signals, no signals, persistence, snapshots)
- 3 weight configuration tests (equal, custom, validation)
- 5 trajectory tests (rising, declining, flat, no-previous, end-to-end)
- 4 snapshot tests (sequential IDs, per-experiment, latest, empty)

### Step 7: Batch scoring
- `score_all_active`: scores all non-killed experiments
- 2 batch tests (active filtering, empty)

### Step 8: Re-exports
- Updated `__init__.py` with all new public symbols

## Summary
- 4 files created: models.py, scoring.py, test_scoring.py, progress.md
- 2 files modified: core/db.py (schema), __init__.py (re-exports)
- 33 new tests, all passing
- 286 total tests, all passing
- No deviations from plan
