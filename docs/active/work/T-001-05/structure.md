# Structure: T-001-05 Kill List and Domain Learning

## Files Modified

### `src/bte/core/models.py`

Add after `DomainStatus` enum (~line 25):

```python
class KillCategory(str, Enum):
    NO_CAPABILITY_MATCH = "no capability match"
    MARKET_TOO_SMALL = "market too small"
    TOO_COMPETITIVE = "too competitive"
    NO_WILLINGNESS_TO_PAY = "no willingness to pay"
    OTHER = "other"
```

Add in supporting types section (~line 66):

```python
class KillReason(BaseModel):
    category: KillCategory
    detail: str = ""
```

Modify `DomainCandidate`:
- Change `kill_reason: str | None = None` to `kill_reason: KillReason | None = None`
- Add `killed_at: datetime | None = None`
- Add `model_validator(mode="before")` to migrate plain string kill_reason from old DB rows

### `src/bte/core/kill.py` (new)

Public interface:
- `kill_candidate(conn, candidate_id, kill_reason) -> DomainCandidate`
  Load by id, validate not already killed, set status/kill_reason/killed_at, store, return.
- `list_killed(conn) -> list[DomainCandidate]`
  Load all candidates, filter to status==KILLED, return sorted by killed_at desc.

No class — stateless functions. Imports from `core.db` and `core.models`.

### `src/bte/modules/workflow_miner/miner.py`

Replace `_get_kill_list` and `_is_killed` with a two-stage filter:

1. Exact pre-filter: same `industry::workflow` key matching as today (fast, no LLM).
2. Fuzzy filter: for candidates surviving exact filter, call LLM with full kill list.
   Skip if kill list is empty or all candidates already filtered.

New private methods:
- `_get_killed_candidates() -> list[DomainCandidate]` — returns killed candidates (not keys)
- `_exact_filter(scored, killed) -> list[ScoredCandidate]` — exact key matching
- `_fuzzy_filter(scored, killed) -> list[ScoredCandidate]` — LLM-assisted similarity

The `run()` method's step 4 changes from the current two-line filter to calling these
methods in sequence.

### `src/bte/modules/workflow_miner/models.py`

Add fuzzy match result types:

```python
class KillMatchResult(BaseModel):
    candidate_workflow: str
    is_similar: bool
    matched_killed_workflow: str = ""
    reasoning: str = ""

class KillFilterResult(BaseModel):
    matches: list[KillMatchResult]
```

### `src/bte/cli/candidates.py` (new)

Click command group `candidates` with two commands:

- `kill`: argument `candidate_id`, options `--category` and `--reason`.
  Interactive mode when flags missing (category selection list + reason prompt).
  Calls `core.kill.kill_candidate()`.

- `killed`: no arguments. Calls `core.kill.list_killed()`, formats as table.

### `src/bte/cli/main.py`

Add one import + one `cli.add_command(candidates)` line, same as `profile`.

## Files Created

| File | Purpose |
|------|---------|
| `src/bte/core/kill.py` | Kill domain operations |
| `src/bte/cli/candidates.py` | CLI commands for candidates |
| `tests/test_kill.py` | Tests for kill operations |
| `tests/test_kill_filter.py` | Tests for fuzzy kill filtering in miner |
| `tests/test_candidates_cli.py` | Tests for CLI commands |

## Module Boundaries

```
CLI layer (cli/candidates.py)
    │
    ├─ kill command ──→ core/kill.py ──→ core/db.py + core/models.py
    │
    └─ killed command ─→ core/kill.py ──→ core/db.py + core/models.py

Miner layer (modules/workflow_miner/miner.py)
    │
    ├─ exact filter ──→ core/models.py (DomainCandidate, DomainStatus)
    │
    └─ fuzzy filter ──→ core/llm.py + workflow_miner/models.py (KillFilterResult)
```

The kill operation (`core/kill.py`) is independent of the miner. The miner reads
killed candidates but doesn't perform kills. The CLI performs kills through the
core module.

## Public Interfaces

### `core/kill.py`

```python
def kill_candidate(
    conn: sqlite3.Connection,
    candidate_id: str,
    kill_reason: KillReason,
) -> DomainCandidate: ...

def list_killed(conn: sqlite3.Connection) -> list[DomainCandidate]: ...
```

### `cli/candidates.py`

```python
@click.group()
def candidates(): ...

@candidates.command()
@click.argument("candidate_id")
@click.option("--category", type=click.Choice([...]))
@click.option("--reason", default="")
def kill(candidate_id, category, reason): ...

@candidates.command()
def killed(): ...
```

## Ordering Constraints

1. `core/models.py` changes first — everything depends on the new types
2. `core/kill.py` second — CLI depends on it
3. `workflow_miner/models.py` third — miner fuzzy filter depends on it
4. `workflow_miner/miner.py` fourth — uses new models and kill logic
5. `cli/candidates.py` + `cli/main.py` fifth — uses core/kill
6. Tests last — exercise all the above
