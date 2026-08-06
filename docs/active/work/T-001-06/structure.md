# Structure: T-001-06 Intelligence Layer CLI

## Files Created

### `src/bte/cli/mine.py` (~70 lines)

Standalone Click command for running the Workflow Miner.

```
mine(ctx, sources, limit)      # @cli.command(), --sources, --limit options
```

- Validates operator profile has a name (exit with helpful message if not)
- Sets up CLI logging for `bte.modules.workflow_miner`
- Creates Scraper context manager using db_path from ctx
- Instantiates WorkflowMiner, calls .run()
- Echoes summary: number of candidates found, top candidate preview
- Catches MinerError and displays user-friendly message
- `--sources`: comma-separated adapter names to limit (indeed, upwork, reddit)
- `--limit`: integer cap on candidates returned (slice after run)

### `src/bte/cli/candidates.py` (~120 lines)

Click group with list, show, promote subcommands.

```
candidates(ctx)                # @click.group()
candidates_list(ctx, status, format)  # list subcommand
candidates_show(ctx, candidate_id)    # show subcommand
candidates_promote(ctx, candidate_id) # promote subcommand
```

**`list`**: Loads all DomainCandidates via `list_models`. Filters by `--status` if
provided. Computes composite score (avg of 4 Score.value fields). Sorts descending.
Excludes killed by default (unless `--status killed`). Outputs table or JSON.

Table columns: ID (12 char), Score (composite, 4 digits), Status (padded), Industry /
Workflow (truncated to terminal width).

**`show`**: Loads single candidate via `load_model`. Displays all fields in a readable
format — scores with reasoning, evidence list, market size estimate, status.

**`promote`**: Loads candidate, validates status is NEW, sets to INVESTIGATING,
stores back via `store_model`. Echoes confirmation.

### `src/bte/cli/discover.py` (~60 lines)

Standalone Click command for running Customer Discovery on a candidate.

```
discover(ctx, candidate_id)    # @cli.command(), argument for candidate ID
```

- Loads candidate from DB (exit with message if not found)
- Sets up CLI logging for `bte.modules.customer_discovery`
- Creates Scraper, instantiates DiscoveryEngine, calls .run(candidate)
- Echoes summary: number of pain points found, top pain point preview
- Catches DiscoveryError and displays user-friendly message

### `src/bte/cli/pain_points.py` (~100 lines)

Click group with list and show subcommands.

```
pain_points(ctx)               # @click.group(), name="pain-points"
pain_points_list(ctx, candidate, format)  # list subcommand
pain_points_show(ctx, pain_point_id)      # show subcommand
```

**`list`**: Loads all PainPoints via `list_models`. Filters by `--candidate` ID if
provided (matches `domain_candidate_id`). Sorts by frequency.value descending.
Outputs table or JSON.

Table columns: ID, Score (frequency), Candidate ID, Description (truncated).

**`show`**: Loads single pain point. Displays all fields — description, user language
quotes, persona details, channels, current solutions, evidence, scores with reasoning.

### `src/bte/cli/formatting.py` (~60 lines)

Shared formatting helpers used by multiple command modules.

```
composite_score(c: DomainCandidate) -> float
format_table(headers: list[str], rows: list[list[str]]) -> str
setup_cli_logging(namespace: str) -> None
```

**`composite_score`**: Computes average of the four Score.value fields on DomainCandidate.

**`format_table`**: Takes headers and string rows, computes column widths, outputs
formatted table with separator line. Handles truncation.

**`setup_cli_logging`**: Adds a StreamHandler to the given logger namespace that
formats messages as `  → {message}` for clean CLI output. Uses stderr so it doesn't
interfere with JSON output.

## Files Modified

### `src/bte/cli/main.py` (add 4 import + registration lines)

Add imports and `cli.add_command()` calls for the four new modules:

```python
from bte.cli.mine import mine
from bte.cli.candidates import candidates
from bte.cli.discover import discover
from bte.cli.pain_points import pain_points

cli.add_command(mine)
cli.add_command(candidates)
cli.add_command(discover)
cli.add_command(pain_points)
```

## Files Created (Tests)

### `tests/test_cli_mine.py` (~80 lines)

Tests for `bte mine` command using Click's CliRunner.

- Test successful run with mocked WorkflowMiner
- Test error when no operator profile configured
- Test --sources filtering
- Test --limit flag
- Test MinerError handling

### `tests/test_cli_candidates.py` (~120 lines)

Tests for `bte candidates` commands.

- Test list with default sorting (composite score descending)
- Test list --status filter
- Test list --format json
- Test list excludes killed by default
- Test show with valid ID
- Test show with missing ID
- Test promote from NEW to INVESTIGATING
- Test promote fails on non-NEW candidate

### `tests/test_cli_discover.py` (~70 lines)

Tests for `bte discover` command.

- Test successful run with mocked DiscoveryEngine
- Test error when candidate not found
- Test DiscoveryError handling

### `tests/test_cli_pain_points.py` (~80 lines)

Tests for `bte pain-points` commands.

- Test list with all pain points
- Test list --candidate filter
- Test list --format json
- Test show with valid ID
- Test show with missing ID

## Module Boundaries

```
main.py ──┬── mine.py ──────────> WorkflowMiner (via modules/)
           ├── candidates.py ───> db.py (load_model, list_models, store_model)
           ├── discover.py ─────> DiscoveryEngine (via modules/)
           ├── pain_points.py ──> db.py (load_model, list_models)
           └── formatting.py     (shared by all above)
```

All CLI modules depend on `core/db.py` for data access and `core/models.py` for types.
`mine.py` and `discover.py` additionally depend on their respective module packages
and `core/scraper.py`.

## Ordering Constraints

1. `formatting.py` first — shared dependency
2. `candidates.py` and `pain_points.py` next — pure DB read/write, no module deps
3. `mine.py` and `discover.py` — depend on module packages
4. `main.py` modifications last — registration wiring
5. Tests can be written alongside each file

## Interface Contracts

All commands receive `ctx.obj["conn"]` and `ctx.obj["config"]` from the root group.
Commands that need the Scraper create it internally. No command modifies the config.
All commands that accept `--format` default to table output.
