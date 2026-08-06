"""BTE CLI entry point."""

from __future__ import annotations

from pathlib import Path

import click

from bte.cli.candidates import candidates
from bte.cli.discover import discover
from bte.cli.experiments import experiments
from bte.cli.mine import mine
from bte.cli.pain_points import pain_points
from bte.cli.profile import profile, prompt_profile
from bte.cli.review import review
from bte.cli.score import score
from bte.cli.signals import signals
from bte.core.config import CONFIG_PATH, load_config, save_config, BTEConfig
from bte.core.db import get_connection, init_db


@click.group()
@click.option(
    "--db",
    type=click.Path(),
    default=None,
    help="Path to SQLite database (default: ~/.bte/bte.db)",
)
@click.pass_context
def cli(ctx: click.Context, db: str | None) -> None:
    """BTE — Business Turnaround Engine."""
    ctx.ensure_object(dict)
    config = load_config()
    db_path = Path(db) if db else Path(config.db_path)
    conn = get_connection(db_path)
    init_db(conn)
    ctx.obj["config"] = config
    ctx.obj["conn"] = conn


@cli.command()
@click.pass_context
def status(ctx: click.Context) -> None:
    """Show BTE system status."""
    conn = ctx.obj["conn"]
    config: BTEConfig = ctx.obj["config"]

    counts = {}
    for table in [
        "domain_candidates",
        "pain_points",
        "experiments",
        "signals",
        "contacts",
    ]:
        row = conn.execute(f"SELECT COUNT(*) as n FROM {table}").fetchone()
        counts[table] = row["n"]

    click.echo("BTE Status")
    click.echo("=" * 40)
    click.echo(f"Operator: {config.operator.name or '(not configured)'}")
    click.echo(f"Domain candidates: {counts['domain_candidates']}")
    click.echo(f"Pain points: {counts['pain_points']}")
    click.echo(f"Experiments: {counts['experiments']}")
    click.echo(f"Signals: {counts['signals']}")
    click.echo(f"Contacts: {counts['contacts']}")


cli.add_command(candidates)
cli.add_command(discover)
cli.add_command(experiments)
cli.add_command(mine)
cli.add_command(pain_points)
cli.add_command(profile)
cli.add_command(review)
cli.add_command(score)
cli.add_command(signals)


@cli.command()
@click.pass_context
def init(ctx: click.Context) -> None:
    """Initialize BTE configuration interactively."""
    config: BTEConfig = ctx.obj["config"]

    click.echo("BTE Setup")
    click.echo("=" * 40)
    config.operator = prompt_profile(config.operator)

    save_config(config)
    click.echo(f"\nConfig saved to {CONFIG_PATH}")
