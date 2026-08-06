"""CLI command for scoring experiments."""

from __future__ import annotations

import click

from bte.cli.formatting import format_table
from bte.modules.signal_evaluator.scoring import score_all_active, score_experiment


@click.command()
@click.argument("experiment_id", required=False, default=None)
@click.option("--all", "score_all", is_flag=True, help="Score all active experiments.")
@click.pass_context
def score(ctx: click.Context, experiment_id: str | None, score_all: bool) -> None:
    """Score an experiment or all active experiments.

    Provide an experiment ID to score a single experiment, or --all to batch score.
    """
    conn = ctx.obj["conn"]

    if experiment_id and score_all:
        click.echo("Error: provide either an experiment ID or --all, not both.", err=True)
        ctx.exit(1)
        return

    if not experiment_id and not score_all:
        click.echo("Error: provide an experiment ID or use --all.", err=True)
        ctx.exit(1)
        return

    if score_all:
        results = score_all_active(conn)
        if not results:
            click.echo("No active experiments to score.")
            return

        results.sort(key=lambda r: r.snapshot.scores.overall, reverse=True)
        headers = ["ID", "Overall", "Demand", "Engage", "WTP", "Growth", "Trajectory"]
        rows = [
            [
                r.experiment.id,
                f"{r.snapshot.scores.overall:.2f}",
                f"{r.snapshot.scores.demand:.2f}",
                f"{r.snapshot.scores.engagement:.2f}",
                f"{r.snapshot.scores.willingness_to_pay:.2f}",
                f"{r.snapshot.scores.organic_growth:.2f}",
                r.experiment.signal_trajectory.value,
            ]
            for r in results
        ]
        click.echo(format_table(headers, rows))
        return

    try:
        result = score_experiment(conn, experiment_id)
    except ValueError as e:
        click.echo(f"Error: {e}", err=True)
        ctx.exit(1)
        return

    exp = result.experiment
    snap = result.snapshot
    click.echo(f"Scored {exp.id}")
    click.echo(f"  Overall:            {snap.scores.overall:.2f}")
    click.echo(f"  Demand:             {snap.scores.demand:.2f}")
    click.echo(f"  Engagement:         {snap.scores.engagement:.2f}")
    click.echo(f"  Willingness to pay: {snap.scores.willingness_to_pay:.2f}")
    click.echo(f"  Organic growth:     {snap.scores.organic_growth:.2f}")
    click.echo(f"  Trajectory:         {exp.signal_trajectory.value}")
    click.echo(f"  Signals counted:    {snap.signal_count}")
