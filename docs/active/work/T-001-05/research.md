# Research: T-001-05 Kill List and Domain Learning

## What Exists

### DomainCandidate model (`core/models.py:113-128`)

Already has the fields needed for kills:
- `status: DomainStatus` — enum includes `KILLED`
- `kill_reason: str | None` — freetext field, currently unstructured

The `DomainStatus` enum (`core/models.py:19-24`) has five states: `NEW`, `INVESTIGATING`,
`TESTING`, `ACTIVE`, `KILLED`. The kill transition is already modeled at the type level.

### DB layer (`core/db.py`)

Generic JSON-blob storage. Tables keyed by `id`, data stored as serialized Pydantic JSON.
No query-level filtering — `list_models()` loads all rows and deserializes. Filtering happens
in Python after load.

Relevant functions:
- `store_model(conn, table, model)` — INSERT OR REPLACE by id
- `load_model(conn, table, model_id, model_class)` — single lookup
- `list_models(conn, table, model_class)` — full table scan + deserialize

No dedicated kill list table exists. Killed candidates live in `domain_candidates` table
with `status: "killed"` in their JSON data.

### WorkflowMiner kill list filtering (`modules/workflow_miner/miner.py:107-119`)

Already implemented (from T-001-03):

```python
def _get_kill_list(self) -> set[str]:
    all_candidates = list_models(self._conn, "domain_candidates", DomainCandidate)
    return {self._candidate_key(c) for c in all_candidates if c.status == DomainStatus.KILLED}

def _is_killed(self, candidate: ScoredCandidate, killed: set[str]) -> bool:
    key = f"{candidate.industry.lower().strip()}::{candidate.workflow.lower().strip()}"
    return key in killed
```

Matching is **exact string** on `industry::workflow` compound key. No fuzzy matching.
A killed "wedding photography editing" would NOT suppress "event photography post-processing".

### Existing test coverage (`tests/test_miner.py:216-257`)

`test_kill_list_filtering` pre-stores a killed candidate, runs the miner with two scored
candidates (one matching, one new), and asserts only the new one survives. Uses exact
industry::workflow matching.

### CLI (`cli/main.py`)

Current commands: `bte status`, `bte init`, `bte profile show`, `bte profile edit`.
No `bte candidates` command group exists. No way to kill a candidate or list killed candidates
from the CLI.

### Portfolio Manager (`modules/portfolio_manager/__init__.py`)

Empty stub — only a docstring. No kill logic implemented yet. Per the spec, the Portfolio
Manager is the primary source of kill decisions, but for Sub-Project 1 the ticket scopes
this as an operator-initiated action via CLI.

## What the Ticket Requires

### 1. Structured kill reasons (AC #2)

Currently `kill_reason` is `str | None`. The ticket requires structured data:
- Category: one of "no capability match", "market too small", "too competitive",
  "no willingness to pay", "other"
- Freetext: additional context

This means either changing `kill_reason` from `str` to a structured type, or adding
a new field. The current model already has `kill_reason: str | None` used in tests
and the DB — so we need to handle backwards compatibility or migrate.

### 2. Status transition to `killed` (AC #1)

No formal state machine exists. Status is a plain enum field on the model — any transition
is valid. The ticket just needs `status = KILLED` and `kill_reason` populated. A function
to perform the kill (load, validate status, set fields, store) would be the clean path.

### 3. Fuzzy matching on kills (AC #4)

The current exact `industry::workflow` matching is insufficient. The ticket requires
LLM-assisted similarity: killing "wedding photography editing" should suppress
"event photography post-processing".

This means `_is_killed()` can't just be a set lookup. It needs to call the LLM to
compare each new candidate against the kill list. This changes the filtering from O(1)
per candidate to O(n) LLM calls per candidate (or batched).

Relevant: `core/llm.py` provides `complete()` and `extract()`. The fuzzy check could
use `extract()` with a boolean-result model, or `complete()` with a yes/no prompt.

### 4. CLI commands (AC #5, #6)

- `bte candidates kill <id> --reason "..."` — needs to parse structured reason
- `bte candidates killed` — list all killed domains with reasons

This requires a new `candidates` command group in the CLI, similar to the `profile` group.

### 5. Persistence (AC #7)

Already handled — `store_model` does INSERT OR REPLACE, and killed candidates are already
stored in the `domain_candidates` table. The structured kill reason just needs to serialize
correctly.

### 6. Unit tests (AC #8)

Need tests for:
- Kill list filtering (existing basic test, needs fuzzy matching tests)
- Fuzzy matching logic
- CLI kill command
- CLI killed listing
- Structured kill reason round-trip through DB

## Key Files

| File | Role | Change needed |
|------|------|--------------|
| `core/models.py` | Data contracts | Add `KillReason` model, update `kill_reason` field type |
| `core/db.py` | Storage layer | No changes (generic JSON storage handles new types) |
| `core/llm.py` | LLM wrapper | No changes (existing `extract`/`complete` suffice) |
| `modules/workflow_miner/miner.py` | Miner orchestrator | Replace exact matching with fuzzy matching |
| `cli/main.py` | CLI entry | Add `candidates` command group |
| `cli/candidates.py` | CLI commands (new) | `kill` and `killed` commands |
| `tests/test_miner.py` | Miner tests | Add fuzzy matching tests |
| `tests/test_candidates_cli.py` | CLI tests (new) | Test kill and killed commands |

## Constraints and Boundaries

- **No Portfolio Manager integration yet.** The ticket scopes kills as operator-initiated
  via CLI. Portfolio Manager integration comes later.
- **No pattern extraction across kills.** That's Sub-Project 5 (Auto-Documentarian).
  We just store structured reasons now.
- **LLM cost for fuzzy matching.** Each miner run will need LLM calls to compare new
  candidates against the kill list. With a small kill list this is fine; with a large one
  it could be expensive. Batching the comparison into a single prompt is important.
- **Backwards compatibility.** Changing `kill_reason` from `str | None` to a structured
  type needs to handle existing DB entries that have plain strings. Pydantic validators
  can help here.
- **The DB layer is scan-based.** `list_models` loads all candidates to find killed ones.
  This is fine for the expected scale (tens to hundreds of candidates) but worth noting.

## Patterns from the Codebase

- **Pydantic all the way.** Every data contract is a Pydantic model. New types should follow.
- **Functions over classes** for stateless operations. Classes when there's internal state
  (WorkflowMiner holds conn, scraper, profile).
- **Click CLI pattern.** Groups for namespacing (`profile` group pattern). Commands get
  `@click.pass_context` and pull `conn`/`config` from `ctx.obj`.
- **LLM extraction pattern.** `llm.extract(prompt, ModelClass, system=...)` for structured
  output. Used in both pipeline phases.
- **Test pattern.** `_make_conn()` for `:memory:` SQLite, `patch` for LLM calls,
  `FakeAdapter` for source adapters.

## Open Questions

1. Should fuzzy matching be an LLM call per candidate, or a batched comparison of all
   new candidates against the full kill list in one prompt?
2. Should the `KillReason` model be a new field or replace the existing `kill_reason: str`?
   Replacing is cleaner but needs a migration validator.
3. Should `bte candidates` also support listing non-killed candidates (e.g., `bte candidates list`)?
   The ticket only specifies `kill` and `killed`, but a `list` subcommand seems natural.
