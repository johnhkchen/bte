# Design: T-001-02 operator-capability-profile

## Problem

The current `OperatorProfile` has 6 flat fields (3 unused by CLI). The Workflow Miner
needs structured capability data to compute meaningful `capability_match` scores. The
ticket asks for structured categories while keeping setup under 30 minutes.

---

## Options Considered

### Option A: Fully Structured Enums

Replace free-text fields with constrained enum categories for every dimension —
`ProductionType(Enum)`, `DeliverySpeed(Enum)`, `QualityTier(Enum)`, etc. Multi-select
from predefined lists.

**Pros:** Programmatic filtering is trivial. No ambiguity. Easy to compare profiles.
**Cons:** Rigid. New categories require code changes. Doesn't capture nuance. A video
editor and a web developer both select "software" but produce very different things.
The LLM reasoning benefits from richer text than enum labels provide. Setup becomes
a long checklist.

**Rejected** — too rigid for the LLM-native scoring approach. The Workflow Miner uses
LLM reasoning over the profile, not programmatic enum comparison. Forcing enums loses
the nuance the LLM can work with.

### Option B: Free-Text Only (Status Quo+)

Keep everything as free-text lists. Just add more prompts for the missing fields
(cost_structure, strengths, constraints). Maybe add a few new free-text fields.

**Pros:** Simple. Fast setup. LLM can reason over natural language well.
**Cons:** No structure for programmatic filtering. "Can build a web app in 2 days"
and "can write blog posts" are indistinguishable to non-LLM code. Doesn't address
the ticket's core ask for structured categories.

**Rejected** — doesn't meet the acceptance criteria. The ticket explicitly asks for
structured capability categories.

### Option C: Structured Categories + Free-Text Enrichment (Chosen)

Add structured sub-models for key dimensions, each combining a constrained category
with free-text detail. The category gives structure; the detail gives the LLM context.

Example shape:
```python
class Capability(BaseModel):
    category: str          # from a known set: "software", "content", "design", etc.
    subcategories: list[str]  # free-text specifics: "web apps", "APIs", "CLI tools"
    proficiency: str       # "beginner", "intermediate", "advanced", "expert"

class OperatorProfile(BaseModel):
    name: str
    capabilities: list[Capability]
    tools: list[str]
    delivery_speed: str       # "hours", "days", "weeks"
    cost_structure: str       # free-text: "solo, low overhead, time is main cost"
    quality_tier: str         # "mvp", "professional", "premium"
    domain_experience: list[str]  # industries/domains worked in
    strengths: list[str]
    constraints: list[str]
```

**Pros:** Structured enough for filtering (category, proficiency, delivery_speed,
quality_tier are all from known small sets). Rich enough for LLM reasoning
(subcategories, free-text fields provide nuance). Additive change — new fields all
have defaults, so existing configs survive. Setup stays reasonable — the structured
fields are quick selects, not open-ended.

**Cons:** Slightly more complex model. The `Capability` sub-model is a new pattern
in config (though nested Pydantic models are used throughout `models.py`).

---

## Chosen Approach: Option C

### Model Design

#### `Capability` Sub-Model

```python
CAPABILITY_CATEGORIES = [
    "software", "content", "design", "data_analysis",
    "video", "audio", "consulting", "physical_goods", "other",
]

PROFICIENCY_LEVELS = ["beginner", "intermediate", "advanced", "expert"]

class Capability(BaseModel):
    category: str                    # from CAPABILITY_CATEGORIES
    subcategories: list[str] = Field(default_factory=list)
    proficiency: str = "intermediate"  # from PROFICIENCY_LEVELS
```

Not using `Enum` for `category` or `proficiency` — using plain `str` with known
constants. Reason: Pydantic enums serialize to their value but are strict on
deserialization. If we add a new category later, old configs with unknown values
would fail validation. Plain strings with a reference list are forward-compatible.
Validation can use `field_validator` to warn (not reject) on unknown values.

#### Extended `OperatorProfile`

```python
DELIVERY_SPEEDS = ["hours", "days", "weeks", "months"]
QUALITY_TIERS = ["mvp", "professional", "premium"]

class OperatorProfile(BaseModel):
    name: str = ""
    capabilities: list[Capability] = Field(default_factory=list)
    tools: list[str] = Field(default_factory=list)
    delivery_speed: str = "days"
    cost_structure: str = ""
    quality_tier: str = "professional"
    domain_experience: list[str] = Field(default_factory=list)
    strengths: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)
```

