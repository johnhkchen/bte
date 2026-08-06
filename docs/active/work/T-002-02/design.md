# T-002-02 Design: Composite Scoring and Trajectory

## Decision 1: Normalization strategy

The core problem: `Signal.value` is `dict[str, Any]` with varying shapes (counts,
rates, binary). Each dimension may have multiple signals. We need 0.0–1.0 per dimension.

### Option A: Key-based normalization rules

Define a mapping of known value keys to normalization functions:
- `signup_count` → saturating function (e.g., `min(count / cap, 1.0)`)
- `conversion_rate` → clamp to 0.0–1.0
- `offered_to_pay` → 1.0 if true, 0.0 if false

**Pro**: Precise, traceable. **Con**: Requires maintaining a key registry, breaks on
unknown keys.

### Option B: Shape-based normalization

Detect the value shape and apply generic rules:
- Single numeric > 1.0 → treat as count, apply saturating normalization
- Single numeric in [0, 1] → treat as rate, use directly
- Single boolean → 1.0 / 0.0
- Multiple numeric values → average them, then normalize

**Pro**: Works for any signal without prior registration. **Con**: Less precise,
assumes conventions.

### Option C: Per-signal explicit normalized_value

Require the caller (or a preprocessing step) to provide a 0.0–1.0 value alongside
the raw value dict.

**Pro**: Precise, no guessing. **Con**: Shifts burden to every signal recorder.

**Decision: Option B — shape-based normalization, with configurable caps.**

