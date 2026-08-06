# Progress: T-001-06 Intelligence Layer CLI

## Status: Complete

## Completed
- [x] Research phase
- [x] Design phase
- [x] Structure phase
- [x] Plan phase
- [x] Step 1: Create `src/bte/cli/formatting.py` — shared helpers
- [x] Step 2: Create `src/bte/cli/candidates.py` — list, show, promote
- [x] Step 3: Create `src/bte/cli/pain_points.py` — list, show
- [x] Step 4: Create `src/bte/cli/mine.py` — run Workflow Miner
- [x] Step 5: Create `src/bte/cli/discover.py` — run Customer Discovery
- [x] Step 6: Wire commands in `main.py`
- [x] Step 7: Write `tests/test_cli_candidates.py` (10 tests)
- [x] Step 8: Write `tests/test_cli_pain_points.py` (7 tests)
- [x] Step 9: Write `tests/test_cli_mine.py` (6 tests)
- [x] Step 10: Write `tests/test_cli_discover.py` (4 tests)
- [x] Step 11: Full test suite (170/170 passed) + lint clean on new files

## Deviations from Plan
- Tests invoke subcommand groups directly instead of going through the root `cli` group.
  The root group's callback creates a new DB connection from config, overwriting any
  in-memory connection passed via `obj=`. Invoking subcommands directly with `obj=`
  preserves the test's in-memory DB connection. The `--db` flag integration is implicitly
  tested by the root group's existing behavior.

## Files Created
- `src/bte/cli/formatting.py`
- `src/bte/cli/candidates.py`
- `src/bte/cli/discover.py`
- `src/bte/cli/mine.py`
- `src/bte/cli/pain_points.py`
- `tests/test_cli_candidates.py`
- `tests/test_cli_discover.py`
- `tests/test_cli_mine.py`
- `tests/test_cli_pain_points.py`

## Files Modified
- `src/bte/cli/main.py` (added imports and command registration)
