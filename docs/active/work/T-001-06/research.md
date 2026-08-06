# Research: T-001-06 Intelligence Layer CLI

## Existing CLI Infrastructure

**Root group** (`src/bte/cli/main.py`): Click group `cli` with global `--db` option
(default `~/.bte/bte.db`). Context object carries `config` (BTEConfig) and `conn`
(sqlite3.Connection). Database auto-initialized via `init_db(conn)` on every invocation.

**Existing commands**:
- `bte init` — interactive operator profile setup
- `bte status` — shows operator name + entity counts
- `bte profile show` / `bte profile edit` — profile management (Click group pattern)

**Entry point**: `pyproject.toml` declares `bte = "bte.cli.main:cli"`.

**Pattern**: Commands use `@click.pass_context`, pull `ctx.obj["config"]` and `ctx.obj["conn"]`.
Profile commands live in `src/bte/cli/profile.py`, registered via `cli.add_command(profile)` in
`main.py`. This is the pattern new command groups should follow.

## Workflow Miner Module (T-001-03, done)

**Location**: `src/bte/modules/workflow_miner/`

**Public API**: `WorkflowMiner(scraper, conn, profile, adapters=None)` with `.run() -> list[DomainCandidate]`.

**Inputs**:
- `scraper: Scraper` — shared HTTP client with rate limiting, caching, robots.txt
- `conn: sqlite3.Connection` — for storing results and loading kill list
- `profile: OperatorProfile` — anchors capability_match scoring
- `adapters` — optional; defaults to Indeed, Upwork, Reddit adapters

**Flow**: fetch sources → LLM extract signals (batched) → LLM score/deduplicate →
kill list filter → convert to DomainCandidate → store_model to DB.

**Error type**: `MinerError` (raised on critical failures).

**No progress callbacks** — the module does not currently emit progress events. Long-running
phases are: adapter fetching (network I/O) and LLM pipeline (two extract() calls per batch).

## Customer Discovery Module (T-001-04, done)

**Location**: `src/bte/modules/customer_discovery/`

**Public API**: `DiscoveryEngine(scraper, conn, adapters=None)` with
`.run(candidate: DomainCandidate) -> list[PainPoint]`.

**Inputs**:
- `scraper: Scraper` — shared HTTP client
- `conn: sqlite3.Connection` — for storing results
- `candidate: DomainCandidate` — the domain to deep-dive

**Flow**: fetch community posts → LLM extract complaints (batched) → LLM cluster into
pain points → convert to PainPoint → store_model to DB. Also updates candidate status
to INVESTIGATING.

**Error type**: `DiscoveryError`.

**No progress callbacks** — same situation as Workflow Miner.

## Core Models

**Location**: `src/bte/core/models.py`

**DomainCandidate** fields: `id` (12-char hex), `industry`, `role`, `workflow`,
`pain_intensity`, `capability_match`, `competition_density`, `willingness_to_pay` (all Score),
`market_size` (Estimate), `evidence` (list[Evidence]), `status` (DomainStatus), `kill_reason`,
`created_at`.

**DomainStatus** enum: NEW, INVESTIGATING, TESTING, ACTIVE, KILLED.

**PainPoint** fields: `id`, `domain_candidate_id`, `description`, `user_language` (list[str]),
`frequency`, `intensity` (Score), `current_solutions` (list[Solution]),
`willingness_to_pay` (Estimate), `persona` (Persona), `channels` (list[Channel]),
`evidence` (list[Evidence]), `created_at`.

**Score**: `value` (0-1 float), `reasoning` (str).
**Estimate**: `low`, `mid`, `high` (float), `unit` (str), `reasoning` (str).
**Persona**: `role`, `industry`, `description`, `budget_authority`, `technical_sophistication`.
**Channel**: `name`, `type`, `url`, `estimated_reach`.

## Core DB Layer

**Location**: `src/bte/core/db.py`

**Functions**: `get_connection(path)`, `init_db(conn)`, `store_model(conn, table, model)`,
`load_model(conn, table, id, class)`, `list_models(conn, table, class)`.

**Storage**: Flat JSON blobs — each table has `id` (PK) and `data` (JSON text).
Models serialized via Pydantic `model_dump_json()`, deserialized via `model_validate_json()`.

