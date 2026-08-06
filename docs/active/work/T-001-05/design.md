# Design: T-001-05 Kill List and Domain Learning

## Decision 1: Structured Kill Reason Representation

### Options

**A. Replace `kill_reason: str | None` with `kill_reason: KillReason | None`**
New Pydantic model with `category` (enum) and `detail` (freetext). Add a `model_validator`
on `DomainCandidate` to migrate plain strings from existing DB rows into `KillReason(category="other", detail=<old string>)`.

**B. Add a separate `kill_category` field alongside existing `kill_reason`**
Keep `kill_reason` as freetext detail, add `kill_category: KillCategory | None = None`.
No migration needed — old data just has `kill_category=None`.

**C. Encode as JSON string in existing `kill_reason` field**
Store `{"category": "...", "detail": "..."}` as a string. Avoid model changes.

### Decision: Option A

Option B splits related data across two fields — every kill operation needs to set both,
and they can get out of sync. Option C is a hack. Option A is the clean Pydantic approach
that matches the codebase pattern. The migration validator is a one-liner and handles
backwards compat for any existing DB data.

The `KillReason` model:
```python
class KillCategory(str, Enum):
    NO_CAPABILITY_MATCH = "no capability match"
    MARKET_TOO_SMALL = "market too small"
    TOO_COMPETITIVE = "too competitive"
    NO_WILLINGNESS_TO_PAY = "no willingness to pay"
    OTHER = "other"

class KillReason(BaseModel):
    category: KillCategory
    detail: str = ""
```

The migration validator on `DomainCandidate`:
```python
@model_validator(mode="before")
def migrate_kill_reason(cls, data):
    if isinstance(data, dict) and isinstance(data.get("kill_reason"), str):
        data["kill_reason"] = {"category": "other", "detail": data["kill_reason"]}
    return data
```

This follows the same pattern as `OperatorProfile.migrate_capabilities` in `config.py:56-65`.

## Decision 2: Fuzzy Kill List Matching

### Options

**A. One LLM call per candidate**
For each new candidate, call the LLM with the candidate + full kill list and ask
"does this match any killed domain?" Returns yes/no + which killed domain matched.

**B. Single batched LLM call — all candidates vs. all killed domains**
One prompt with the full kill list and all new candidates. LLM returns which candidates
to suppress. Single call regardless of candidate count.

**C. Embedding similarity (no LLM)**
Generate embeddings for kill list entries and new candidates, use cosine similarity
with a threshold. Cheaper per comparison but requires an embedding model and threshold
tuning.

### Decision: Option B

Option A is N LLM calls per miner run where N = number of new candidates. Expensive
and slow. Option C introduces a new dependency (embedding model) and requires threshold
tuning that's hard to get right — "wedding photography editing" vs "event photography
post-processing" is a semantic judgment, not a vector distance.

Option B is one LLM call per miner run. The kill list is expected to be small (tens of
entries). The candidate list from Phase 2 is 5-20 items. Both fit comfortably in a
single prompt. The LLM is already making semantic judgments in Phase 2 (deduplication),
so this is a natural extension.

Implementation: a new function `filter_killed` in `workflow_miner/miner.py` that takes
the scored candidates and the killed DomainCandidate list, formats a prompt, and calls
`llm.extract()` with a result model that returns the indices of candidates to keep.

When the kill list is empty, skip the LLM call entirely and return all candidates
(preserving the current fast path for fresh systems).

The exact matching stays as a fast pre-filter before the LLM call. If a candidate
matches a killed domain exactly, it's filtered without burning an LLM call.

### Fallback

If the kill list is empty, skip fuzzy matching entirely. If the LLM call fails,
fall back to exact matching only and log a warning.

## Decision 3: Where the Kill Operation Lives

### Options

**A. Standalone functions in a new `core/kill.py` module**
Pure functions: `kill_candidate(conn, candidate_id, reason)`, `list_killed(conn)`.
CLI and future Portfolio Manager both call these.

**B. Methods on WorkflowMiner**
Add `kill()` to the miner class since it already has the DB connection and kill list logic.

**C. Functions directly in the CLI module**
Inline the logic in the Click command handlers.

### Decision: Option A

The kill operation is a core domain action, not specific to the miner or the CLI.
The Portfolio Manager will also need to kill candidates later. Functions in a core
module (not a class — there's no internal state) follow the project convention:
"functions for stateless, classes when significant internal state."

`core/kill.py` will contain:
- `kill_candidate(conn, candidate_id, kill_reason)` — load, validate, transition, store
- `list_killed(conn)` — return all killed DomainCandidates

The miner's `_get_kill_list` stays where it is (it's miner-internal concern for filtering),
but the actual kill action is centralized.

## Decision 4: CLI Command Design

### Options

**A. `bte candidates kill <id> --category "..." --reason "..."`**
Separate flags for category and freetext.

**B. `bte candidates kill <id> --reason "category: detail"`**
Single flag, parsed format.

**C. `bte candidates kill <id>` with interactive category selection + reason prompt**
Interactive prompts for both fields, with `--category` and `--reason` flags for
non-interactive use.

### Decision: Option C (interactive default, flags for scripting)

The kill decision is important enough to warrant a deliberate UX. Interactive mode
presents the category choices (numbered list, same pattern as `profile edit`) and
prompts for detail. The `--category` and `--reason` flags allow non-interactive use
for scripting and testing.

```
$ bte candidates kill abc123

Kill reason category:
  1. no capability match
  2. market too small
  3. too competitive
  4. no willingness to pay
  5. other
Choose number: 2

Additional detail (optional): TAM under $100k based on research
Killed candidate abc123: market too small — TAM under $100k based on research
```

With flags: `bte candidates kill abc123 --category "market too small" --reason "TAM under $100k"`

The `bte candidates killed` command is a simple table listing killed candidates
with their kill reasons.

## Decision 5: Fuzzy Match Result Model

The LLM returns structured output indicating which candidates should be suppressed.
Rather than returning indices (brittle), return a list of objects identifying each
candidate and whether it matches a killed domain:

```python
class KillMatchResult(BaseModel):
    candidate_workflow: str
    is_similar: bool
    matched_killed_workflow: str = ""
    reasoning: str = ""

class KillFilterResult(BaseModel):
    matches: list[KillMatchResult]
```

This gives us an audit trail of why the LLM suppressed (or didn't suppress) each
candidate, which is useful for debugging and trust-building.

## Decision 6: Scope Boundaries

**In scope (this ticket):**
- `KillReason` model + `KillCategory` enum in `core/models.py`
- Migration validator on `DomainCandidate` for backwards compat
- `kill_candidate()` and `list_killed()` in new `core/kill.py`
- `bte candidates kill` and `bte candidates killed` CLI commands
- LLM-assisted fuzzy matching in the miner's kill filter
- Unit tests for kill operations, fuzzy matching, and CLI

**Out of scope:**
- `bte candidates list` (not in the ticket ACs)
- Portfolio Manager kill integration
- Cross-kill pattern extraction (Sub-Project 5)
- Kill undo/restore functionality

## Rejected Approaches

- **Embedding-based fuzzy matching**: requires new infrastructure (embedding model,
  vector storage, threshold tuning). The LLM batched approach is simpler and uses
  existing infrastructure.
- **Separate kill list table in SQLite**: would require schema migration, JOIN queries,
  and breaks the current "one table per model type" pattern. Killed candidates already
  live naturally in `domain_candidates` with `status=killed`.
- **Kill as a soft-delete**: the spec treats kills as data, not deletions. Killed
  candidates should remain queryable and their reasons accessible. The current model
  already handles this correctly.
