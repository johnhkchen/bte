# Design: T-001-06 Intelligence Layer CLI

## Decision 1: File Organization

**Options**:
- A) One file per command group: `mine.py`, `candidates.py`, `discover.py`, `pain_points.py`
- B) Two files by domain: `mining.py` (mine + candidates), `discovery.py` (discover + pain-points)
- C) Single file for all commands

**Choice: A — one file per command group.**

Rationale: Matches the existing `profile.py` pattern (one Click group per file, registered
in `main.py`). Each file stays focused (~80-120 lines). T-001-05 will also add subcommands
to the `candidates` group — having it in its own file avoids merge friction.

`mine` and `discover` are standalone commands (not groups), but they're complex enough
to warrant their own files for readability.

## Decision 2: Progress Output

**Options**:
- A) Modify WorkflowMiner/DiscoveryEngine to accept progress callbacks — invasive, changes
  interfaces established by T-001-03/04
- B) Before/after messages only (`click.echo("Mining sources...")` then `click.echo("Done.")`)
  — no mid-run visibility
- C) Configure Python logging to echo to terminal — the modules already emit `logger.info()`
  messages during adapter fetching ("Adapter X returned Y documents")

**Choice: C — logging handler that forwards to click.echo.**

Rationale: Both modules already log adapter-level events via `logger.info()`. A simple
`logging.StreamHandler` with a CLI-friendly formatter gives mid-run progress (adapter
completions, document counts) without modifying module interfaces. Supplement with
explicit `click.echo()` at phase boundaries (before fetching, before LLM analysis, on
completion).

Implementation: A helper function `setup_cli_logging()` that adds a handler to the
`bte.modules` logger namespace. Called at the start of `bte mine` and `bte discover`.

## Decision 3: Table Formatting

**Options**:
- A) Add `tabulate` as a dependency — clean tables, adds a dependency
- B) Hand-format with f-strings — zero dependencies, consistent with `bte status`
- C) Add `rich` — overkill for this use case

**Choice: B — hand-formatted f-strings.**

Rationale: The existing CLI uses plain `click.echo()` with f-strings (see `status` and
`profile show`). The candidate and pain-point list views have a small, fixed set of
columns. Hand-formatting keeps the dependency list minimal and is consistent with
established patterns. If we later need rich tables across many commands, we can add
a dependency then.

Format: header row + separator + data rows, with truncation for long fields. Example:
```
ID           Score  Status         Industry / Workflow
──────────── ───── ────────────── ─────────────────────────────────
a1b2c3d4e5f6  0.82  new            Real Estate / Document prep
```

## Decision 4: Composite Score Calculation

The ticket says "ranked by composite score" but DomainCandidate has no composite field —
it has four Score fields (pain_intensity, capability_match, willingness_to_pay,
competition_density).

**Options**:
- A) Simple average of the four Score.value fields
- B) Weighted average favoring pain_intensity and capability_match
- C) Add composite_score field to DomainCandidate model

**Choice: A — simple average, computed at display time.**

Rationale: No weighting scheme is specified. Computing at display time avoids model
changes and keeps it easy to adjust. The function lives in the candidates CLI module
as a small helper. If the spec later defines weights, we change one function.

Formula: `(pain_intensity.value + capability_match.value + willingness_to_pay.value + competition_density.value) / 4`

## Decision 5: Scraper Lifecycle

`bte mine` and `bte discover` need a Scraper instance. The Scraper requires a `db_path`
for its cache and is designed as a context manager.

**Choice**: Create Scraper inside the command function using `with Scraper(db_path) as scraper:`.
The `db_path` comes from `ctx.obj["config"].db_path` (same path as the main DB — the
scraper uses a separate `scrape_cache` table in that DB).

Wait — looking at the Scraper constructor, it takes `db_path: Path` and creates its own
connection. The CLI's `--db` flag already resolves the path. Pass it through.

## Decision 6: Error Handling

The ticket requires "helpful error messages when preconditions aren't met."

Preconditions to check:
- `bte mine`: operator profile must have at least a name (otherwise the miner has no
  capabilities to match against)
- `bte discover <id>`: candidate must exist in DB
- `bte candidates show <id>`: candidate must exist
- `bte candidates promote <id>`: candidate must exist and be in NEW status
- `bte pain-points list --candidate <id>`: candidate must exist

Pattern: Use `click.echo("Error: ...")` + `ctx.exit(1)` for user-facing errors. Don't
raise Click exceptions — keep control of the message format.

## Decision 7: JSON Output

The `--format json` option outputs the Pydantic model's JSON representation.
For list commands: output a JSON array. For show commands: output the single model.
Use `model.model_dump_json(indent=2)` for readability.

## Decision 8: Overlap with T-001-05

T-001-05 adds `bte candidates kill <id>` and `bte candidates killed` to the same
`candidates` group. Since T-001-06 depends on T-001-03 and T-001-04 (not T-001-05),
the tickets may land in either order.

**Choice**: Define the `candidates` Click group in `candidates.py`. T-001-05 will either
add its commands to this file or import the group — that's T-001-05's problem. We don't
pre-build anything for it.

## Rejected Alternatives

**Rich/tabulate for output**: Adds dependency for marginal gain. The data shapes are
simple and predictable.

**Async progress with spinners**: Would require asyncio or threading, contradicts project
convention of all-sync.

**Modifying module interfaces for progress**: Invasive change to code owned by T-001-03/04.
The logging approach gets the same information without touching module APIs.

**DB-level filtering/sorting**: list_models returns all rows. At the scale BTE operates
(dozens to low hundreds of candidates), Python-side filtering is fine. No need to
complicate the DB layer.
