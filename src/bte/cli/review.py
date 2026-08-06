"""CLI commands for portfolio review."""

from __future__ import annotations

import click

from bte.cli.formatting import format_table
from bte.modules.portfolio_manager.models import RecommendationType
from bte.modules.portfolio_manager.review import (
    generate_review,
    list_decisions,
    record_decision,
)


_DECISION_CHOICES = [r.value for r in RecommendationType]


@click.group(invoke_without_command=True)
@click.pass_context
def review(ctx: click.Context) -> None:
    """Run weekly portfolio review or view history."""
    if ctx.invoked_subcommand is None:
        _run_review(ctx)


def _run_review(ctx: click.Context) -> None:
    """Execute the interactive portfolio review."""
    conn = ctx.obj["conn"]
    config = ctx.obj["config"]

    click.echo("Generating portfolio review...\n")
    portfolio_review = generate_review(conn, config.max_concurrent_experiments)

    # Briefing
    click.echo("=" * 60)
    click.echo("PORTFOLIO REVIEW")
    click.echo("=" * 60)
    click.echo(portfolio_review.briefing)
    click.echo()

    # Portfolio health
    h = portfolio_review.portfolio_health
    click.echo("Portfolio Health:")
    click.echo(f"  Active experiments: {h.active_count}/{h.max_concurrent}")
    click.echo(f"  Pipeline candidates: {h.pipeline_candidates}")
    click.echo(f"  Created (30d): {h.experiments_created_30d}")
    click.echo(f"  Killed (30d): {h.experiments_killed_30d}")
    click.echo(f"  Velocity healthy: {'yes' if h.velocity_healthy else 'no'}")
    if h.over_invested_experiments:
        click.echo(f"  Over-invested: {', '.join(h.over_invested_experiments)}")
    click.echo()

    # Recommendations + decisions
    if not portfolio_review.recommendations:
        click.echo("No active experiments to review.")
    else:
        click.echo("=" * 60)
        click.echo("EXPERIMENT DECISIONS")
        click.echo("=" * 60)
        click.echo()

        for rec in portfolio_review.recommendations:
            click.echo(f"--- {rec.experiment_id} ---")
            click.echo(f"  Recommendation: {rec.recommendation.value}")
            click.echo(f"  Score: {rec.scores.overall:.2f}  Trajectory: {rec.trajectory.value}")
            click.echo(f"  Days active: {rec.days_active}")
            click.echo(f"  Evidence: {rec.evidence}")
            if rec.pivot_suggestion:
                click.echo(
                    f"  Pivot suggestion: focus on {rec.pivot_suggestion.strong_dimension} "
                    f"— {rec.pivot_suggestion.suggestion}"
                )
            click.echo()

            accept = click.confirm(
                f"  Accept '{rec.recommendation.value}' recommendation?", default=True
            )

            if accept:
                decision = rec.recommendation
                override_reason = ""
            else:
                click.echo("  Override with:")
                for i, choice in enumerate(_DECISION_CHOICES, 1):
                    click.echo(f"    {i}. {choice}")
                while True:
                    raw = click.prompt("  Choose number", type=str)
                    try:
                        idx = int(raw) - 1
                        if 0 <= idx < len(_DECISION_CHOICES):
                            decision = RecommendationType(_DECISION_CHOICES[idx])
                            break
                    except ValueError:
                        pass
                    click.echo(f"  Please enter a number between 1 and {len(_DECISION_CHOICES)}.")
                override_reason = click.prompt("  Reason for override")

            notes = click.prompt("  Notes (optional)", default="", show_default=False)

            record_decision(
                conn,
                rec.experiment_id,
                portfolio_review.review_date,
                rec.recommendation,
                decision,
                override_reason=override_reason,
                notes=notes,
            )
            click.echo(f"  Recorded: {decision.value}")
            click.echo()

    # Resource allocation
    if portfolio_review.resource_allocation:
        click.echo("Resource Allocation:")
        headers = ["Experiment", "Allocation", "Recommendation"]
        rows = [
            [
                a.experiment_id,
                f"{a.percentage:.1f}%",
                a.recommendation.value,
            ]
            for a in portfolio_review.resource_allocation
        ]
        click.echo(format_table(headers, rows))


@review.command("history")
@click.option("--experiment", default=None, help="Filter by experiment ID.")
@click.pass_context
def review_history(ctx: click.Context, experiment: str | None) -> None:
    """Show past review decisions."""
    conn = ctx.obj["conn"]
    decisions = list_decisions(conn, experiment_id=experiment)

    headers = ["ID", "Date", "Experiment", "Recommended", "Decision", "Override", "Notes"]
    rows = [
        [
            d.id,
            f"{d.review_date:%Y-%m-%d}",
            d.experiment_id,
            d.recommendation.value,
            d.decision.value,
            d.override_reason[:20] if d.override_reason else "",
            d.notes[:20] if d.notes else "",
        ]
        for d in decisions
    ]
    click.echo(format_table(headers, rows))
