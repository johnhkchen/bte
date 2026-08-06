# Plan: T-001-06 Intelligence Layer CLI

## Step 1: Create `src/bte/cli/formatting.py`

Shared helpers used by all CLI command modules.

**`composite_score(candidate)`**: Returns float average of pain_intensity.value,
capability_match.value, willingness_to_pay.value, competition_density.value.

**`format_table(headers, rows)`**: Computes max width per column from headers + data.
Prints header row, separator (─ chars), then data rows. All strings, caller handles
formatting individual values.

**`setup_cli_logging(namespace)`**: Creates a `logging.StreamHandler(sys.stderr)` with
format `"  → %(message)s"`, adds it to `logging.getLogger(namespace)`, sets level INFO.

**Verify**: Import and call each function with sample data in a quick manual check
or proceed directly to tests in later steps.

## Step 2: Create `src/bte/cli/candidates.py`

Click group `candidates` with three subcommands.

**`candidates` group**: `@click.group()` with docstring.

**`list` subcommand**:
- Options: `--status` (choice from DomainStatus values), `--format` (choice: table/json)
- Load all via `list_models(conn, "domain_candidates", DomainCandidate)`
- Filter: if `--status` given, filter to matching. Otherwise exclude KILLED.
- Sort: by `composite_score()` descending
- Output: table via `format_table` or JSON array via `model_dump_json`

**`show` subcommand**:
- Argument: `candidate_id`
- Load via `load_model`. Exit 1 with message if not found.
- Display: all fields formatted readably — id, industry, role, workflow, status,
  each score (value + reasoning), market_size estimate, evidence list, created_at.

**`promote` subcommand**:
- Argument: `candidate_id`
- Load candidate. Exit 1 if not found.
- Check status is NEW. Exit 1 with message if not (e.g., "already investigating").
- Set status to INVESTIGATING, store_model back.
- Echo confirmation.

**Verify**: `uv run pytest tests/test_cli_candidates.py` (written in step 6).

## Step 3: Create `src/bte/cli/pain_points.py`

Click group `pain_points` registered as name `"pain-points"` (hyphenated CLI name).

**`list` subcommand**:
- Options: `--candidate` (string, filter by domain_candidate_id), `--format` (table/json)
- Load all via `list_models(conn, "pain_points", PainPoint)`
- Filter by candidate ID if given
- Sort: by frequency.value descending
- Output: table or JSON

**`show` subcommand**:
- Argument: `pain_point_id`
- Load via `load_model`. Exit 1 if not found.
- Display: description, user_language quotes, persona (role, industry, description,
  budget_authority, technical_sophistication), channels list, current_solutions list,
  frequency + intensity scores with reasoning, willingness_to_pay estimate, evidence.

**Verify**: `uv run pytest tests/test_cli_pain_points.py` (written in step 7).

## Step 4: Create `src/bte/cli/mine.py`

Standalone command `mine`.

- Options: `--sources` (string, comma-separated adapter names), `--limit` (int)
- Load config, check operator has a name. Exit 1 if not.
- Call `setup_cli_logging("bte.modules.workflow_miner")`
- Echo "Mining workflow opportunities..."
- Create Scraper context, build adapter list based on --sources flag (map name strings
  to adapter classes: "indeed" -> IndeedAdapter, etc.)
- Instantiate WorkflowMiner, call .run()
- If --limit, slice results
- Echo summary: "Found {n} candidates" + brief listing of top results
- Catch MinerError: echo error message, exit 1

**Verify**: `uv run pytest tests/test_cli_mine.py` (written in step 8).

## Step 5: Create `src/bte/cli/discover.py`

Standalone command `discover`.

- Argument: `candidate_id`
- Load candidate from DB. Exit 1 if not found.
- Call `setup_cli_logging("bte.modules.customer_discovery")`
- Echo "Running customer discovery for: {candidate.workflow}..."
- Create Scraper context, instantiate DiscoveryEngine, call .run(candidate)
- Echo summary: "Found {n} pain points" + brief listing
- Catch DiscoveryError: echo error message, exit 1

**Verify**: `uv run pytest tests/test_cli_discover.py` (written in step 9).

## Step 6: Wire commands in `src/bte/cli/main.py`

Add imports and `cli.add_command()` for mine, candidates, discover, pain_points.

**Verify**: `uv run bte --help` shows all new commands.

## Step 7: Write `tests/test_cli_candidates.py`

Test strategy: Use Click's `CliRunner` with `cli.main` as the entry point. Seed an
in-memory DB with test DomainCandidate objects. Pass `--db` pointing to a temp file
(CliRunner doesn't support in-memory easily — use `tmp_path` or a named temp DB).

Actually: override `ctx.obj` by invoking the subcommand directly with `CliRunner` and
the group, passing `--db` to a tempfile. Or: use `cli` as the top-level group and
pass `["--db", str(tmp_db), "candidates", "list"]`.

Tests:
- list: default sort, excludes killed
- list --status new: filter works
- list --format json: valid JSON output
- show <valid-id>: displays candidate details
- show <missing-id>: error message, exit code 1
- promote <valid-new-id>: status changes to investigating
- promote <non-new-id>: error message

## Step 8: Write `tests/test_cli_pain_points.py`

Same pattern as candidates tests.

- list: shows all pain points
- list --candidate <id>: filtered results
- list --format json: valid JSON
- show <valid-id>: displays details
- show <missing-id>: error message

## Step 9: Write `tests/test_cli_mine.py`

Mock `WorkflowMiner` at `bte.cli.mine.WorkflowMiner` (patch where it's used).
Mock Scraper to avoid network calls.

- Successful run: returns candidates, output contains count
- No profile name: error message about configuring profile
- MinerError: friendly error output
- --limit flag: output limited

## Step 10: Write `tests/test_cli_discover.py`

Mock `DiscoveryEngine` at `bte.cli.discover.DiscoveryEngine`. Mock Scraper.

- Successful run: returns pain points, output contains count
- Candidate not found: error message
- DiscoveryError: friendly error output

## Step 11: Run full test suite + lint

```bash
uv run pytest
uv run ruff check src/
```

Fix any issues.

## Testing Strategy Summary

| Component | Test Type | Mocking |
|---|---|---|
| formatting.py | Unit | None (pure functions) |
| candidates.py | CLI integration | Seeded DB via temp file |
| pain_points.py | CLI integration | Seeded DB via temp file |
| mine.py | CLI integration | Patched WorkflowMiner + Scraper |
| discover.py | CLI integration | Patched DiscoveryEngine + Scraper |

All tests use `CliRunner` from Click's testing utilities. DB tests create a temp SQLite
file, initialize it with `init_db`, and seed test models via `store_model`.
