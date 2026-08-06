# T-002-05 Plan: Signal Infrastructure CLI

## Step 1: Experiments CLI + Tests

Create `src/bte/cli/experiments.py`:
- `experiments` Click group
- `create` subcommand: argument pain_point_id, interactive kill criteria loop, calls `create_experiment`, echoes summary
- `list` subcommand: `--stage` choice, `--format` choice, calls `list_experiments`, sorts by overall score desc, table or json output
- `show` subcommand: argument experiment_id, calls `get_experiment`, `list_signals`, `get_latest_snapshot`, `evaluate_thresholds`, `generate_assessment`; displays full detail

Create `tests/test_cli_experiments.py`:
- Helper functions: `_make_conn`, `_make_pain_point`, `_invoke`
- Tests: create happy path (interactive input via CliRunner), create with missing pain point, list empty, list with data, list with stage filter, list json format, show full detail, show missing ID

**Verify:** `uv run pytest tests/test_cli_experiments.py`

## Step 2: Signals CLI + Tests

Create `src/bte/cli/signals.py`:
- `signals` Click group
- `record` subcommand: argument experiment_id, `--type` required choice, `--source` optional (default operator_annotation), `--evidence` optional, interactive value prompts, calls `record_signal`
- `list` subcommand: argument experiment_id, `--type`, `--source`, `--since` filters, calls `list_signals`, table output

Create `tests/test_cli_signals.py`:
- Fixtures: create pain point + experiment
- Tests: record happy path, record with all options, record missing experiment, list empty, list with data, list with filters

**Verify:** `uv run pytest tests/test_cli_signals.py`

## Step 3: Score Command + Tests

Create `src/bte/cli/score.py`:
- `score` standalone Click command
- Optional argument `experiment_id`, `--all` flag
- Mutual exclusion check (both → error, neither → error)
- Single mode: `score_experiment`, display scores + trajectory
- All mode: `score_all_active`, display scoreboard table

Create `tests/test_cli_score.py`:
- Tests: score single (with signals), score all, neither arg nor flag error, both arg and flag error, nonexistent experiment

**Verify:** `uv run pytest tests/test_cli_score.py`

## Step 4: Review CLI + Tests

Create `src/bte/cli/review.py`:
- `review` Click group with `invoke_without_command=True`
- Default (no subcommand): calls `generate_review`, displays briefing, loops recommendations with interactive accept/override, calls `record_decision`, displays resource allocation
- `history` subcommand: `--experiment` filter, calls `list_decisions`, table output

Create `tests/test_cli_review.py`:
- Mock `portfolio_manager.review.generate_review` to avoid LLM calls
- Tests: review with accept all, review with override, review no experiments, history empty, history with data, history with experiment filter

**Verify:** `uv run pytest tests/test_cli_review.py`

## Step 5: Register in main.py

Modify `src/bte/cli/main.py`:
- Add imports for `experiments`, `signals`, `score`, `review`
- Add `cli.add_command(...)` for each

**Verify:** `uv run pytest` (full suite), `uv run ruff check src/`

## Step 6: Integration Smoke Test

Run `uv run bte --help` and verify all new commands appear.
Run `uv run bte experiments list --help`, `bte signals --help`, etc. to verify help text.

## Testing Strategy

- **Unit tests per CLI file**: Each test file tests one CLI module in isolation
- **In-memory SQLite**: All tests use `:memory:` DB via `_make_conn()`
- **Interactive input**: `CliRunner(input="...\n...\n")` for stdin simulation
- **LLM mocking**: `unittest.mock.patch` on `generate_review` in review tests
- **Error paths**: Every command has at least one error test (missing entity, invalid input)
- **No integration tests with real LLM**: All LLM-calling paths are mocked
