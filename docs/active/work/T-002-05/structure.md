# T-002-05 Structure: Signal Infrastructure CLI

## Files Created

### `src/bte/cli/experiments.py`
Click group `experiments` with three subcommands.

**Public interface:** `experiments` (Click group)

```
experiments create <pain_point_id>
  - Interactive kill criteria loop (description, metric, threshold, timeframe)
  - Calls signal_evaluator.experiments.create_experiment()
  - Echoes experiment summary

experiments list [--stage mve|prototype|product|killed] [--format table|json]
  - Calls signal_evaluator.experiments.list_experiments(conn, stage=...)
  - Sorts by signal_score.overall descending
  - Table: ID, Stage, Score, Trajectory, Pain Point, Created
  - JSON: model_dump_json per experiment

experiments show <experiment_id>
  - Calls get_experiment, list_signals, get_latest_snapshot, evaluate_thresholds, generate_assessment
  - Displays: header, scores, trajectory, kill criteria status, recent signals, assessment
```

### `src/bte/cli/signals.py`
Click group `signals` with two subcommands.

**Public interface:** `signals` (Click group)

```
signals record <experiment_id> --type TYPE [--source SOURCE] [--evidence TEXT]
  - --type required, choices from SignalType
  - --source defaults to operator_annotation
  - --evidence optional
  - Interactive: prompt for description and optional numeric value
  - Calls signal_evaluator.signals.record_signal()
  - Echoes recorded signal summary

signals list <experiment_id> [--type TYPE] [--source SOURCE] [--since DATE]
  - Calls signal_evaluator.signals.list_signals()
  - Table: ID, Type, Source, Value, Evidence (truncated), Timestamp
  - Respects --format if added (start with table only, per ticket)
```

### `src/bte/cli/score.py`
Standalone Click command.

**Public interface:** `score` (Click command)

```
score [EXPERIMENT_ID] [--all]
  - Mutually exclusive: experiment_id XOR --all
  - Single: score_experiment(), display result
  - All: score_all_active(), display scoreboard table
  - Table: ID, Overall, Demand, Engagement, WTP, Growth, Trajectory
```

### `src/bte/cli/review.py`
Click group with `invoke_without_command=True`.

**Public interface:** `review` (Click group)

```
review (no subcommand — default action)
  - Calls generate_review(conn, config.max_concurrent_experiments)
  - Displays briefing text
  - Displays portfolio health summary
  - For each recommendation: show details, prompt accept/override
  - If override: prompt for action choice and reason
  - Calls record_decision() for each
  - Displays resource allocation table

review history [--experiment EXPERIMENT_ID]
  - Calls list_decisions(conn, experiment_id=...)
  - Table: ID, Date, Experiment, Recommendation, Decision, Notes
```

## Files Modified

### `src/bte/cli/main.py`
Add imports and registrations:
```python
from bte.cli.experiments import experiments
from bte.cli.signals import signals
from bte.cli.score import score
from bte.cli.review import review

cli.add_command(experiments)
cli.add_command(signals)
cli.add_command(score)
cli.add_command(review)
```

## Test Files Created

### `tests/test_cli_experiments.py`
- `_make_conn()`, `_make_pain_point()`, `_invoke()` helpers
- Test create with interactive input (CliRunner input=)
- Test list (empty, with data, stage filter, json format)
- Test show (full detail output)
- Test error: create with bad pain point ID
- Test error: show nonexistent experiment

### `tests/test_cli_signals.py`
- Helpers to create experiment + pain point fixtures
- Test record with options and interactive input
- Test list (empty, with data, type/source/since filters)
- Test error: record on nonexistent experiment

### `tests/test_cli_score.py`
- Test score single experiment (needs signals for meaningful score)
- Test score --all (multiple experiments)
- Test error: neither arg nor --all
- Test error: both arg and --all
- Test error: nonexistent experiment

### `tests/test_cli_review.py`
- Mock `generate_review` to avoid LLM calls
- Test review flow with accept decisions (interactive input)
- Test review flow with override decisions
- Test review history (empty, with data, experiment filter)

## Module Boundaries

CLI files import from:
- `bte.cli.formatting` — `format_table`
- `bte.modules.signal_evaluator.experiments` — create, get, list
- `bte.modules.signal_evaluator.signals` — record, list
- `bte.modules.signal_evaluator.scoring` — score_experiment, score_all_active, get_latest_snapshot
- `bte.modules.signal_evaluator.thresholds` — evaluate_thresholds
- `bte.modules.signal_evaluator.assessments` — generate_assessment
- `bte.modules.portfolio_manager.review` — generate_review, record_decision, list_decisions
- `bte.core.models` — enums (ExperimentStage, SignalType, SignalSource, etc.)
- `bte.modules.signal_evaluator.models` — ScoringResult, ExperimentAssessment, etc.
- `bte.modules.portfolio_manager.models` — RecommendationType, PortfolioReview, etc.

No new core modules created. CLI is a thin layer delegating to existing module functions.

## Ordering Constraints

1. `experiments.py` first — other commands depend on experiments existing
2. `signals.py` second — signals feed into scoring
3. `score.py` third — scoring consumed by review
4. `review.py` fourth — highest complexity, depends on all above
5. `main.py` modifications last — registers everything
6. Tests can be written alongside each CLI file
