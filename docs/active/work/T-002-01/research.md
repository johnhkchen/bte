# T-002-01 Research: Experiment and Signal Data Layer

## Existing Models (`core/models.py`)

### Experiment (line 190)
- `id: str`, `pain_point_id: str`, `stage: ExperimentStage` (default MVE)
- `kill_criteria: list[KillCriteria]` — already a list, supports multiple criteria
- `signal_score: CompositeScore` (demand, engagement, wtp, organic_growth, overall — all float, default 0.0)
- `signal_trajectory: SignalTrajectory` (rising/flat/declining, default flat)
- `created_at: datetime`, `stage_transitions: list[StageTransition]`
- No `updated_at` or `notes` field currently

### Signal (line 201)
- `id: str`, `experiment_id: str`, `source: SignalSource`, `type: SignalType`
- `value: dict[str, Any]`, `timestamp: datetime`, `raw_evidence: str`
- Complete for recording purposes

### KillCriteria (line 168)
- `description: str`, `metric: str`, `threshold: float`, `timeframe_days: int`
- No `met` or `evaluated_at` field — purely declarative

### StageTransition (line 175)
- `from_stage: ExperimentStage`, `to_stage: ExperimentStage`, `reason: str`, `timestamp: datetime`
- Embedded in Experiment.stage_transitions, not a separate table

### ExperimentStage enum (line 35)
- `mve`, `prototype`, `product`, `killed`
- Ordered progression with terminal `killed` state

### SignalSource enum (line 48)
- `mve_analytics`, `prototype_usage`, `outreach_response`, `conversation`, `partnership`, `operator_annotation`
- `operator_annotation` is the primary source for this ticket (manual recording)

### SignalType enum (line 57)
- `demand`, `engagement`, `willingness_to_pay`, `organic_growth`
- Maps 1:1 to CompositeScore fields

## Existing DB Layer (`core/db.py`)

### Schema
- `experiments` table: `id TEXT PRIMARY KEY, data TEXT NOT NULL` (JSON blob)
- `signals` table: `id TEXT PRIMARY KEY, data TEXT NOT NULL` (JSON blob)
- Both tables exist. No indexes beyond primary key.

### Generic CRUD functions
- `store_model(conn, table, model)` — INSERT OR REPLACE by `model.id`
- `load_model(conn, table, model_id, model_class)` — SELECT by id, deserialize
- `list_models(conn, table, model_class)` — SELECT all, deserialize
- `get_connection(db_path)` — WAL mode, foreign keys ON, row_factory=Row
- `init_db(conn)` — runs schema DDL

### Key pattern: JSON blob storage
All models stored as JSON blobs. Filtering by fields (e.g., signals by experiment_id, experiments by stage) requires loading all rows and filtering in Python via `list_models` + list comprehension. This is the established pattern (see `kill.py:list_killed`). No SQL-level WHERE on JSON fields.

## Existing Module Patterns

### `core/kill.py` — closest analogue
- Stateless functions (not a class) operating on `conn`
- `kill_candidate(conn, id, reason)` → loads, validates state, mutates, stores
- `list_killed(conn)` → loads all, filters in Python, sorts
- Raises `ValueError` for not-found and invalid-state transitions
- Pattern: load → validate → mutate → store → return

### `modules/workflow_miner/miner.py` — class-based orchestrator
- `WorkflowMiner` class with injected dependencies (scraper, conn, profile)
- Uses `store_model`/`list_models` from core/db
- ID generation: `uuid4().hex[:12]`

### Test patterns (`tests/test_kill.py`)
- `_make_conn()` → `sqlite3.connect(":memory:")` + `init_db`
- `_make_candidate()` helper for test fixture construction
- Class-based test grouping (`TestKillCandidate`, `TestListKilled`)
- Tests verify both in-memory return values and persisted state (reload from DB)

## ID Generation

- Workflow miner uses `uuid4().hex[:12]` for domain candidates (e.g., `a1b2c3d4e5f6`)
- Ticket requests sequential IDs: `EXP-001`, `SIG-001`
- Sequential IDs require querying existing max ID. With JSON blob storage, this means loading all models to find the max.

## Stage Transition Rules

The spec defines a linear progression: MVE → Prototype → Product, with `killed` as terminal.

Valid transitions (from spec + domain logic):
- `mve → prototype` (signal validates)
- `mve → killed` (kill criteria met)
- `prototype → product` (strong sustained signal)
- `prototype → killed` (kill criteria met)
- `product → killed` (market collapse, strategic exit)

Invalid transitions:
- `killed → *` (terminal state, no resurrection)
- Backward: `product → prototype`, `prototype → mve` (no regression)
- Skip: `mve → product` (must go through prototype)

## Gaps and Observations

1. **No `updated_at` on Experiment** — ticket asks to check if needed. Useful for "last modified" display, but `stage_transitions[-1].timestamp` serves same purpose for stage changes. Signal timestamps cover signal recording. Low value addition.

2. **No `notes` on Experiment** — ticket asks to check. Could be useful for operator annotations at the experiment level (vs signal level). The `raw_evidence` field on Signal may suffice. Decision needed.

3. **Filtering performance** — all filtering is Python-side. For the expected scale (operator running <50 experiments, <500 signals), this is fine. No need for SQL indexes on JSON fields.

4. **StageTransition storage** — embedded in Experiment model, not separate table. This means updating a stage always involves loading and re-storing the full experiment. Consistent with existing patterns.

5. **Signal ↔ Experiment relationship** — signals reference experiments by `experiment_id` string. No foreign key enforcement at SQL level (JSON blobs). Validation must happen in application code.

6. **PainPoint must exist** — experiments reference pain points. Need to validate pain_point_id on creation or trust the caller. Existing pattern (kill.py) validates entity exists before operating.

7. **CompositeScore updates** — the ticket doesn't ask for score recalculation. Just data layer. Score computation is a separate concern (future signal evaluator logic).
