# T-002-01 Structure: Experiment and Signal Data Layer

## Files Created

### `src/bte/modules/signal_evaluator/experiments.py`

Experiment lifecycle management. Stateless functions, `conn` as first arg.

**Public interface:**

```python
def create_experiment(
    conn: sqlite3.Connection,
    pain_point_id: str,
    kill_criteria: list[KillCriteria],
) -> Experiment
```
- Validates pain_point_id exists in DB
- Generates sequential ID (`EXP-001`, `EXP-002`, ...)
- Creates Experiment with stage=MVE, stores to DB
- Returns the created Experiment

```python
def get_experiment(conn: sqlite3.Connection, experiment_id: str) -> Experiment
```
- Raises ValueError if not found

```python
def list_experiments(
    conn: sqlite3.Connection,
    *,
    stage: ExperimentStage | None = None,
) -> list[Experiment]
```
- Returns all experiments, optionally filtered by stage
- Ordered by created_at descending (newest first)

```python
def update_experiment_stage(
    conn: sqlite3.Connection,
    experiment_id: str,
    new_stage: ExperimentStage,
    reason: str,
) -> Experiment
```
- Validates transition against VALID_TRANSITIONS map
- Appends StageTransition record
- Updates experiment.stage
- Stores and returns

**Internal:**

```python
VALID_TRANSITIONS: dict[ExperimentStage, set[ExperimentStage]]
```

```python
def _next_experiment_id(conn: sqlite3.Connection) -> str
```
- Scans existing experiment IDs, parses max numeric suffix, returns `EXP-{n+1:03d}`

### `src/bte/modules/signal_evaluator/signals.py`

Signal recording and retrieval. Stateless functions.

**Public interface:**

```python
def record_signal(
    conn: sqlite3.Connection,
    experiment_id: str,
    source: SignalSource,
    signal_type: SignalType,
    value: dict[str, Any],
    raw_evidence: str,
) -> Signal
```
- Validates experiment_id exists in DB
- Generates sequential ID (`SIG-001`, `SIG-002`, ...)
- Creates Signal, stores to DB
- Returns the created Signal

```python
def list_signals(
    conn: sqlite3.Connection,
    experiment_id: str,
    *,
    source: SignalSource | None = None,
    signal_type: SignalType | None = None,
    after: datetime | None = None,
    before: datetime | None = None,
) -> list[Signal]
```
- Loads all signals, filters by experiment_id (required)
- Applies optional filters: source, signal_type, time range
- Ordered by timestamp descending (newest first)

**Internal:**

```python
def _next_signal_id(conn: sqlite3.Connection) -> str
```
- Same pattern as experiment ID generation

## Files Modified

### `src/bte/modules/signal_evaluator/__init__.py`

Add re-exports for the public interface:

```python
from bte.modules.signal_evaluator.experiments import (
    create_experiment,
    get_experiment,
    list_experiments,
    update_experiment_stage,
)
from bte.modules.signal_evaluator.signals import (
    list_signals,
    record_signal,
)
```

## Files Created (Tests)

### `tests/test_experiments.py`

Test classes:

- `TestCreateExperiment`
  - test_create_from_pain_point — happy path, verifies ID format, stage=MVE, persistence
  - test_sequential_ids — create multiple, verify EXP-001, EXP-002, EXP-003
  - test_pain_point_not_found — raises ValueError
  - test_kill_criteria_stored — round-trip verify kill criteria

- `TestGetExperiment`
  - test_get_existing — returns correct experiment
  - test_get_not_found — raises ValueError

- `TestListExperiments`
  - test_list_all — returns all experiments
  - test_filter_by_stage — returns only matching stage
  - test_list_empty — returns empty list

- `TestUpdateExperimentStage`
  - test_valid_transitions — mve→prototype, prototype→product, *→killed
  - test_invalid_transition_killed_to_mve — raises ValueError
  - test_invalid_transition_backward — raises ValueError
  - test_invalid_transition_skip — mve→product raises ValueError
  - test_stage_transition_recorded — verifies StageTransition appended
  - test_experiment_not_found — raises ValueError

### `tests/test_signals.py`

Test classes:

- `TestRecordSignal`
  - test_record_signal — happy path, verifies ID format, persistence
  - test_sequential_ids — SIG-001, SIG-002, SIG-003
  - test_experiment_not_found — raises ValueError

- `TestListSignals`
  - test_list_by_experiment — returns only signals for that experiment
  - test_filter_by_source — operator_annotation vs mve_analytics
  - test_filter_by_type — demand vs engagement
  - test_filter_by_time_range — after/before datetime filtering
  - test_combined_filters — source + type + time range
  - test_list_empty — no signals for experiment

## Test Helpers

Both test files share the same pattern:
- `_make_conn()` → `:memory:` SQLite + `init_db`
- `_make_pain_point()` → minimal PainPoint stored to DB (experiments need a valid pain_point_id)
- Reuse existing model constructors from `core/models.py`

## Module Boundaries

```
signal_evaluator/
  __init__.py          # Re-exports public API
  experiments.py       # Experiment CRUD + stage transitions
  signals.py           # Signal recording + filtered retrieval
```

Both files import from:
- `bte.core.db` (store_model, load_model, list_models)
- `bte.core.models` (Experiment, Signal, ExperimentStage, etc.)

No cross-imports between experiments.py and signals.py.
No new dependencies on external packages.
