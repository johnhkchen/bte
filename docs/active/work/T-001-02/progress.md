# Progress: T-001-02 operator-capability-profile

## Completed

### Step 1: Extended model in `config.py`
- Added `Capability` sub-model with `category`, `subcategories`, `proficiency`
- Added constants: `CAPABILITY_CATEGORIES`, `PROFICIENCY_LEVELS`, `DELIVERY_SPEEDS`, `QUALITY_TIERS`
- Restructured `OperatorProfile`: `capabilities` → `list[Capability]`, added `delivery_speed`, `quality_tier`, `domain_experience`
- Added `model_validator(mode="before")` for migrating old `list[str]` capabilities

### Step 2: Created `profile.py`
- `prompt_profile()` shared helper with full interactive flow
- `_choose_from_list()`, `_prompt_csv()`, `_prompt_capability()` helpers
- `profile show` command with pretty-printed output
- `profile edit` command delegating to `prompt_profile()`

### Step 3: Wired into `main.py`
- Registered `profile` subgroup via `cli.add_command(profile)`
- Replaced inline 3-field prompting in `init` with `prompt_profile()` call
- Fixed status message to show `CONFIG_PATH` instead of `db_path`

### Step 4: Tests
- 16 tests in `tests/test_config.py`
- TestCapability (3): defaults, custom values, JSON round-trip
- TestOperatorProfile (5): defaults, full round-trip, migration from str list, already migrated, new field defaults
- TestConfigPersistence (3): save/load round-trip, missing file, old format migration
- TestProfileCLI (4): show empty, show populated, init full flow, profile edit

### Step 5: Verification
- `ruff check` clean on all changed files
- 61/61 tests pass (16 new + 45 existing)

## Deviations from Plan

None. Implementation followed the plan exactly.

## Files Changed

- `src/bte/core/config.py` — modified (model extension + migration validator)
- `src/bte/cli/profile.py` — created (profile CLI + prompt helper)
- `src/bte/cli/main.py` — modified (profile wiring + init refactor)
- `tests/test_config.py` — created (16 tests)
