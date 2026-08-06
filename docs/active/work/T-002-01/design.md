# T-002-01 Design: Experiment and Signal Data Layer

## Decision 1: Module structure — functions vs class

### Option A: Stateless functions (like `core/kill.py`)
- Functions take `conn` as first arg: `create_experiment(conn, pain_point_id, kill_criteria)`
- No internal state, no initialization ceremony
- Matches existing pattern for data operations
- Easy to test, easy to compose

### Option B: Class-based manager (like `WorkflowMiner`)
- `ExperimentManager(conn)` with methods
- Makes sense when there's significant internal state or injected dependencies
- Overkill here — the conn is the only dependency

**Decision: Option A — stateless functions.** The operations are pure data management (create, read, update, filter). No LLM calls, no adapters, no pipeline. Functions match the `kill.py` precedent and keep things simple.

## Decision 2: Where to put the code

### Option A: `modules/signal_evaluator/experiments.py` + `modules/signal_evaluator/signals.py`
- Ticket says "in `src/bte/modules/signal_evaluator/`"
- Groups experiment management with signal evaluation (which will use it later)
- Keeps the module self-contained

### Option B: `core/experiments.py` + `core/signals.py`
- These are data operations, like `core/kill.py`
- Other modules (portfolio_manager, exposure_scheduler) will need experiment/signal access
- Putting in signal_evaluator creates import coupling

### Option C: Data operations in `core/`, re-exported from signal_evaluator
- Core owns the CRUD, signal_evaluator re-exports or wraps

**Decision: Option A — in `modules/signal_evaluator/`.** The ticket explicitly specifies this location. The signal_evaluator is the "central nervous system" — it owns experiment lifecycle and signal recording. Other modules that need read access can import from it. If cross-module coupling becomes a problem later, extraction to core is straightforward.

## Decision 3: ID generation — sequential vs UUID

### Option A: Sequential IDs (`EXP-001`, `SIG-001`)
- Ticket explicitly requests this format
- Human-readable, easy to reference in conversation
- Requires querying existing max ID (load all, find max, increment)
- At expected scale (<50 experiments, <500 signals), the scan is negligible

### Option B: UUID-based (`uuid4().hex[:12]`)
- Matches workflow_miner pattern
- No query needed, no race conditions
- Not human-friendly for operator interaction

**Decision: Option A — sequential IDs.** The ticket requests it and operator-friendliness matters. Implementation: scan existing IDs, parse the numeric suffix, increment. Helper function shared between experiments and signals.

## Decision 4: Stage transition validation

### Valid transition map
```
mve       → {prototype, killed}
prototype → {product, killed}
product   → {killed}
killed    → {} (terminal)
```

### Implementation approach
- Define `VALID_TRANSITIONS: dict[ExperimentStage, set[ExperimentStage]]`
- Check on every `update_experiment_stage` call
- Raise `ValueError` on invalid transition (matches kill.py error pattern)
- Automatically append `StageTransition` record to experiment
- If transitioning to `killed`, set stage; don't clear kill_criteria

## Decision 5: Model extensions

### `updated_at` on Experiment
- **Not adding.** `stage_transitions[-1].timestamp` covers stage changes. Signal timestamps cover signal activity. Adding `updated_at` means touching it on every mutation, which adds bookkeeping for low value. Can add later if needed.

### `notes` on Experiment
- **Not adding.** Operator annotations are signals with `source=operator_annotation`. The signal model's `raw_evidence` field serves as the notes field. Adding a separate notes field on Experiment duplicates this and creates confusion about where to record observations.

### Verdict: existing models are sufficient. No extensions needed.

## Decision 6: Signal filtering implementation

### Filtering by experiment_id
- Required: get all signals for an experiment
- Implementation: `list_models` + filter `s.experiment_id == experiment_id`

### Filtering by type, source, time range
- All Python-side filtering on the loaded list
- Time range: compare `signal.timestamp` against start/end datetimes
- Compose filters: function takes optional kwargs, applies all that are set

### Single function vs multiple functions
- **Single function with optional filters:** `list_signals(conn, experiment_id, *, source=None, type=None, after=None, before=None)`
- Cleaner than separate `list_signals_by_type`, `list_signals_by_source`, etc.
- Matches the "filter signals by type, source, or time range" acceptance criterion

## Decision 7: Pain point validation on experiment creation

- Validate that `pain_point_id` references an existing pain point in the DB
- Raise `ValueError` if not found (matches kill.py pattern)
- This prevents orphaned experiments

## Rejected Alternatives

### SQL-level filtering with indexed JSON columns
Rejected: adds schema complexity for no measurable benefit at this scale. The JSON blob pattern is established and works.

### Separate `stage_transitions` table
Rejected: transitions are embedded in the Experiment model. Extracting to a separate table adds join complexity and breaks the established blob-per-entity pattern. The tradeoff would only matter if we needed to query transitions across experiments, which isn't a current requirement.

### Event/callback system for stage transitions
Rejected: premature. The ticket is about data operations, not event processing. The Portfolio Manager and other consumers can query state when they need it. Events can be layered on later.
