"""CLI commands for managing domain candidates."""

from __future__ import annotations

import json

import click

from bte.cli.formatting import composite_score, format_table
from bte.core.db import list_models, load_model, store_model
from bte.core.kill import kill_candidate, list_killed
from bte.core.models import DomainCandidate, DomainStatus, KillCategory, KillReason


@click.group()
@click.pass_context
def candidates(ctx: click.Context) -> None:
    """Browse and manage domain candidates."""


@candidates.command("list")
@click.option(
    "--status",
    type=click.Choice([s.value for s in DomainStatus], case_sensitive=False),
    default=None,
    help="Filter by status (default: all except killed).",
)
@click.option(
    "--format",
    "fmt",
    type=click.Choice(["table", "json"], case_sensitive=False),
    default="table",
    help="Output format.",
)
@click.pass_context
def candidates_list(ctx: click.Context, status: str | None, fmt: str) -> None:
    """List domain candidates ranked by composite score."""
    conn = ctx.obj["conn"]
    all_candidates = list_models(conn, "domain_candidates", DomainCandidate)

    if status:
        target = DomainStatus(status)
        filtered = [c for c in all_candidates if c.status == target]
    else:
        filtered = [c for c in all_candidates if c.status != DomainStatus.KILLED]

    ranked = sorted(filtered, key=composite_score, reverse=True)

    if fmt == "json":
        click.echo(json.dumps([json.loads(c.model_dump_json()) for c in ranked], indent=2))
        return

    headers = ["ID", "Score", "Status", "Industry / Workflow"]
    rows = [
        [
            c.id,
            f"{composite_score(c):.2f}",
            c.status.value,
            f"{c.industry} / {c.workflow}"[:60],
        ]
        for c in ranked
    ]
    click.echo(format_table(headers, rows))


@candidates.command("show")
@click.argument("candidate_id")
@click.pass_context
def candidates_show(ctx: click.Context, candidate_id: str) -> None:
    """Show full details for a domain candidate."""
    conn = ctx.obj["conn"]
    c = load_model(conn, "domain_candidates", candidate_id, DomainCandidate)
    if c is None:
        click.echo(f"Error: candidate '{candidate_id}' not found.", err=True)
        ctx.exit(1)
        return

    click.echo(f"Candidate: {c.id}")
    click.echo(f"Status: {c.status.value}")
    click.echo(f"Industry: {c.industry}")
    click.echo(f"Role: {c.role}")
    click.echo(f"Workflow: {c.workflow}")
    click.echo(f"Created: {c.created_at:%Y-%m-%d %H:%M}")
    click.echo()
    click.echo(f"Composite score: {composite_score(c):.2f}")
    click.echo()

    click.echo("Scores:")
    click.echo(f"  Pain intensity:     {c.pain_intensity.value:.2f}  {c.pain_intensity.reasoning}")
    click.echo(f"  Capability match:   {c.capability_match.value:.2f}  {c.capability_match.reasoning}")
    click.echo(f"  Willingness to pay: {c.willingness_to_pay.value:.2f}  {c.willingness_to_pay.reasoning}")
    click.echo(f"  Competition:        {c.competition_density.value:.2f}  {c.competition_density.reasoning}")
    click.echo()

    click.echo("Market size estimate:")
    click.echo(f"  Low: {c.market_size.low}  Mid: {c.market_size.mid}  High: {c.market_size.high}  ({c.market_size.unit})")
    click.echo(f"  {c.market_size.reasoning}")
    click.echo()

    if c.evidence:
        click.echo("Evidence:")
        for ev in c.evidence:
            url_str = f" ({ev.url})" if ev.url else ""
            click.echo(f"  - [{ev.source}]{url_str} {ev.quote}")

    if c.kill_reason:
        reason_str = c.kill_reason.category.value
        if c.kill_reason.detail:
            reason_str += f": {c.kill_reason.detail}"
        click.echo(f"\nKill reason: {reason_str}")


@candidates.command("promote")
@click.argument("candidate_id")
@click.pass_context
def candidates_promote(ctx: click.Context, candidate_id: str) -> None:
    """Promote a candidate from 'new' to 'investigating' status."""
    conn = ctx.obj["conn"]
    c = load_model(conn, "domain_candidates", candidate_id, DomainCandidate)
    if c is None:
        click.echo(f"Error: candidate '{candidate_id}' not found.", err=True)
        ctx.exit(1)
        return

    if c.status != DomainStatus.NEW:
        click.echo(
            f"Error: candidate is '{c.status.value}', not 'new'. Only new candidates can be promoted.",
            err=True,
        )
        ctx.exit(1)
        return

    c.status = DomainStatus.INVESTIGATING
    store_model(conn, "domain_candidates", c)
    click.echo(f"Candidate {c.id} promoted to 'investigating'.")


_KILL_CATEGORY_CHOICES = [c.value for c in KillCategory]


@candidates.command("kill")
@click.argument("candidate_id")
@click.option(
    "--category",
    type=click.Choice(_KILL_CATEGORY_CHOICES, case_sensitive=False),
    default=None,
    help="Kill reason category.",
)
@click.option("--reason", default="", help="Additional detail for the kill reason.")
@click.pass_context
def candidates_kill(ctx: click.Context, candidate_id: str, category: str | None, reason: str) -> None:
    """Kill a domain candidate with a structured reason."""
    conn = ctx.obj["conn"]

    if category is None:
        click.echo("\nKill reason category:")
        for i, cat in enumerate(_KILL_CATEGORY_CHOICES, 1):
            click.echo(f"  {i}. {cat}")
        while True:
            raw = click.prompt("Choose number", type=str)
            try:
                idx = int(raw) - 1
                if 0 <= idx < len(_KILL_CATEGORY_CHOICES):
                    category = _KILL_CATEGORY_CHOICES[idx]
                    break
            except ValueError:
                pass
            click.echo(f"  Please enter a number between 1 and {len(_KILL_CATEGORY_CHOICES)}.")

    if not reason:
        reason = click.prompt("Additional detail (optional)", default="", show_default=False)

    kill_reason = KillReason(category=KillCategory(category), detail=reason)

    try:
        result = kill_candidate(conn, candidate_id, kill_reason)
    except ValueError as e:
        raise click.ClickException(str(e))

    detail_suffix = f" — {reason}" if reason else ""
    click.echo(f"Killed candidate {result.id}: {category}{detail_suffix}")


@candidates.command("killed")
@click.pass_context
def candidates_killed(ctx: click.Context) -> None:
    """List all killed domain candidates."""
    conn = ctx.obj["conn"]
    entries = list_killed(conn)

    if not entries:
        click.echo("No killed candidates.")
        return

    headers = ["ID", "Industry", "Workflow", "Reason"]
    rows = []
    for c in entries:
        reason_str = ""
        if c.kill_reason:
            reason_str = c.kill_reason.category.value
            if c.kill_reason.detail:
                reason_str += f": {c.kill_reason.detail}"
        rows.append([c.id, c.industry, c.workflow[:30], reason_str])
    click.echo(format_table(headers, rows))