Rationale: At this stage, signals are primarily operator annotations with simple
value dicts. We don't have enough signal diversity to justify a key registry. The
shape-based approach handles the known cases (counts, rates, binary) and degrades
gracefully for unknowns. Configurable caps (e.g., "a demand count of 20 saturates
to 1.0") handle scale differences. If we need key-specific rules later, we add them
as overrides.

For signals with no extractable numeric value, default to 0.5 (signal exists but
can't be quantified). This prevents unknown shapes from zeroing out a dimension.

## Decision 2: Per-dimension aggregation

Each dimension may have multiple signals. How to combine their normalized values.

### Option A: Simple mean
Average all normalized signal values for a dimension.

### Option B: Recency-weighted mean
More recent signals contribute more. Exponential decay based on signal age.

### Option C: Max (strongest signal wins)
Take the highest normalized value.

**Decision: Option A — simple mean.**

Rationale: This is the scoring engine's first iteration. Mean is predictable,
testable, and easy to reason about. Recency weighting adds complexity that isn't
justified until we have enough signals to see staleness as a real problem. The
trajectory system already captures time dynamics. If mean proves insufficient,
switching to recency-weighted is additive (change one function).

Edge case: A dimension with zero signals gets score 0.0. This is correct — no
evidence means no score.

## Decision 3: Weight configuration

### Option A: Add to BTEConfig

Add a `scoring_weights` field to BTEConfig in config.py.

**Pro**: Single config file. **Con**: Couples scoring config to the global config
model. Other tickets might also be touching config.py.

### Option B: Module-level defaults with function parameter override

Define default weights in the scoring module. The scoring function accepts an
optional `weights` dict. No config file involvement.

**Pro**: Self-contained, no cross-file coupling. **Con**: No persistent config
without explicitly passing weights.

### Option C: Dedicated ScoringConfig model

New model in signal_evaluator with weights and normalization caps, loadable from
the DB config table.

**Decision: Option B — module-level defaults with function parameter override.**

Rationale: The ticket says "configurable dimension weights (default: equal weights)
stored in config." But "stored in config" doesn't require touching BTEConfig. The
scoring function takes optional weights; the CLI or higher-level caller can read
weights from config and pass them. This keeps the scoring module self-contained and
testable. Default weights: `{demand: 0.25, engagement: 0.25, wtp: 0.25,
organic_growth: 0.25}`. The function validates weights sum to 1.0.

Normalization caps follow the same pattern: module-level defaults, overridable.
Default cap for count-type values: 20 (i.e., 20 signups → 1.0).

## Decision 4: Score snapshots storage

### Option A: New DB table

`score_snapshots` table with `(id, experiment_id, scored_at, data)`. Data is a
JSON blob of CompositeScore. Query by experiment_id + time range.

**Pro**: Clean separation, queryable by time. **Con**: New table in core/db.py.

### Option B: List embedded in Experiment model

Add `score_history: list[ScoreSnapshot]` to Experiment. Each scoring run appends.

**Pro**: No schema change. **Con**: Experiment blob grows unboundedly. Every
experiment read loads entire history. Breaks the "small model" convention.

### Option C: Separate ScoreSnapshot model stored via existing blob pattern

New table using the standard `(id TEXT PRIMARY KEY, data TEXT NOT NULL)` pattern.
ScoreSnapshot is a Pydantic model with id, experiment_id, scored_at, scores.

**Decision: Option C — separate model with standard blob pattern.**

Rationale: Matches the established DB pattern exactly. ScoreSnapshot gets its own
table, own model, own ID sequence. Experiment stays small. We can query snapshots
per experiment by loading all and filtering (same as signals.py does). Adding the
table to core/db.py is safe — T-002-03 won't touch db.py, and T-002-04's table
addition is for review_decisions, not score_snapshots.

ScoreSnapshot model fields: `id` (SNAP-001), `experiment_id`, `scored_at: datetime`,
`scores: CompositeScore`, `signal_count: int` (for context).

## Decision 5: Trajectory computation

### Option A: Compare current to most recent previous snapshot

Two-point comparison: current score vs. last snapshot. If delta > threshold → rising.
If delta < -threshold → declining. Otherwise flat.

**Pro**: Simple. **Con**: One noisy measurement can flip trajectory.

### Option B: Compare current to mean of last N snapshots

Smooths out noise by averaging recent history.

**Pro**: More robust. **Con**: Requires N snapshots before trajectory is meaningful.

### Option C: Linear regression over recent snapshots

Fit a line to the last N overall scores. Slope determines trajectory.

**Decision: Option A — two-point comparison with configurable sensitivity.**

Rationale: This is V1. We expect weekly scoring runs, so snapshots accumulate slowly.
A two-point comparison is correct for the first few weeks. The sensitivity threshold
(default 0.05 = 5% change) prevents noise from flipping trajectory. More sophisticated
approaches (regression, moving average) are premature until we have enough data points
and observed failure modes.

Implementation: `current_overall - previous_overall > sensitivity` → rising.
`< -sensitivity` → declining. Otherwise flat. If no previous snapshot exists,
trajectory stays flat (no basis for comparison).

## Decision 6: Batch scoring

### Option A: Loop in the scoring module

A `score_all_active(conn)` function that lists active experiments, scores each,
returns all results.

### Option B: Let the caller loop

Only expose `score_experiment(conn, experiment_id)`. The caller (CLI, portfolio
manager) handles the iteration.

**Decision: Option A — provide `score_all_active`.**

Rationale: The ticket explicitly requires "score all active experiments in one call."
The function is trivial (list non-killed experiments, score each, return list) but
provides a clean API for the portfolio manager. "Active" = any stage except KILLED.

## Decision 7: Where scoring writes go

When scoring runs, it should:
1. Compute CompositeScore → update Experiment.signal_score
2. Compute trajectory → update Experiment.signal_trajectory
3. Store a ScoreSnapshot

All three writes happen atomically in `score_experiment()`. The caller gets back the
updated Experiment (or a result tuple with experiment + snapshot).

Return type: a simple dataclass or named tuple with the updated experiment and the
new snapshot. This avoids making the caller re-query.

## Rejected alternatives

### LLM-assisted scoring
Rejected: The ticket is about algorithmic scoring from structured data. LLM
involvement comes in T-002-03 (assessments) and T-002-04 (recommendation reasoning).
The scoring engine is pure computation.

### SQL-level aggregation
Rejected: Signals are JSON blobs. We'd need to extract fields with JSON functions,
which adds complexity for no performance benefit at this scale.

### Per-source weighting (different sources produce differently reliable signals)
Rejected: Not in the ticket scope. All signal sources are treated equally. Source
weighting can layer on later as an additional normalization step.

### Effort signal (5th dimension from spec)
Rejected: The ticket says "four signal dimensions." The model has four. The spec
mentions effort but it wasn't modeled in T-002-01. Not in scope.
