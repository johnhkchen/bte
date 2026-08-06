# T-002-01 Plan: Experiment and Signal Data Layer

## Step 1: Implement `experiments.py`

Create `src/bte/modules/signal_evaluator/experiments.py` with:

1. `VALID_TRANSITIONS` dict mapping each ExperimentStage to its allowed next stages
2. `_next_experiment_id(conn)` — loads all experiments, parses `EXP-NNN` suffixes, returns next
3. `create_experiment(conn, pain_point_id, kill_criteria)` — validate pain point exists, generate ID, store
4. `get_experiment(conn, experiment_id)` — load or raise ValueError
5. `list_experiments(conn, *, stage=None)` — load all, optionally filter, sort by created_at desc
6. `update_experiment_stage(conn, experiment_id, new_stage, reason)` — validate transition, append StageTransition, update stage, store

**Verification:** imports resolve, no syntax errors (`ruff check`)

## Step 2: Implement `signals.py`

Create `src/bte/modules/signal_evaluator/signals.py` with:

1. `_next_signal_id(conn)` — same pattern as experiment ID generation
2. `record_signal(conn, experiment_id, source, signal_type, value, raw_evidence)` — validate experiment exists, generate ID, store
3. `list_signals(conn, experiment_id, *, source=None, signal_type=None, after=None, before=None)` — load all, filter chain, sort by timestamp desc

**Verification:** imports resolve, no syntax errors (`ruff check`)

## Step 3: Update `__init__.py` re-exports

Update `src/bte/modules/signal_evaluator/__init__.py` to re-export the public API from both modules.

**Verification:** `from bte.modules.signal_evaluator import create_experiment, record_signal` works in a Python REPL

## Step 4: Write experiment tests

Create `tests/test_experiments.py` with:

- `_make_conn()` and `_make_pain_point()` helpers
- `TestCreateExperiment` — happy path, sequential IDs, pain point not found, kill criteria round-trip
- `TestGetExperiment` — existing and not found
- `TestListExperiments` — all, filter by stage, empty
- `TestUpdateExperimentStage` — valid transitions, invalid (killed→mve, backward, skip), transition recorded, not found

**Verification:** `uv run pytest tests/test_experiments.py -v` — all pass

## Step 5: Write signal tests

Create `tests/test_signals.py` with:

- Same `_make_conn()` helper, plus `_make_pain_point()` and `_make_experiment()` helpers
- `TestRecordSignal` — happy path, sequential IDs, experiment not found
- `TestListSignals` — by experiment, filter by source/type/time range, combined filters, empty

**Verification:** `uv run pytest tests/test_signals.py -v` — all pass

## Step 6: Full test suite + lint

Run the complete test suite and linter to ensure no regressions:

```bash
uv run pytest
uv run ruff check src/
```

**Verification:** all tests pass, no lint errors

## Testing Strategy

- All tests use `:memory:` SQLite via `_make_conn()` (no file I/O, no cleanup)
- Test helpers create minimal valid PainPoint/Experiment objects for dependency satisfaction
- Each test method is independent — no shared state between tests
- Tests verify both return values and persisted state (reload from DB)
- Stage transition tests cover the full valid/invalid matrix
- Signal filter tests use time manipulation to verify time-range filtering
