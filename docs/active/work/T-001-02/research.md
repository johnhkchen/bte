# Research: T-001-02 operator-capability-profile

## Purpose

Map the codebase relevant to extending the operator capability profile — the model,
config persistence, CLI commands, and downstream consumers.

---

## 1. Current OperatorProfile Model

**File:** `src/bte/core/config.py:17-25`

```python
class OperatorProfile(BaseModel):
    name: str = ""
    capabilities: list[str] = Field(default_factory=list)
    tools: list[str] = Field(default_factory=list)
    cost_structure: str = ""
    strengths: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)
```

Six flat fields. `capabilities` and `tools` are untyped string lists — no categories,
no structure beyond free-text entries. `cost_structure` is a single free-text string.
`strengths` and `constraints` exist but are never populated by `bte init`.

The model lives in `config.py`, not `models.py`. This is intentional — config models
are separate from the domain data contracts in `models.py`.

## 2. Config Persistence

**File:** `src/bte/core/config.py:28-48`

`BTEConfig` wraps `OperatorProfile` at `config.operator`. Persisted to `~/.bte/config.json`
via `save_config()` using Pydantic's `model_dump_json(indent=2)`. Loaded via `load_config()`
using `model_validate()`. No migration logic — the file is read as-is. Adding new fields
with defaults is safe (Pydantic fills missing keys). Removing or renaming fields would
break existing configs.

`BTEConfig` also holds `db_path`, `default_model`, and `max_concurrent_experiments`.

## 3. Current CLI

**File:** `src/bte/cli/main.py`

### `bte init` (line 60-81)

Interactive setup. Prompts for three fields only:
- `name` — text prompt
- `capabilities` — comma-separated text, split into list
- `tools` — comma-separated text, split into list

Does NOT prompt for `cost_structure`, `strengths`, or `constraints` — those fields exist
on the model but are unreachable via the CLI.

Saves to config at the end. Shows "Config saved to {db_path}" (note: this message
incorrectly shows the DB path rather than the config path).

### `bte status` (line 32-57)

Displays `config.operator.name` and DB table counts. Only uses the name field.

### Missing commands

No `bte profile show` or `bte profile edit` commands exist. The `cli` group has no
subgroups — all commands are top-level.

## 4. Downstream Consumer: DomainCandidate.capability_match

**File:** `src/bte/core/models.py:113-126`

```python
class DomainCandidate(BaseModel):
    ...
    capability_match: Score  # Score = {value: float 0-1, reasoning: str}
    ...
```

The Workflow Miner (Module 1A) will use the operator profile to compute `capability_match`
for each domain candidate. This is the primary consumer. The score needs enough structured
information to assess whether the operator can serve a given domain's needs.

## 5. Specification Requirements

**Spec section 4.1 (Module 1A: Workflow Miner)**

The spec defines the operator profile input as:
> "What can this person/team actually produce? Software, video, design, data analysis,
> content, physical goods? What tools do they have? What's their cost structure?"

Scoring criteria include:
> "capability match (how well does the operator's stack serve this?)"

Design principle:
> "Capability-anchored. Every candidate must map to something the operator can actually
> deliver. A brilliant opportunity that requires capabilities the operator doesn't have
> is not a candidate."

**Open Question #2 (spec section 11):**
> "What's the right granularity for the operator capability profile? Too coarse and
> everything matches. Too fine and nothing matches."

## 6. Module Stubs

All modules under `src/bte/modules/` are empty `__init__.py` stubs. No module code
references `OperatorProfile` yet. The Workflow Miner is the first module that will need
the structured profile (it depends on S-001 tickets completing first).

## 7. Test Coverage

**Directory:** `tests/`

Only an empty `__init__.py` exists. No tests for `OperatorProfile`, `BTEConfig`,
`load_config`, `save_config`, or any CLI commands.

## 8. Click Patterns in Use

- Top-level `@click.group()` with `@click.pass_context`
- Context object is a dict: `ctx.obj["config"]`, `ctx.obj["conn"]`
- `click.prompt()` for interactive input
- No subgroups (e.g., `bte profile show` would require adding a `profile` group)
- Entry point: `pyproject.toml` → `bte = "bte.cli.main:cli"`

## 9. Pydantic Patterns in Use

- All models use `BaseModel` with `Field(default_factory=...)` for mutable defaults
- `model_dump_json()` / `model_validate()` for serialization
- Enums via `str, Enum` for constrained string values
- `Score` model (`value: float [0,1], reasoning: str`) used for fuzzy assessments
- Nested models used freely (e.g., `DomainCandidate` contains `Score`, `Estimate`, etc.)

## 10. Key Boundaries and Constraints

1. **Config vs. DB separation.** Profile lives in config (`~/.bte/config.json`), not the
   SQLite DB. This is the right place — it's operator identity, not domain data.

2. **No migration system.** Adding fields with defaults is safe. Renaming or removing
   fields is a breaking change. The extension must be additive.

3. **Free-text vs. structured.** Current `capabilities` is `list[str]` — e.g.,
   `["web development", "data analysis"]`. The ticket asks for structured categories
   (production type, delivery speed, quality tier, domain experience). This is a shift
   from free-text to categorical/structured data.

4. **Interactive setup UX.** Click's `prompt()` is line-by-line. For structured categories
   with multiple dimensions, the prompting flow needs careful design to avoid being tedious.
   The ticket explicitly says setup shouldn't take 30 minutes.

5. **Profile must be LLM-consumable.** The Workflow Miner will feed the profile to an LLM
   for scoring. Both structured fields and free-text are useful — structured for
   programmatic filtering, free-text for LLM reasoning context.

6. **Single operator assumption.** The current model assumes one operator per installation.
   The config structure supports this (one `OperatorProfile` in `BTEConfig`).

---

## Summary of What Exists vs. What's Needed

| Aspect | Current State | Ticket Requirement |
|---|---|---|
| Model | 6 flat fields, 3 unused | Structured categories: production type, delivery speed, quality tier, domain experience |
| `bte init` | 3 prompts (name, caps, tools) | Walk through full profile setup |
| `bte profile show` | Does not exist | Display current profile |
| `bte profile edit` | Does not exist | Update individual fields |
| Config persistence | Works, additive-safe | No changes needed |
| `load_config().operator` | Works | No changes needed to access pattern |
| Tests | None | Unit tests for validation and persistence |
