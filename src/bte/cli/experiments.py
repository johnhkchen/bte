"""CLI commands for managing experiments."""

from __future__ import annotations

import json

import click

from bte.cli.formatting import format_table
from bte.core.models import ExperimentStage, KillCriteria, SignalType
from bte.modules.signal_evaluator.experiments import (
    create_experiment,
    get_experiment,
    list_experiments,
)
from bte.modules.signal_evaluator.signals import list_signals
from bte.modules.signal_evaluator.thresholds import evaluate_thresholds
from bte.modules.signal_evaluator.assessments import generate_assessment
from bte.modules.signal_evaluator.models import AlertType


_STAGE_CHOICES = [s.value for s in ExperimentStage]
_METRIC_CHOICES = [t.value for t in SignalType] + ["overall"]


@click.group()
@click.pass_context
def experiments(ctx: click.Context) -> None:
    """Manage experiments."""


@experiments.command("create")
@click.argument("pain_point_id")
@click.pass_context
def experiments_create(ctx: click.Context, pain_point_id: str) -> None:
    """Create an experiment from a pain point with interactive kill criteria setup."""
    conn = ctx.obj["conn"]

    click.echo("\nKill Criteria Setup")
    click.echo("Each experiment needs at least one kill criterion.")
    click.echo("A kill criterion defines: if <metric> < <threshold> after <days>, kill.\n")

    criteria: list[KillCriteria] = []
    while True:
        if criteria and not click.confirm("Add another kill criterion?", default=False):
            break
        if not criteria:
            click.echo("Add a kill criterion:")

        description = click.prompt("  Description")

        click.echo("  Metric:")
        for i, m in enumerate(_METRIC_CHOICES, 1):
            click.echo(f"    {i}. {m}")
        while True:
            raw = click.prompt("  Choose number", type=str)
            try:
                idx = int(raw) - 1
                if 0 <= idx < len(_METRIC_CHOICES):
                    metric = _METRIC_CHOICES[idx]
                    break
            except ValueError:
                pass
            click.echo(f"  Please enter a number between 1 and {len(_METRIC_CHOICES)}.")

        threshold = click.prompt("  Threshold (0.0-1.0)", type=float)
        timeframe_days = click.prompt("  Timeframe (days)", type=int)

        criteria.append(KillCriteria(
            description=description,
            metric=metric,
            threshold=threshold,
            timeframe_days=timeframe_days,
        ))
        click.echo(f"  Added: {description} ({metric} < {threshold} after {timeframe_days}d)")

    try:
        experiment = create_experiment(conn, pain_point_id, criteria)
    except ValueError as e:
        click.echo(f"Error: {e}", err=True)
        ctx.exit(1)
        return

    click.echo(f"\nCreated experiment {experiment.id}")
    click.echo(f"  Pain point: {experiment.pain_point_id}")
    click.echo(f"  Stage: {experiment.stage.value}")
    click.echo(f"  Kill criteria: {len(experiment.kill_criteria)}")
    for kc in experiment.kill_criteria:
        click.echo(f"    - {kc.description} ({kc.metric} < {kc.threshold} after {kc.timeframe_days}d)")


@experiments.command("list")
@click.option(
    "--stage",
    type=click.Choice(_STAGE_CHOICES, case_sensitive=False),
    default=None,
    help="Filter by experiment stage.",
)
@click.option(
    "--format",
    "fmt",
    type=click.Choice(["table", "json"], case_sensitive=False),
    default="table",
    help="Output format.",
)
@click.pass_context
def experiments_list(ctx: click.Context, stage: str | None, fmt: str) -> None:
    """List experiments ranked by composite score."""
    conn = ctx.obj["conn"]
    stage_enum = ExperimentStage(stage) if stage else None
    exps = list_experiments(conn, stage=stage_enum)

    # Default: active (non-killed) ranked by overall score desc
    if stage_enum is None:
        exps = [e for e in exps if e.stage != ExperimentStage.KILLED]
    exps.sort(key=lambda e: e.signal_score.overall, reverse=True)

    if fmt == "json":
        click.echo(json.dumps([json.loads(e.model_dump_json()) for e in exps], indent=2))
        return

    headers = ["ID", "Stage", "Score", "Trajectory", "Pain Point", "Created"]
    rows = [
        [
            e.id,
            e.stage.value,
            f"{e.signal_score.overall:.2f}",
            e.signal_trajectory.value,
            e.pain_point_id,
            f"{e.created_at:%Y-%m-%d}",
        ]
        for e in exps
    ]
    click.echo(format_table(headers, rows))


@experiments.command("show")
@click.argument("experiment_id")
@click.pass_context
def experiments_show(ctx: click.Context, experiment_id: str) -> None:
    """Show full experiment details: scores, signals, kill criteria, assessment."""
    conn = ctx.obj["conn"]

    try:
        exp = get_experiment(conn, experiment_id)
    except ValueError:
        click.echo(f"Error: experiment '{experiment_id}' not found.", err=True)
        ctx.exit(1)
        return

    click.echo(f"Experiment: {exp.id}")
    click.echo(f"Pain point: {exp.pain_point_id}")
    click.echo(f"Stage: {exp.stage.value}")
    click.echo(f"Trajectory: {exp.signal_trajectory.value}")
    click.echo(f"Created: {exp.created_at:%Y-%m-%d %H:%M}")
    click.echo()

    # Scores
    s = exp.signal_score
    click.echo("Scores:")
    click.echo(f"  Overall:            {s.overall:.2f}")
    click.echo(f"  Demand:             {s.demand:.2f}")
    click.echo(f"  Engagement:         {s.engagement:.2f}")
    click.echo(f"  Willingness to pay: {s.willingness_to_pay:.2f}")
    click.echo(f"  Organic growth:     {s.organic_growth:.2f}")
    click.echo()

    # Kill criteria
    click.echo("Kill criteria:")
    if not exp.kill_criteria:
        click.echo("  (none)")
    else:
        for kc in exp.kill_criteria:
            click.echo(f"  - {kc.description} ({kc.metric} < {kc.threshold} after {kc.timeframe_days}d)")
    click.echo()

    # Threshold alerts
    alerts = evaluate_thresholds(conn, experiment_id)
    if alerts:
        click.echo("Threshold alerts:")
        for alert in alerts:
            label = "KILL" if alert.alert_type == AlertType.KILL else "ADVANCE"
            click.echo(f"  [{label}] {alert.reason}")
        click.echo()

    # Recent signals
    signals = list_signals(conn, experiment_id)
    if signals:
        click.echo(f"Signals ({len(signals)} total):")
        for sig in signals[:10]:
            click.echo(
                f"  {sig.id}  {sig.type.value:<20s}  {sig.source.value:<20s}  "
                f"{sig.raw_evidence[:40]}"
            )
        if len(signals) > 10:
            click.echo(f"  ... and {len(signals) - 10} more")
        click.echo()

    # Assessment
    try:
        assessment = generate_assessment(conn, experiment_id)
        click.echo(f"Assessment (rank {assessment.rank}/{assessment.total_active}):")
        if assessment.working:
            click.echo("  Working:")
            for dim in assessment.working:
                click.echo(f"    - {dim.dimension}: {dim.score:.2f} ({dim.trajectory.value})")
        if assessment.not_working:
            click.echo("  Not working:")
            for dim in assessment.not_working:
                click.echo(f"    - {dim.dimension}: {dim.score:.2f} ({dim.trajectory.value})")
    except ValueError:
        pass  # No assessment possible (e.g. killed experiment)