**No filtering/sorting at DB level** — `list_models` returns all rows; filtering/sorting
must happen in Python. This is fine for CLI display (small datasets).

## Core Config

**Location**: `src/bte/core/config.py`

**BTEConfig**: `operator` (OperatorProfile), `db_path`, `default_model`,
`max_concurrent_experiments`.

**OperatorProfile**: `name`, `capabilities` (list[Capability]), `tools`, `delivery_speed`,
`cost_structure`, `quality_tier`, `domain_experience`, `strengths`, `constraints`.

**Load/save**: `load_config()` reads `~/.bte/config.json`, `save_config(config)` writes it.
Returns defaults if file doesn't exist.

## Scraper

**Location**: `src/bte/core/scraper.py`

**API**: `Scraper(db_path, _client=None)` as context manager. `.fetch(url, extract_text=True) -> ScrapeResult`.

Features: per-domain rate limiting, robots.txt compliance, exponential backoff, response caching,
HTML→text extraction.

## Test Patterns

**Location**: `tests/`

- In-memory SQLite: `sqlite3.connect(":memory:")` + `init_db(conn)`
- Mock HTTP: `httpx.MockTransport(handler)` in `httpx.Client(transport=...)`
- Mock LLM: `patch("bte.modules.*.pipeline.llm.extract", side_effect=[...])`
- Helper factories: `_make_conn()`, `_make_signal()`, etc.
- No pytest fixtures — plain functions with local setup

**No CLI tests exist yet** — Click's `CliRunner` would be the standard approach. The
existing tests focus on module internals and adapters.

## Overlap with T-001-05

T-001-05 (open, kill list CLI) includes `bte candidates kill <id>` and
`bte candidates killed`. Both T-001-05 and T-001-06 need a `candidates` Click group.
The `candidates` group should be defined in one place; whichever ticket lands second
adds its subcommands to the existing group.

## Constraints and Gaps

1. **No progress callbacks**: Neither WorkflowMiner nor DiscoveryEngine emit progress
   events. Adding progress output requires either: (a) modifying the modules to accept a
   callback, or (b) wrapping the run() call with before/after messages only (no mid-run
   progress). Option (b) is simpler and avoids changing module interfaces established
   by T-001-03/04.

2. **No DB-level filtering**: `list_models` loads everything. For candidates list with
   `--status` filter, we filter in Python. Acceptable at current scale.

3. **No table formatting dependency**: The project doesn't currently include a table
   formatting library (no tabulate, rich, etc. in pyproject.toml). Options: add a
   dependency, or hand-format with string padding.

4. **Composite score**: The ticket says candidates list should rank by "composite score".
   DomainCandidate has no composite_score field — it has 5 individual Score fields. A
   composite needs to be computed (e.g., weighted average of the .value fields).

5. **Scraper lifecycle**: Scraper needs a db_path for its cache DB. The CLI `--db` flag
   provides this. Scraper should be created as a context manager within commands that
   need it (`bte mine`, `bte discover`).

6. **promote semantics**: "promote" means changing status from NEW to INVESTIGATING.
   The module already sets INVESTIGATING when discovery runs, so promote is an explicit
   operator override before running discovery.

## Files Relevant to This Ticket

| File | Role |
|---|---|
| `src/bte/cli/main.py` | Root CLI group, add new command groups here |
| `src/bte/cli/profile.py` | Reference for Click group pattern |
| `src/bte/modules/workflow_miner/__init__.py` | WorkflowMiner import |
| `src/bte/modules/workflow_miner/miner.py` | WorkflowMiner.run() |
| `src/bte/modules/customer_discovery/__init__.py` | DiscoveryEngine import |
| `src/bte/modules/customer_discovery/engine.py` | DiscoveryEngine.run() |
| `src/bte/core/models.py` | DomainCandidate, PainPoint, DomainStatus |
| `src/bte/core/db.py` | store_model, load_model, list_models |
| `src/bte/core/config.py` | BTEConfig, OperatorProfile, load_config |
| `src/bte/core/scraper.py` | Scraper context manager |
| `pyproject.toml` | Dependencies (may need table formatter) |
