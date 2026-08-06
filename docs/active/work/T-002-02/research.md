# T-002-02 Research: Composite Scoring and Trajectory

## What exists

### Models (core/models.py)

**CompositeScore** (line 182): Four dimension fields + overall, all float defaults 0.0:
- `demand`, `engagement`, `willingness_to_pay`, `organic_growth`, `overall`

**SignalType** enum (line 57): Four values matching CompositeScore dimensions exactly:
- `DEMAND`, `ENGAGEMENT`, `WILLINGNESS_TO_PAY`, `ORGANIC_GROWTH`

**SignalTrajectory** enum (line 42): `RISING`, `FLAT`, `DECLINING`

**Experiment** (line 190): Already carries scoring fields:
- `signal_score: CompositeScore` (default all zeros)
- `signal_trajectory: SignalTrajectory` (default FLAT)

**Signal** (line 201): Raw signal records:
- `type: SignalType` — maps signal to one of the 4 dimensions
- `value: dict[str, Any]` — freeform, varies by signal source
- `timestamp: datetime` — for time-range queries

**Score** (line 91): Generic 0.0–1.0 score with reasoning string. Used by DomainCandidate
and PainPoint but NOT by CompositeScore (which uses bare floats).

### Signal Evaluator module (modules/signal_evaluator/)

Two files from T-002-01:

**experiments.py**: CRUD + stage transitions. Functions: `create_experiment`,
`get_experiment`, `list_experiments`, `update_experiment_stage`. Stateless functions
taking `conn` as first arg.

**signals.py**: Signal recording + filtered retrieval. Functions: `record_signal`,
`list_signals`. Same stateless pattern. `list_signals` does Python-side filtering on
experiment_id, source, type, time range.

**__init__.py**: Re-exports all 6 functions from both files.

### DB layer (core/db.py)

JSON blob pattern: each entity stored as `(id TEXT PRIMARY KEY, data TEXT NOT NULL)`.
Generic helpers: `store_model`, `load_model`, `list_models`.

Tables: domain_candidates, pain_points, experiments, signals, contacts,
pitch_materials, config, scrape_cache.

No score_snapshots or score_history table. No indexed columns beyond id.

### Config (core/config.py)

**BTEConfig**: `operator`, `db_path`, `default_model`, `max_concurrent_experiments`.
No scoring-related fields (no dimension weights, no sensitivity thresholds).

Config is a flat JSON file at `~/.bte/config.json`. `load_config()` / `save_config()`.

### Spec guidance (section 4.5)

Spec defines 5 signal dimensions (demand, engagement, WTP, organic growth, **effort**).
Model has 4 — effort is missing from both SignalType and CompositeScore. Ticket says
"four signal dimensions" so we work with the 4 that exist.

Key spec points relevant to this ticket:
- "Normalize signals across different data types into comparable scores"
- "Maintain a composite score based on weighted signals"
- "Track signal trajectory over time (improving, flat, declining)"
- "Time-series storage for trajectory tracking"
- "Configurable scoring weights and thresholds"
- "Trajectory matters more than absolute score"
- "Every score is traceable to specific data points"

### Downstream consumers

**T-002-03 (threshold system)**: Reads per-dimension scores and trajectory to evaluate
kill/advance criteria. File boundary constraint says it won't modify core/db.py.
Expects to call scoring functions from signal_evaluator.

**T-002-04 (portfolio manager)**: Reads composite scores and trajectories for weekly
review recommendations. Imports from signal_evaluator read-only. Owns core/db.py
changes for review_decisions table.

Both depend on this ticket producing: (1) a way to compute composite scores per
experiment, (2) stored score snapshots for trajectory, (3) trajectory classification.

### Test patterns (tests/test_experiments.py, tests/test_signals.py)

- `:memory:` SQLite with `init_db`
- Helper functions `_make_conn()`, `_make_pain_point()`, `_make_experiment()`
- Test classes grouped by function under test
- `pytest.raises(ValueError, ...)` for error cases
- Verify persistence by reloading from DB after writes

## Signal value shapes

The `Signal.value` field is `dict[str, Any]`. Different signal sources produce
different shapes that need normalization:

- **Counts**: `{"signup_count": 5}`, `{"page_views": 200}` — unbounded integers
- **Rates**: `{"conversion_rate": 0.12}`, `{"return_rate": 0.35}` — 0.0–1.0 floats
- **Binary**: `{"offered_to_pay": true}`, `{"asked_about_pricing": true}` — yes/no
- **Qualitative via operator_annotation**: freeform, value could be anything

Normalization must handle these different shapes and produce a 0.0–1.0 per-dimension
score.

## Score storage gap

The Experiment model carries `signal_score: CompositeScore` — the latest score. But
there's no time-series history. Trajectory requires comparing current to previous.

The spec says "time-series storage for trajectory tracking." The ticket says
"Store timestamped score snapshots" and "New table or structure for score history."

Options for where snapshots live:
1. New DB table (score_snapshots) with its own schema
2. Embedded in the Experiment model as a list
3. Separate Pydantic model stored via the existing blob pattern

Constraint from T-002-03/T-002-04: T-002-03 won't touch core/db.py; T-002-04 owns
its own core/db.py change. This ticket can add a score_snapshots table without
conflicting.

## Weight configuration gap

CompositeScore dimensions need configurable weights. Nothing in BTEConfig supports
this. Options:
1. Add scoring config to BTEConfig
2. Separate scoring config model stored in the config table
3. Inline defaults in scoring module, overridable via function args

## Active experiment filtering

`list_experiments(conn, stage=...)` filters by a single stage. "All active experiments"
means everything NOT killed. The scoring batch operation needs this filter — currently
would need to call `list_experiments` and filter out `KILLED` in Python, or add a
convenience function.

## Boundary notes

- This ticket writes to `modules/signal_evaluator/` — new file(s) for scoring logic
- Can modify `core/db.py` for score_snapshots table (T-002-03 won't, T-002-04 might
  but for a different table)
- Can modify `core/models.py` if a ScoreSnapshot model is needed
- Should update `__init__.py` to re-export new public functions
- Existing experiments.py and signals.py are stable and should not need changes
