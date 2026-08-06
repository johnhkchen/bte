"""CLI commands for browsing pain points."""

from __future__ import annotations

import json

import click

from bte.cli.formatting import format_table
from bte.core.db import list_models, load_model
from bte.core.models import PainPoint


@click.group("pain-points")
@click.pass_context
def pain_points(ctx: click.Context) -> None:
    """Browse discovered pain points."""


@pain_points.command("list")
@click.option(
    "--candidate",
    default=None,
    help="Filter by parent domain candidate ID.",
)
@click.option(
    "--format",
    "fmt",
    type=click.Choice(["table", "json"], case_sensitive=False),
    default="table",
    help="Output format.",
)
@click.pass_context
def pain_points_list(ctx: click.Context, candidate: str | None, fmt: str) -> None:
    """List pain points, optionally filtered by candidate."""
    conn = ctx.obj["conn"]
    all_pp = list_models(conn, "pain_points", PainPoint)

    if candidate:
        all_pp = [pp for pp in all_pp if pp.domain_candidate_id == candidate]

    ranked = sorted(all_pp, key=lambda pp: pp.frequency.value, reverse=True)

    if fmt == "json":
        click.echo(json.dumps([json.loads(pp.model_dump_json()) for pp in ranked], indent=2))
        return

    headers = ["ID", "Freq", "Intensity", "Candidate", "Description"]
    rows = [
        [
            pp.id,
            f"{pp.frequency.value:.2f}",
            f"{pp.intensity.value:.2f}",
            pp.domain_candidate_id,
            pp.description[:50],
        ]
        for pp in ranked
    ]
    click.echo(format_table(headers, rows))


@pain_points.command("show")
@click.argument("pain_point_id")
@click.pass_context
def pain_points_show(ctx: click.Context, pain_point_id: str) -> None:
    """Show full details for a pain point."""
    conn = ctx.obj["conn"]
    pp = load_model(conn, "pain_points", pain_point_id, PainPoint)
    if pp is None:
        click.echo(f"Error: pain point '{pain_point_id}' not found.", err=True)
        ctx.exit(1)
        return

    click.echo(f"Pain Point: {pp.id}")
    click.echo(f"Candidate: {pp.domain_candidate_id}")
    click.echo(f"Created: {pp.created_at:%Y-%m-%d %H:%M}")
    click.echo()

    click.echo(f"Description: {pp.description}")
    click.echo()

    if pp.user_language:
        click.echo("User language:")
        for quote in pp.user_language:
            click.echo(f'  "{quote}"')
        click.echo()

    click.echo("Scores:")
    click.echo(f"  Frequency: {pp.frequency.value:.2f}  {pp.frequency.reasoning}")
    click.echo(f"  Intensity: {pp.intensity.value:.2f}  {pp.intensity.reasoning}")
    click.echo()

    click.echo("Willingness to pay:")
    wtp = pp.willingness_to_pay
    click.echo(f"  Low: {wtp.low}  Mid: {wtp.mid}  High: {wtp.high}  ({wtp.unit})")
    click.echo(f"  {wtp.reasoning}")
    click.echo()

    click.echo("Persona:")
    p = pp.persona
    click.echo(f"  Role: {p.role}")
    click.echo(f"  Industry: {p.industry}")
    click.echo(f"  Description: {p.description}")
    click.echo(f"  Budget authority: {'yes' if p.budget_authority else 'no'}")
    click.echo(f"  Technical sophistication: {p.technical_sophistication}")
    click.echo()

    if pp.channels:
        click.echo("Channels:")
        for ch in pp.channels:
            url_str = f" ({ch.url})" if ch.url else ""
            reach = f" ~{ch.estimated_reach}" if ch.estimated_reach else ""
            click.echo(f"  - {ch.name} [{ch.type}]{url_str}{reach}")
        click.echo()

    if pp.current_solutions:
        click.echo("Current solutions:")
        for sol in pp.current_solutions:
            price_str = f" ({sol.price})" if sol.price else ""
            click.echo(f"  - {sol.name}{price_str}: {sol.description}")
            for sc in sol.shortcomings:
                click.echo(f"    ✗ {sc}")
        click.echo()

    if pp.evidence:
        click.echo("Evidence:")
        for ev in pp.evidence:
            url_str = f" ({ev.url})" if ev.url else ""
            click.echo(f"  - [{ev.source}]{url_str} {ev.quote}")
