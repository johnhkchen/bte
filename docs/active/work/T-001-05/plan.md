# Plan: T-001-05 Kill List and Domain Learning

## Step 1: Add KillCategory, KillReason to core/models.py

- Add `KillCategory` enum after `DomainStatus`
- Add `KillReason` model in supporting types section
- Change `DomainCandidate.kill_reason` from `str | None` to `KillReason | None`
- Add `killed_at: datetime | None = None` field
- Add `model_validator(mode="before")` for backwards-compat migration of plain strings

**Verify:** `uv run pytest tests/test_miner.py` — existing tests should still pass
(the migration validator handles the old `"not viable"` string in test fixtures).

## Step 2: Create core/kill.py

- `kill_candidate(conn, candidate_id, kill_reason)`:
  Load candidate, raise ValueError if not found, raise ValueError if already killed,
  set status=KILLED + kill_reason + killed_at, store, return.
- `list_killed(conn)`: load all, filter killed, sort by killed_at desc.

**Verify:** `uv run pytest tests/test_kill.py`

## Step 3: Write tests/test_kill.py

- `test_kill_candidate` — kill a NEW candidate, verify status/reason/killed_at
- `test_kill_candidate_not_found` — ValueError on missing id
- `test_kill_already_killed` — ValueError on double-kill
- `test_kill_reason_categories` — each category round-trips through DB
- `test_list_killed` — returns only killed candidates, sorted by killed_at
- `test_list_killed_empty` — empty list when none killed

## Step 4: Add fuzzy match models to workflow_miner/models.py

- `KillMatchResult` and `KillFilterResult` Pydantic models

**Verify:** import works

## Step 5: Update workflow_miner/miner.py for fuzzy matching

- Replace `_get_kill_list() -> set[str]` with `_get_killed_candidates() -> list[DomainCandidate]`
- Replace `_is_killed()` with `_exact_filter()` and `_fuzzy_filter()`
- `_exact_filter`: same key-based matching, returns candidates that survive
- `_fuzzy_filter`: formats prompt with surviving candidates + killed list,
  calls `llm.extract()` with `KillFilterResult`, returns candidates the LLM says to keep.
  Skips LLM call when kill list empty or no candidates remain.
- Update `run()` step 4 to call both filters in sequence

**Verify:** `uv run pytest tests/test_miner.py tests/test_kill_filter.py`

## Step 6: Write tests/test_kill_filter.py

- `test_exact_filter_removes_match` — exact industry::workflow match filtered
- `test_exact_filter_keeps_nonmatch` — different workflow survives
- `test_fuzzy_filter_removes_similar` — mock LLM returns is_similar=True for
  semantically similar workflow
- `test_fuzzy_filter_keeps_different` — mock LLM returns is_similar=False
- `test_fuzzy_filter_skips_empty_kill_list` — no LLM call when kill list empty
- `test_fuzzy_filter_fallback_on_error` — LLM failure falls back to exact-only
- Update `test_kill_list_filtering` to work with new two-stage filter

## Step 7: Create cli/candidates.py and register in cli/main.py

- `candidates` Click group
- `kill` command: argument `candidate_id`, options `--category` (Choice) and `--reason`
  Interactive category prompt when `--category` not provided.
  Calls `core.kill.kill_candidate()`.
- `killed` command: calls `core.kill.list_killed()`, prints formatted table.
- Add `cli.add_command(candidates)` in `main.py`

**Verify:** `uv run bte candidates --help`, `uv run pytest tests/test_candidates_cli.py`

## Step 8: Write tests/test_candidates_cli.py

- Use `click.testing.CliRunner` to test CLI commands
- `test_kill_with_flags` — `--category` + `--reason` flags, non-interactive
- `test_kill_interactive` — simulate input for category selection + reason
- `test_kill_not_found` — error message for missing candidate
- `test_killed_empty` — "No killed candidates" message
- `test_killed_shows_entries` — pre-kill some candidates, verify table output

## Step 9: Final verification

- `uv run pytest` — all tests pass
- `uv run ruff check src/` — no lint errors
- Review all acceptance criteria against implementation

## Testing Strategy

| Test file | What it covers |
|-----------|---------------|
| `tests/test_kill.py` | Core kill operations, DB round-trip, edge cases |
| `tests/test_kill_filter.py` | Exact + fuzzy filtering in miner, LLM mocking |
| `tests/test_candidates_cli.py` | CLI commands via CliRunner |
| `tests/test_miner.py` | Existing miner tests (should still pass) |

All tests mock LLM calls. DB tests use `:memory:` SQLite. CLI tests use CliRunner.
