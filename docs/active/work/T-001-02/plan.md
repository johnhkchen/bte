# Plan: T-001-02 operator-capability-profile

## Implementation Steps

Steps are ordered by dependency. Each step is independently committable and verifiable.

---

### Step 1: Extend the model in `config.py`

**Files:** `src/bte/core/config.py`

Changes:
1. Add imports: `model_validator` from pydantic.
2. Add module-level constants: `CAPABILITY_CATEGORIES`, `PROFICIENCY_LEVELS`,
   `DELIVERY_SPEEDS`, `QUALITY_TIERS`.
3. Add `Capability` sub-model above `OperatorProfile` with fields `category`,
   `subcategories`, `proficiency`.
4. Restructure `OperatorProfile`:
   - Change `capabilities` type from `list[str]` to `list[Capability]`.
   - Add `delivery_speed: str = "days"`.
   - Add `quality_tier: str = "professional"`.
   - Add `domain_experience: list[str]` with default factory.
   - Keep `tools`, `cost_structure`, `strengths`, `constraints` unchanged.
5. Add `model_validator(mode="before")` on `OperatorProfile` to migrate old
   `list[str]` capabilities to `list[Capability]`.

**Verify:** `uv run python -c "from bte.core.config import OperatorProfile, Capability; print('OK')"` — imports cleanly.

---

### Step 2: Create `profile.py` with CLI commands and shared prompt helper

**Files:** `src/bte/cli/profile.py` (new)

1. Create `prompt_profile(operator: OperatorProfile) -> OperatorProfile` helper:
   - Name: `click.prompt()` with current value as default.
   - Capabilities: loop — numbered category menu, subcategories (comma-sep),
     numbered proficiency menu, "Add another?" loop. Show existing capabilities
     as numbered list first, allow clearing or keeping.
   - Tools: comma-separated prompt.
   - Delivery speed: numbered choice from `DELIVERY_SPEEDS`.
   - Quality tier: numbered choice from `QUALITY_TIERS`.
   - Domain experience: comma-separated prompt.
   - Cost structure: text prompt.
   - Strengths: comma-separated prompt.
   - Constraints: comma-separated prompt.
   - All fields show current values as defaults. Empty input on optional fields
     accepted (keeps current or sets empty).

2. Create `profile` Click group with `@click.pass_context`.

3. `profile show` command:
   - Load config from context.
   - Pretty-print each field per the format defined in structure.md.
   - Show `(not set)` for empty fields, `(none)` for empty lists.

4. `profile edit` command:
   - Load config from context.
   - Call `prompt_profile()` with current operator.
   - Save config.
   - Echo confirmation.

**Verify:** `uv run python -c "from bte.cli.profile import profile, prompt_profile; print('OK')"`.

---

### Step 3: Wire profile group into `main.py` and refactor `init`

**Files:** `src/bte/cli/main.py`

1. Import `profile` group and `prompt_profile` from `bte.cli.profile`.
2. Register: `cli.add_command(profile)`.
3. Replace inline 3-field prompting in `init` with call to `prompt_profile()`.
4. Fix the status message: change `config.db_path` to the actual config path
   (`CONFIG_PATH` imported from config module).

**Verify:** `uv run bte --help` — shows `profile` subcommand. `uv run bte profile --help` — shows `show` and `edit`.

---

### Step 4: Write tests

**Files:** `tests/test_config.py` (new)

**Test classes:**

`TestCapability`:
- `test_defaults` — category required, proficiency defaults to "intermediate",
  subcategories defaults to empty list.
- `test_custom_values` — all three fields populated, serialization round-trip.

`TestOperatorProfile`:
- `test_defaults` — all fields have correct defaults.
- `test_full_profile` — all fields populated, JSON round-trip preserves values.
- `test_migration_from_str_list` — old `{"capabilities": ["web dev", "writing"]}`
  format migrates to `list[Capability]` with `category="other"`.
- `test_migration_already_migrated` — `list[dict]` capabilities pass through unchanged.
- `test_new_fields_have_defaults` — JSON missing `delivery_speed`, `quality_tier`,
  `domain_experience` loads with correct defaults.

`TestConfigPersistence`:
- `test_save_load_roundtrip` — `save_config()` then `load_config()` preserves all
  fields including nested `Capability`. Uses `tmp_path` + monkeypatch of `CONFIG_PATH`.
- `test_load_missing_file` — returns `BTEConfig` with defaults.
- `test_load_old_format` — old config JSON with `list[str]` capabilities loads and
  migrates correctly.

`TestProfileCLI`:
- `test_profile_show` — `CliRunner.invoke(cli, ["profile", "show"])` with a
  pre-saved config, check output contains expected fields.
- `test_profile_show_empty` — empty profile shows `(not set)` markers.
- `test_init_full_flow` — `CliRunner.invoke(cli, ["init"], input=...)` with
  simulated input for all prompts, verify saved config has correct values.
- `test_profile_edit` — `CliRunner.invoke(cli, ["profile", "edit"], input=...)`
  with simulated input, verify updated config.

CLI tests use `monkeypatch` to redirect `CONFIG_PATH` and `BTE_HOME` to `tmp_path`,
and a temporary SQLite DB (`:memory:` or `tmp_path`-based) for the CLI context.

**Verify:** `uv run pytest tests/test_config.py -v` — all tests pass.

---

### Step 5: Lint check and final verification

1. `uv run ruff check src/ tests/` — no lint errors.
2. `uv run pytest` — full test suite passes.
3. Manual smoke: review that `uv run bte profile show` and `uv run bte --help`
   output look correct.

---

## Testing Strategy Summary

| Layer | What | How |
|---|---|---|
| Model validation | `Capability`, `OperatorProfile` defaults, constraints, migration | Direct construction + JSON round-trip |
| Config persistence | `save_config` / `load_config` round-trip, old-format loading | `tmp_path` with monkeypatched paths |
| CLI | `init`, `profile show`, `profile edit` | Click `CliRunner` with `input=` for interactive simulation |

No integration tests needed — no DB involvement, no external services.
No LLM calls — profile is pure data, scoring is a different ticket.

---

## Commit Plan

1. **Step 1** — `config.py` model changes → commit
2. **Steps 2–3** — `profile.py` + `main.py` wiring → commit together (profile.py alone isn't reachable)
3. **Step 4** — tests → commit
4. **Step 5** — lint fixes if any → commit (or amend step 4)

Four commits expected. Each passes `ruff check` and doesn't break imports.
