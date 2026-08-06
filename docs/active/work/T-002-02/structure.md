# T-002-02 Structure: Composite Scoring and Trajectory

## Files created

### `src/bte/modules/signal_evaluator/scoring.py` (new)

Core scoring engine. Stateless functions matching the established pattern.

**Public interface:**

```python
def score_experiment(
    conn: sqlite3.Connection,
    experiment_id: str,
    *,
    weights: dict[str, float] | None = None,
    normalization_caps: dict[str, float] | None = None,
) -> ScoringResult:
```

Computes CompositeScore for one experiment. Steps:
1. Load all signals for the experiment via `list_signals`
2. Group signals by `signal_type` (maps to dimensions)
3. Normalize each signal's value dict to a 0.0–1.0 float
4. Average normalized values per dimension
5. Apply dimension weights to get overall score
6. Compare to previous snapshot for trajectory
7. Update experiment's `signal_score` and `signal_trajectory`
8. Store a ScoreSnapshot
9. Return ScoringResult (experiment + snapshot)

```python
def score_all_active(
    conn: sqlite3.Connection,
    *,
    weights: dict[str, float] | None = None,
    normalization_caps: dict[str, float] | None = None,
) -> list[ScoringResult]:
```

Scores all non-killed experiments. Calls `score_experiment` for each.

**Internal functions:**

```python
def _normalize_signal_value(value: dict[str, Any], caps: dict[str, float]) -> float:
```

Shape-based normalization:
- Single bool → 1.0 / 0.0
- Single numeric in [0, 1] → use directly (rate)
- Single numeric > 1 → `min(value / cap, 1.0)` (count, cap from config)
- Multiple numerics → average, then normalize
- No extractable numeric → 0.5 (signal exists, can't quantify)

```python
def _compute_dimension_score(signals: list[Signal], caps: dict[str, float]) -> float:
```

Normalizes each signal, returns mean. Returns 0.0 if no signals.

```python
def _compute_trajectory(
    current_overall: float,
    previous_snapshot: ScoreSnapshot | None,
    sensitivity: float,
) -> SignalTrajectory:
```

Two-point comparison. Returns RISING/FLAT/DECLINING.

### `src/bte/modules/signal_evaluator/models.py` (new)

Module-specific models that don't belong in core/models.py.

```python
class ScoreSnapshot(BaseModel):
    id: str                      # SNAP-001, SNAP-002, ...
    experiment_id: str
    scored_at: datetime
    scores: CompositeScore
    signal_count: int            # total signals at scoring time

class ScoringResult(BaseModel):
    experiment: Experiment
    snapshot: ScoreSnapshot
```

**Constants:**

```python
DEFAULT_WEIGHTS: dict[str, float] = {
    "demand": 0.25,
    "engagement": 0.25,
    "willingness_to_pay": 0.25,
    "organic_growth": 0.25,
}

DEFAULT_CAPS: dict[str, float] = {
    "default": 20.0,       # generic count cap
}

DEFAULT_SENSITIVITY: float = 0.05  # 5% change threshold for trajectory
```

### `tests/test_scoring.py` (new)

Test classes:

- **TestNormalization**: shape-based normalization (counts, rates, booleans, mixed,
  empty, unknown shapes)
- **TestDimensionScoring**: aggregation of multiple signals into per-dimension score
- **TestCompositeScoring**: full scoring pipeline with known signals → expected scores
- **TestWeightConfiguration**: custom weights change overall score; validation of
  weights summing to 1.0
- **TestScoreSnapshots**: snapshot created on each scoring run, retrievable,
  sequential IDs
- **TestTrajectory**: rising (score increase > sensitivity), flat (within threshold),
  declining (score decrease > sensitivity), no-previous-snapshot case
- **TestBatchScoring**: score_all_active skips killed experiments, scores all others

## Files modified

### `src/bte/core/db.py`

Add `score_snapshots` table to the schema string:

```sql
CREATE TABLE IF NOT EXISTS score_snapshots (
    id TEXT PRIMARY KEY,
    data TEXT NOT NULL
);
```

Standard blob pattern, same as all other tables.

### `src/bte/modules/signal_evaluator/__init__.py`

Add re-exports for new public functions:

```python
from bte.modules.signal_evaluator.scoring import (
    score_all_active,
    score_experiment,
)
from bte.modules.signal_evaluator.models import (
    ScoreSnapshot,
    ScoringResult,
)
```

## Files NOT modified

- **core/models.py**: CompositeScore and related types are sufficient. ScoreSnapshot
  and ScoringResult are module-local models, not core contracts.
- **experiments.py**: No changes needed. `list_experiments` and `get_experiment`
  already provide what scoring needs.
- **signals.py**: No changes needed. `list_signals` provides signal retrieval.
- **core/config.py**: Weights are function parameters with module-level defaults.
  Config integration is a caller concern, not a scoring engine concern.

## Data flow

```
list_signals(conn, exp_id)
    → group by signal_type
    → _normalize_signal_value per signal
    → _compute_dimension_score per dimension
    → apply weights → overall score
    → load latest ScoreSnapshot for experiment
    → _compute_trajectory(current, previous, sensitivity)
    → update Experiment.signal_score and .signal_trajectory
    → store new ScoreSnapshot
    → return ScoringResult
```

## Snapshot retrieval

Snapshot retrieval functions in scoring.py:

```python
def list_snapshots(
    conn: sqlite3.Connection,
    experiment_id: str,
) -> list[ScoreSnapshot]:
```

Returns snapshots for an experiment, ordered by scored_at descending. Used by
trajectory computation and by downstream consumers (T-002-03, T-002-04).

```python
def get_latest_snapshot(
    conn: sqlite3.Connection,
    experiment_id: str,
) -> ScoreSnapshot | None:
```

Convenience function for trajectory computation.

## Module boundary summary

```
signal_evaluator/
  __init__.py          # re-exports (modified)
  experiments.py       # untouched
  signals.py           # untouched
  models.py            # new: ScoreSnapshot, ScoringResult, defaults
  scoring.py           # new: scoring engine

core/
  db.py                # modified: add score_snapshots table
  models.py            # untouched
```
