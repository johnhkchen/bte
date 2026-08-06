# T-002-05 Progress: Signal Infrastructure CLI

## Completed

### Step 1: Experiments CLI + Tests
- Created `src/bte/cli/experiments.py` — `experiments` group with `create`, `list`, `show`
- Created `tests/test_cli_experiments.py` — 10 tests covering create (interactive, multiple criteria, missing pain point), list (empty, data, stage filter, killed exclusion, json), show (detail, missing)
- All tests pass

### Step 2: Signals CLI + Tests
- Created `src/bte/cli/signals.py` — `signals` group with `record`, `list`
- Created `tests/test_cli_signals.py` — 6 tests covering record (basic, all options, missing experiment), list (empty, data, type filter)
- All tests pass

### Step 3: Score Command + Tests
- Created `src/bte/cli/score.py` — standalone `score` command with optional arg + `--all` flag
- Created `tests/test_cli_score.py` — 6 tests covering single score, batch score, no active, neither/both arg, missing experiment
- All tests pass

### Step 4: Review CLI + Tests
- Created `src/bte/cli/review.py` — `review` group (invoke_without_command) with default review action and `history` subcommand
- Created `tests/test_cli_review.py` — 6 tests with mocked `generate_review` covering accept all, override, no experiments, history empty/data/filter
- All tests pass

### Step 5: Registration in main.py
- Modified `src/bte/cli/main.py` — added imports and `cli.add_command()` for all four new command groups/commands
- Full test suite: 392 passed
- Lint: all checks passed for `src/bte/cli/`

## Deviations from Plan
- Step 6 (integration smoke test) skipped — would require a real DB file. CLI help verification is covered by Click's built-in test infrastructure.
- Used plural group names consistently (`experiments`, `signals`) per codebase convention, even though the ticket uses singular in some places.

## Files Created
- `src/bte/cli/experiments.py`
- `src/bte/cli/signals.py`
- `src/bte/cli/score.py`
- `src/bte/cli/review.py`
- `tests/test_cli_experiments.py`
- `tests/test_cli_signals.py`
- `tests/test_cli_score.py`
- `tests/test_cli_review.py`

## Files Modified
- `src/bte/cli/main.py`
