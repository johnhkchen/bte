# T-002-05 Design: Signal Infrastructure CLI

## Decision 1: Command Group Structure

### Options

**A) Four groups: `experiments`, `signals`, `score`, `review`**
- `bte experiments create|list|show`
- `bte signals record|list`
- `bte score [experiment-id] [--all]`
- `bte review [history]`

**B) Two groups + two commands: `experiments`, `signals` as groups; `score`, `review` as standalone**
- Same as A but `score` and `review` are standalone commands with subcommand-like args.

**C) Single `experiments` supergroup with nested subcommands**
- `bte experiments signals list` etc. Deeply nested, poor UX.

### Decision: Option A — four separate groups

Rationale: Matches the ticket's acceptance criteria structure exactly. Each group maps
to one CLI file. `score` is a group because it has two modes (single + `--all`) but
they're different enough to warrant a group vs a single command with flags.

Actually, reconsidering `score`: the ticket says `bte score <experiment-id>` and
`bte score --all`. These are mutually exclusive modes of the same action. A single
command with an optional argument + `--all` flag is cleaner than a group.

**Revised decision:** `experiments` and `signals` are Click groups. `score` is a standalone
command. `review` is a Click group (has `review` default action + `review history`).

Wait — Click groups require a subcommand. For `bte review` to work as both a group and a
default action, we use `@review.command("run")` or `invoke_without_command=True`.

Looking at the ticket: `bte review` (run review) and `bte review history` (show history).
Use `@click.group(invoke_without_command=True)` — when no subcommand, run the review.
This is the cleanest mapping to the ticket's CLI surface.

**Final structure:**
- `experiments` group → `create`, `list`, `show`
- `signals` group → `record`, `list`
- `score` standalone command → optional arg + `--all` flag
- `review` group (invoke_without_command) → default runs review, `history` subcommand

## Decision 2: Singular vs Plural in Group Names

The ticket uses `bte experiment create` (singular) and `bte experiments list` (plural).
Existing codebase uses plural (`candidates`, `pain-points`). Consistency wins.

**Decision:** Use plural for all groups: `experiments`, `signals`. The `create` subcommand
lives under the plural group (`bte experiments create`). This deviates slightly from the
ticket wording but matches codebase convention and is more consistent.

## Decision 3: Interactive Kill Criteria Setup

For `experiments create`, need to collect 1+ kill criteria interactively.

**Pattern:** Follow `_prompt_capabilities()` from `profile.py` — loop with "add another?"
confirmation. Each criterion prompts for:
1. Description (free text)
2. Metric (choose from SignalType enum values)
3. Threshold (float prompt)
4. Timeframe in days (int prompt)

Show summary after creation.

## Decision 4: Signal Recording Value Entry

For `signals record`, the `value` field is `dict[str, Any]`. The ticket says
"interactive value entry (what happened? numeric value if applicable)".

**Decision:** Prompt for:
1. Description of what happened (free text) → `value["description"]`
2. Numeric value if applicable (optional float) → `value["numeric"]` if provided

This keeps it simple. The `--evidence` option maps to `raw_evidence`.

## Decision 5: Review Interactive Loop

For `bte review`:
1. Call `generate_review(conn, config.max_concurrent_experiments)`
2. Display the LLM-generated briefing
3. Display portfolio health summary
4. For each recommendation:
   - Show experiment summary, recommendation, evidence
   - Prompt: "Accept recommendation? [Y/n]"
   - If no: prompt for alternative action (choose from RecommendationType) and reason
   - Record decision via `record_decision()`
5. Show resource allocation table

## Decision 6: Score Command Design

`bte score` needs to work as:
- `bte score EXP-001` — score single experiment
- `bte score --all` — score all active

**Decision:** Single command with optional argument and `--all` flag. If both provided, error.
If neither provided, error with helpful message.

## Decision 7: Testing Strategy

- Test each CLI file separately: `test_cli_experiments.py`, `test_cli_signals.py`,
  `test_cli_score.py`, `test_cli_review.py`
- Use existing `_make_conn()` / `_invoke()` helper pattern
- For `bte review`, mock `generate_review()` to avoid LLM calls
- For interactive commands, use `CliRunner(input=...)` to simulate stdin
- Test error paths (missing experiment, missing pain point, etc.)

## Rejected Alternatives

**Nested command groups** (e.g., `bte experiments signals list`): Too deep, poor UX.

**Everything as flags on a single command**: Violates CLI conventions, confusing.

**Separate `score-one` and `score-all` commands**: Over-engineering. A single command
with an optional arg handles both modes cleanly.

**Review as standalone command with `--history` flag**: Less extensible if we add
more review subcommands later. Group with `invoke_without_command` is idiomatic Click.
