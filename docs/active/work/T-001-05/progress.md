# Progress: T-001-05 Kill List and Domain Learning

## Completed

### Step 1: KillCategory, KillReason in core/models.py
- Added `KillCategory` enum with 5 categories
- Added `KillReason` model (category + detail)
- Changed `DomainCandidate.kill_reason` from `str | None` to `KillReason | None`
- Added `killed_at: datetime | None = None` field
- Added `migrate_kill_reason` model validator for backwards compat
- All 8 existing miner tests pass (migration validator handles old string data)

### Step 2-3: core/kill.py + tests
- `kill_candidate()` — load, validate, transition, store
- `list_killed()` — filter + sort by killed_at desc
- 6 tests: kill, not found, already killed, all categories, list, list empty

### Step 4: Fuzzy match models in workflow_miner/models.py
- `KillMatchResult` and `KillFilterResult` Pydantic models

### Step 5: Fuzzy matching in workflow_miner/miner.py
- Replaced single `_get_kill_list`/`_is_killed` with three methods:
  - `_get_killed_candidates()` returns full DomainCandidate objects
  - `_exact_filter()` fast pre-filter on industry::workflow key
  - `_fuzzy_filter()` LLM-assisted semantic similarity check
- Batched: one LLM call for all candidates vs. all killed domains
- Fallback: if LLM fails, keeps all candidates and logs warning
- Skip path: no LLM call when kill list is empty

### Step 6: Fuzzy filter tests
- 8 tests covering exact filter, fuzzy filter, mixed results, LLM fallback,
  empty kill list skip

### Step 7: CLI commands
- Added `kill` and `killed` commands to existing `candidates` group
- Interactive category selection + reason prompt when flags omitted
- Non-interactive via `--category` and `--reason` flags
- Updated `show` command to display structured kill reason
- Used existing `format_table` for killed listing

### Step 8: CLI tests
- 6 tests: kill with flags, interactive, not found, already killed,
  killed empty, killed shows entries

## Verification

- 184 tests pass (`uv run pytest`)
- 0 lint errors on changed files (`uv run ruff check`)
- 3 pre-existing lint warnings in db.py and llm.py (unused imports, not from this ticket)

## Acceptance Criteria Status

- [x] `DomainCandidate.status` transitions to `killed` with `kill_reason` populated
- [x] Kill reasons stored as structured data (category + freetext)
- [x] Workflow Miner reads kill list on each run and excludes killed domains
- [x] Fuzzy matching on kills (LLM-assisted similarity check)
- [x] `bte candidates kill <id> --reason "..."` CLI command
- [x] `bte candidates killed` lists all killed domains with reasons
- [x] Kill data persists across runs (SQLite)
- [x] Unit tests for kill list filtering and fuzzy matching
