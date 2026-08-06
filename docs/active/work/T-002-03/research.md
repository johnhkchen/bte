# Research: T-002-03 Threshold System and Assessments

## What Exists

### Signal Evaluator Module (`src/bte/modules/signal_evaluator/`)

Four files, all stateless function-based:

- **`__init__.py`** — Public API re-exports: experiment CRUD, signal recording, scoring.
- **`experiments.py`** — Experiment lifecycle: create (with kill criteria), get, list,
  stage transition with validation. Valid transitions: MVE→{PROTOTYPE,KILLED},
  PROTOTYPE→{PRODUCT,KILLED}, PRODUCT→{KILLED}. Uses `update_experiment_stage(conn, id, stage, reason)`.
- **`signals.py`** — Record and query signals. Filters by source/type/time range.
  Sequential IDs (SIG-001...).
- **`scoring.py`** — Composite scoring engine. Groups signals by dimension (demand,
  engagement, wtp, organic_growth), normalizes via shape detection, computes weighted
  overall, classifies trajectory (rising/flat/declining via sensitivity threshold),
  persists ScoreSnapshot. `score_all_active()` for batch.
- **`models.py`** — Module-specific models: `ScoreSnapshot`, `ScoringResult`.
  Defaults: equal weights (0.25 each), cap 20.0, sensitivity 0.05.

### Core Models (`core/models.py`)

Key types for this ticket:

- **`Experiment`**: has `kill_criteria: list[KillCriteria]`, `signal_score: CompositeScore`,
  `signal_trajectory: SignalTrajectory`, `stage: ExperimentStage`, `created_at`, `stage_transitions`.
- **`KillCriteria`**: `description`, `metric` (str), `threshold` (float), `timeframe_days` (int).
  Set at experiment inception, immutable. No direction field (just threshold + metric).
- **`CompositeScore`**: demand, engagement, wtp, organic_growth, overall — all 0.0–1.0.
- **`Signal`**: experiment_id, source, type, value (dict), timestamp, raw_evidence.
- **`ExperimentStage`**: MVE | PROTOTYPE | PRODUCT | KILLED.
- **`SignalTrajectory`**: RISING | FLAT | DECLINING.

### Database (`core/db.py`)

Tables: experiments, signals, score_snapshots (plus others). All stored as JSON blobs
keyed by id via generic `store_model()`/`load_model()`.

**Constraint**: Ticket says DO NOT modify `core/db.py`. No new tables. Assessments
computed on-the-fly.

### Config (`core/config.py`)

`BTEConfig` with `OperatorProfile`. Loaded from `~/.bte/config.json`. Currently has
`max_concurrent_experiments` but no threshold-related config.

**Constraint**: Threshold presets go in config, not DB schema.

### Test Patterns (`tests/`)

- `:memory:` SQLite per test via `_make_conn()`.
- Helper factories: `_make_pain_point()`, `_make_experiment()`.
- Test private functions directly when core logic.
- `pytest.approx()` for floats.
- Classes per function group.
- tests/test_scoring.py (489 lines), test_signals.py (236), test_experiments.py (260).

## What's Missing (T-002-03 Scope)

### 1. Threshold Evaluation

Nothing currently checks kill_criteria against scores. The KillCriteria model exists
with metric/threshold/timeframe_days, but:

- No code maps `metric` strings to actual score dimensions or signal values.
- No code checks time-based conditions ("below X after N days from experiment creation").
- No code produces alerts.

**Key question**: How does `KillCriteria.metric` relate to `CompositeScore` fields?
The metric is a free-form string (e.g., "signup_count", "avg_session_duration"). The
spec says kill criteria are set at inception — so the mapping must be flexible. Two
plausible approaches: (a) map metric to CompositeScore dimension names, or
(b) evaluate against raw signal values. Since assessments should work from
CompositeScore (already normalized and aggregated), approach (a) is cleaner.

### 2. Advance Thresholds

No concept of "advance thresholds" exists. The spec describes:
- MVE → Prototype: "Signup rate above X% and qualitative feedback mentions WTP"
- Prototype → Product: "Recurring usage, payment offers, organic referrals"

These are composite conditions on dimensions, not just a single number. Need structured
threshold presets that can express "demand > 0.4 AND wtp > 0.2" style conditions.

### 3. Experiment Assessments

No assessment logic exists. The spec requires per-experiment structured output:
- What's working (strong/rising dimensions + evidence signals)
- What's not working (weak/declining dimensions + evidence signals)
- Notable signals (high-value individual signals)
- Comparison to other active experiments (ranking)

This is purely computational from existing data: CompositeScore dimensions, signals,
score snapshots (for trajectory), and the set of all active experiments (for ranking).

### 4. No Advance Threshold Config

`BTEConfig` has no fields for threshold presets. Need to add threshold config either
to BTEConfig or as module-level defaults in signal_evaluator/models.py. Per the
file boundary constraint, config-like defaults should go in models.py.

## Data Flow for Thresholds

```
Experiment.created_at + KillCriteria.timeframe_days → deadline
Experiment.signal_score (CompositeScore) → current dimension values
    ↓
evaluate_thresholds(experiment, now) → list[ThresholdAlert]
    - For each kill_criteria: check if past deadline AND score below threshold
    - For advance thresholds: check if score above advance preset for current stage
```

## Data Flow for Assessments

```
Experiment + CompositeScore + signals + score_snapshots + other_experiments
    ↓
generate_assessment(conn, experiment_id) → ExperimentAssessment
    - Per-dimension analysis: strong/weak based on absolute score + trajectory
    - Evidence: select signals that support each dimension analysis
    - Notable signals: filter for high-value (WTP mentions, unprompted referrals)
    - Rank: sort all active experiments by overall score, find position
```

## Interfaces to Downstream Consumers

The Portfolio Manager (T-002-04, concurrent) will consume:
- `ThresholdAlert` — to know which experiments crossed kill/advance lines
- `ExperimentAssessment` — for weekly review with evidence

These are the public interface. Both computed on-the-fly, not persisted.

## Constraints Summary

1. Write only to `src/bte/modules/signal_evaluator/` and tests.
2. New models in `signal_evaluator/models.py`, NOT `core/models.py`.
3. Do not modify `core/db.py`. No new tables.
4. Assessments computed on-the-fly from existing data.
5. Threshold presets as module defaults (not in DB schema).
6. KillCriteria metric→dimension mapping must be flexible (free-form metric strings).
7. Must be parallelizable with T-002-04 (Portfolio Manager).
