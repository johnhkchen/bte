# T-002-01 Progress: Experiment and Signal Data Layer

## Completed

### Step 1: experiments.py ✓
- Created `src/bte/modules/signal_evaluator/experiments.py`
- `VALID_TRANSITIONS` map: mve→{prototype,killed}, prototype→{product,killed}, product→{killed}, killed→{}
- `_next_experiment_id` — scans existing IDs, returns `EXP-{n+1:03d}`
- `create_experiment` — validates pain point, generates ID, stores
- `get_experiment` — load or ValueError
- `list_experiments` — optional stage filter, sorted by created_at desc
- `update_experiment_stage` — validates transition, appends StageTransition, persists

### Step 2: signals.py ✓
- Created `src/bte/modules/signal_evaluator/signals.py`
- `_next_signal_id` — same sequential pattern as experiments
- `record_signal` — validates experiment exists, generates ID, stores
- `list_signals` — filters by experiment_id (required), optional source/type/time range

### Step 3: __init__.py re-exports ✓
- Updated `src/bte/modules/signal_evaluator/__init__.py` with `__all__` and re-exports

### Step 4: Experiment tests ✓
- 17 tests in `tests/test_experiments.py`
- Covers: create, sequential IDs, pain point validation, kill criteria round-trip
- Covers: get existing/not-found, list all/filtered/empty
- Covers: all valid transitions, all invalid transitions (killed→mve, backward, skip), persistence

### Step 5: Signal tests ✓
- 9 tests in `tests/test_signals.py`
- Covers: record, sequential IDs, experiment validation
- Covers: list by experiment, filter by source/type/time range, combined filters, empty

### Step 6: Full suite + lint ✓
- 253 tests pass (26 new, 227 existing), no regressions
- Lint clean on `src/bte/modules/signal_evaluator/`
- One lint fix: removed unused `Experiment` import from `signals.py`

## Deviations from Plan

None. Existing models were sufficient — no extensions needed.

## Model Assessment

Verified `Experiment`, `Signal`, `KillCriteria`, `StageTransition`, `CompositeScore` models are sufficient as-is. No `updated_at` or `notes` fields added (rationale in design.md).
