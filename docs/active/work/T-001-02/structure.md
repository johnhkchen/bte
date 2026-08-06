# Structure: T-001-02 operator-capability-profile

## Overview

Three files modified, one file created, one test file created. The change is additive —
no files are deleted, no existing public interfaces are removed.

---

## File Changes

### 1. MODIFY `src/bte/core/config.py`

The primary model change. This file currently defines `OperatorProfile` (6 flat fields),
`BTEConfig`, `load_config()`, and `save_config()`.

**Add `Capability` sub-model** (above `OperatorProfile`):

```
class Capability(BaseModel):
    category: str                              # from CAPABILITY_CATEGORIES
    subcategories: list[str] = []              # free-text specifics
    proficiency: str = "intermediate"          # from PROFICIENCY_LEVELS
```

**Add module-level constants** (above `Capability`):

```
CAPABILITY_CATEGORIES: list[str]   — ["software", "content", "design", ...]
PROFICIENCY_LEVELS: list[str]      — ["beginner", "intermediate", "advanced", "expert"]
DELIVERY_SPEEDS: list[str]         — ["hours", "days", "weeks", "months"]
QUALITY_TIERS: list[str]           — ["mvp", "professional", "premium"]
```

Plain `list[str]` constants, not enums. Forward-compatible with future additions.

**Restructure `OperatorProfile`**:

| Field | Type | Default | Status |
|---|---|---|---|
| `name` | `str` | `""` | unchanged |
| `capabilities` | `list[Capability]` | `[]` | **type change** from `list[str]` |
| `tools` | `list[str]` | `[]` | unchanged |
| `delivery_speed` | `str` | `"days"` | **new** |
| `cost_structure` | `str` | `""` | unchanged |
| `quality_tier` | `str` | `"professional"` | **new** |
| `domain_experience` | `list[str]` | `[]` | **new** |
| `strengths` | `list[str]` | `[]` | unchanged |
| `constraints` | `list[str]` | `[]` | unchanged |

**Add `model_validator(mode="before")`** on `OperatorProfile` to handle migration of
old `list[str]` capabilities to `list[Capability]`. Detects string entries and wraps
them as `Capability(category="other", subcategories=[entry])`.

**No changes** to `BTEConfig`, `load_config()`, or `save_config()`. They already handle
nested Pydantic models correctly via `model_validate` / `model_dump_json`.

### 2. CREATE `src/bte/cli/profile.py`

New module containing the `profile` Click subgroup and its commands. Separated from
`main.py` to keep the CLI organized as it grows.

**Public interface:**

```python
@click.group()
def profile(): ...

@profile.command()
def show(ctx): ...       # pretty-print current operator profile

@profile.command()
def edit(ctx): ...       # interactive re-prompt of all profile fields
```

**Internal helper:**

```python
def prompt_profile(operator: OperatorProfile) -> OperatorProfile:
```

Shared interactive prompting logic used by both `bte init` (in main.py) and
`bte profile edit` (in profile.py). Walks through each field:

1. Name — `click.prompt()`, text input
2. Capabilities — loop: pick category from numbered list → enter subcategories
   (comma-separated) → pick proficiency from numbered list → "Add another? [y/N]"
3. Tools — `click.prompt()`, comma-separated
4. Delivery speed — numbered choice from `DELIVERY_SPEEDS`
5. Quality tier — numbered choice from `QUALITY_TIERS`
6. Domain experience — `click.prompt()`, comma-separated
7. Cost structure — `click.prompt()`, text
8. Strengths — `click.prompt()`, comma-separated
9. Constraints — `click.prompt()`, comma-separated

Current values shown as defaults for all fields. Empty string accepted to skip optional
fields.

**`show` command output format:**

```
Operator Profile: {name}
Capabilities:
  - {category} ({proficiency}): {subcategories joined}
  ...
Tools: {tools joined}
Delivery speed: {delivery_speed}
Quality tier: {quality_tier}
Domain experience: {domain_experience joined}
Cost structure: {cost_structure}
Strengths: {strengths joined}
Constraints: {constraints joined}
```

Fields with empty/default values display `(not set)`.

### 3. MODIFY `src/bte/cli/main.py`

**Add `profile` subgroup** — import and register the `profile` group from `profile.py`:

```python
from bte.cli.profile import profile
cli.add_command(profile)
```

**Modify `init` command** — replace the 3-field inline prompting with a call to
`prompt_profile()` from `profile.py`. The `init` command retains its responsibility
for DB setup messaging, but delegates profile prompting to the shared helper.

The current incorrect status message (`"Config saved to {db_path}"`) gets fixed to
show the config path instead.

### 4. CREATE `tests/test_config.py`

New test file for `OperatorProfile`, `Capability`, config persistence, and CLI commands.

**Test classes and scope:**

```
class TestCapability:
    test_defaults              — category required, proficiency defaults to "intermediate"
    test_custom_values         — all fields populated

class TestOperatorProfile:
    test_defaults              — all fields have expected defaults
    test_full_profile          — all fields populated, round-trips through JSON
    test_migration_from_str    — old list[str] capabilities → list[Capability]
    test_migration_mixed       — already-migrated data unchanged
    test_new_fields_defaults   — missing delivery_speed/quality_tier in JSON → defaults

class TestConfigPersistence:
    test_save_load_roundtrip   — save_config() then load_config() preserves all fields
    test_load_missing_file     — returns BTEConfig defaults
    test_load_old_format       — old config with list[str] capabilities loads correctly

class TestProfileCLI:
    test_profile_show          — CliRunner invokes `bte profile show`, checks output
    test_profile_show_empty    — shows "(not set)" for unconfigured fields
    test_init_prompts          — CliRunner invokes `bte init` with input, checks saved config
    test_profile_edit          — CliRunner invokes `bte profile edit`, checks updated config
```

Config persistence tests use `tmp_path` to write config files to a temp directory.
CLI tests use Click's `CliRunner` with `input=` to simulate user interaction, and
`monkeypatch` to redirect `CONFIG_PATH` / `BTE_HOME` to temp directories.

---

## Module Boundaries

```
config.py  ──exports──>  Capability, OperatorProfile, BTEConfig,
                         CAPABILITY_CATEGORIES, PROFICIENCY_LEVELS,
                         DELIVERY_SPEEDS, QUALITY_TIERS,
                         load_config, save_config

profile.py ──imports──>  config.py (OperatorProfile, Capability, constants,
                         load_config, save_config)
           ──exports──>  profile (Click group), prompt_profile (helper)

main.py    ──imports──>  profile.py (profile group, prompt_profile)
           ──imports──>  config.py (load_config, save_config, BTEConfig)
```

No other modules depend on `OperatorProfile` yet (module stubs are all empty), so the
type change on `capabilities` has no downstream impact beyond config persistence.

---

## What Is NOT Changed

- `src/bte/core/models.py` — domain data contracts untouched
- `src/bte/core/db.py` — profile lives in config, not the DB
- `src/bte/core/llm.py` — no LLM calls in this ticket
- `src/bte/modules/*` — all stubs, no consumers yet
- `pyproject.toml` — no new dependencies needed (Click, Pydantic already present)

---

## Ordering Constraints

1. `config.py` model changes must land first — `profile.py` and test file import from it.
2. `profile.py` must exist before `main.py` is modified — `main.py` imports from it.
3. Tests can be written alongside or after the source changes.

No circular dependencies. The dependency graph is a clean DAG:
`config.py` → `profile.py` → `main.py`.