Changes from current model:
- `capabilities` changes from `list[str]` to `list[Capability]` — **breaking for
  existing configs**. Mitigation: add a `model_validator` on `OperatorProfile` that
  detects the old `list[str]` format and migrates it to `list[Capability]` with
  `category="other"`. This handles the no-migration-system constraint.
- `delivery_speed`, `quality_tier`, `domain_experience` are new fields with defaults.
  Additive — safe for existing configs.
- `strengths`, `constraints` retain their type. Already existed, just never prompted.

### Migration Strategy

A `model_validator(mode="before")` on `OperatorProfile`:
```python
@model_validator(mode="before")
@classmethod
def migrate_capabilities(cls, data):
    if isinstance(data, dict) and "capabilities" in data:
        caps = data["capabilities"]
        if caps and isinstance(caps[0], str):
            data["capabilities"] = [
                {"category": "other", "subcategories": [c]} for c in caps
            ]
    return data
```

This handles existing `~/.bte/config.json` files transparently. First time the user
runs `bte profile show` or `bte init`, the old list is migrated. Next `save_config()`
persists the new format.

### CLI Design

#### `bte init` — Extended Setup

Keep as a single command. Walk through the profile section-by-section:

1. **Name** — text prompt (existing)
2. **Capabilities** — loop: pick category from list → enter subcategories → pick
   proficiency → "add another?" Starts with one, allows adding more.
3. **Tools** — comma-separated text (existing)
4. **Delivery speed** — pick from list
5. **Quality tier** — pick from list
6. **Domain experience** — comma-separated text
7. **Cost structure** — text prompt
8. **Strengths** — comma-separated text
9. **Constraints** — comma-separated text

Estimated time: 3–5 minutes. The structured selects (delivery speed, quality tier,
proficiency) are fast single-choice. The free-text fields are optional with empty
defaults.

#### `bte profile show`

New command under a `profile` subgroup. Pretty-prints the current profile. Shows
"(not configured)" for empty fields. Format:

```
Operator Profile: Alice
Capabilities:
  - software (expert): web apps, APIs, CLI tools
  - content (advanced): technical writing, documentation
Tools: Python, TypeScript, PostgreSQL, Docker
Delivery speed: days
Quality tier: professional
Domain experience: SaaS, developer tools
Cost structure: solo operator, low overhead
Strengths: fast prototyping, API design
Constraints: no mobile dev, no design work
```

#### `bte profile edit`

Interactive — re-prompts each section with current values as defaults. Same flow as
`init` but pre-populated. For capabilities, shows existing list and allows
add/remove/modify.

Implementation note: `bte init` and `bte profile edit` share the same prompting logic.
Extract the interactive profile setup into a helper function that both commands call.
`init` also handles DB setup; `profile edit` is profile-only.

### Testing Strategy

1. **Model tests** — `Capability` and `OperatorProfile` validation, defaults,
   serialization round-trip.
2. **Migration test** — old-format `list[str]` capabilities correctly migrated to
   `list[Capability]`.
3. **Config persistence** — `save_config()` → `load_config()` round-trip with new
   fields.
4. **CLI tests** — use Click's `CliRunner` to test `init`, `profile show`, and
   `profile edit` with simulated input.

---

## Risks and Mitigations

| Risk | Mitigation |
|---|---|
| Old configs break on `capabilities` type change | `model_validator` auto-migrates `list[str]` to `list[Capability]` |
| Setup takes too long | Structured fields are quick selects; free-text fields accept empty defaults |
| Categories too rigid for future needs | Plain strings, not enums; unknown values accepted with warning |
| `bte profile edit` for capabilities is awkward in terminal | Keep it simple: show numbered list, allow add/remove by number |

## Decisions Log

1. **Strings over enums for categories** — forward-compatibility wins over strict validation.
2. **`model_validator` for migration** — no migration system exists; in-model migration is the simplest additive approach.
3. **Profile subgroup in CLI** — `bte profile show` / `bte profile edit` reads better than `bte show-profile`. The subgroup pattern is standard Click.
4. **Shared prompting helper** — `init` and `profile edit` reuse the same interactive flow to avoid duplication.
