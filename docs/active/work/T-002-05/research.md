# T-002-05 Research: Signal Infrastructure CLI

## Dependencies (both done)

**T-002-03** built the signal evaluator internals: scoring, thresholds, assessments.
**T-002-04** built the portfolio manager: recommendations, analysis, review orchestration.

Both modules have full APIs and test coverage. This ticket surfaces them via CLI.

## Existing CLI Architecture

Entry point: `src/bte/cli/main.py` — root `@click.group()` with `--db` option.
Context carries `ctx.obj["conn"]` (sqlite3.Connection) and `ctx.obj["config"]` (BTEConfig).

Existing command groups: `candidates`, `pain-points`, `profile`, plus standalone `mine`/`discover`.
Each group lives in its own file under `src/bte/cli/`, registered in `main.py` via `cli.add_command()`.

### Conventions observed

- `--format` uses param name `fmt` to avoid shadowing builtin; choices `["table", "json"]`, default `"table"`
- Errors: `click.echo("Error: ...", err=True)` + `ctx.exit(1)` + `return`
- Interactive input: `click.prompt()` for text, numbered-list pickers (see `candidates.py` kill category, `profile.py` capabilities)
- Tables: `format_table(headers, rows)` from `cli/formatting.py`
- Tests: `CliRunner`, `:memory:` SQLite, `_invoke()` helper, `catch_exceptions=False`
- DB access always via module functions, never direct SQL in CLI code

## Signal Evaluator API Surface

### experiments.py
- `create_experiment(conn, pain_point_id, kill_criteria) -> Experiment` — ValueError if pain point missing
- `get_experiment(conn, experiment_id) -> Experiment` — ValueError if not found
- `list_experiments(conn, *, stage=None) -> list[Experiment]` — newest first, optional stage filter
- `update_experiment_stage(conn, experiment_id, new_stage, reason) -> Experiment`

### signals.py
- `record_signal(conn, experiment_id, source, signal_type, value, raw_evidence) -> Signal`
- `list_signals(conn, experiment_id, *, source=None, signal_type=None, after=None, before=None) -> list[Signal]`

### scoring.py
- `score_experiment(conn, experiment_id) -> ScoringResult` — returns ScoringResult(experiment, snapshot)
- `score_all_active(conn) -> list[ScoringResult]` — all non-killed
- `get_latest_snapshot(conn, experiment_id) -> ScoreSnapshot | None`
- `list_snapshots(conn, experiment_id) -> list[ScoreSnapshot]`

### thresholds.py
- `evaluate_thresholds(conn, experiment_id) -> list[ThresholdAlert]`

### assessments.py
- `generate_assessment(conn, experiment_id) -> ExperimentAssessment`
- `generate_all_assessments(conn) -> list[ExperimentAssessment]`

## Portfolio Manager API Surface

### recommendations.py
- `classify_experiment(conn, experiment_id) -> Recommendation`
- `classify_all_active(conn) -> list[Recommendation]`

### analysis.py
- `compute_portfolio_health(conn, max_concurrent) -> PortfolioHealth`
- `compute_resource_allocation(recommendations) -> list[ResourceAllocation]`

### review.py
- `generate_review(conn, max_concurrent) -> PortfolioReview` — full orchestration, LLM calls for briefing/pivots
- `record_decision(conn, experiment_id, review_date, recommendation, decision, override_reason, notes) -> ReviewDecision`
- `list_decisions(conn, experiment_id=None) -> list[ReviewDecision]`

## Core Models (from core/models.py)

| Model | Key Fields |
|---|---|
| `Experiment` | id, pain_point_id, stage (ExperimentStage), kill_criteria (list[KillCriteria]), signal_score (CompositeScore), signal_trajectory, created_at, stage_transitions |
| `Signal` | id, experiment_id, source (SignalSource), type (SignalType), value (dict), timestamp, raw_evidence |
| `CompositeScore` | demand, engagement, willingness_to_pay, organic_growth, overall |
| `KillCriteria` | description, metric, threshold (float), timeframe_days (int) |
| `ExperimentStage` | mve, prototype, product, killed |
| `SignalType` | demand, engagement, willingness_to_pay, organic_growth |
| `SignalSource` | mve_analytics, prototype_usage, outreach_response, conversation, partnership, operator_annotation |

## Module-Local Models

### signal_evaluator/models.py
- `ScoreSnapshot` — id, experiment_id, scored_at, scores (CompositeScore), signal_count
- `ScoringResult` — experiment, snapshot
- `ThresholdAlert` — experiment_id, alert_type (KILL/ADVANCE), reason, details
- `ExperimentAssessment` — experiment_id, working/not_working lists, notable_signals, rank, overall_score, trajectory

### portfolio_manager/models.py
- `Recommendation` — experiment_id, recommendation (RecommendationType), evidence, scores, trajectory, kill_criteria_status, days_active, pivot_suggestion
- `RecommendationType` — double_down, continue, pivot, kill
- `PortfolioHealth` — active_count, max_concurrent, pipeline stats, velocity_healthy
- `ResourceAllocation` — experiment_id, percentage, recommendation
- `PortfolioReview` — review_date, recommendations, portfolio_health, resource_allocation, briefing
- `ReviewDecision` — id, experiment_id, review_date, recommendation, decision, override_reason, notes

## Specification: Operator Interaction

**Signal Evaluator (spec 4.5):** Operator reviews scoreboard and assessments weekly via Portfolio Manager.
Can add manual annotations (signals observed outside automated collection). Sets/adjusts thresholds.

**Portfolio Manager (spec 4.9):** "The LLM recommends. The human decides." — second operator chokepoint.
Kill criteria are sacred — set at inception, PM enforces even against emotional attachment.
Override requires explicit acknowledgment. Opportunity cost made visible.
**Weekly ritual:** review briefing → approve/override recommendations → set time allocation.

## Commands to Build (from acceptance criteria)

1. `bte experiment create <pain-point-id>` — interactive kill criteria, show summary
2. `bte experiments list` — active ranked by score, `--stage`, `--format`
3. `bte experiments show <id>` — full detail with scores, trajectory, signals, kill criteria, assessments
4. `bte signal record <experiment-id>` — `--type`, `--source`, `--evidence`, interactive value
5. `bte signals list <experiment-id>` — `--type`, `--source`, `--since` filters
6. `bte score <experiment-id>` — single experiment scoring
7. `bte score --all` — batch score, show scoreboard
8. `bte review` — generate briefing, interactive decisions, portfolio analysis
9. `bte review history` — past decisions

## Constraints and Observations

- MVE generator module is empty; experiments created directly via `create_experiment()`
- The ticket mixes singular/plural (`experiment create` vs `experiments list`). Existing CLI uses consistent group names (`candidates`, `pain-points`). Need to reconcile.
- `generate_review()` makes LLM calls — CLI test will need mocking
- `bte review` is the most complex command: display briefing, loop through recommendations with interactive prompts, record decisions, show portfolio analysis
- All module functions raise `ValueError` for missing entities — CLI should catch and show friendly errors
- The `--db` flag is handled at root group level; subcommands inherit automatically
- `format_table()` already exists in `cli/formatting.py` for table output
