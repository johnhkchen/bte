"""CLI command for running Customer Discovery on a domain candidate."""

from __future__ import annotations

from pathlib import Path

import click

from bte.cli.formatting import setup_cli_logging
from bte.core.config import BTEConfig
from bte.core.db import load_model
from bte.core.models import DomainCandidate
from bte.core.scraper import Scraper
from bte.core.source_config import build_rate_limits, load_sources_config
from bte.modules.customer_discovery import DiscoveryEngine
from bte.modules.customer_discovery.engine import DiscoveryError


@click.command()
@click.argument("candidate_id")
@click.pass_context
def discover(ctx: click.Context, candidate_id: str) -> None:
    """Run Customer Discovery on a domain candidate to find pain points."""
    config: BTEConfig = ctx.obj["config"]
    conn = ctx.obj["conn"]

    candidate = load_model(conn, "domain_candidates", candidate_id, DomainCandidate)
    if candidate is None:
        click.echo(f"Error: candidate '{candidate_id}' not found.", err=True)
        ctx.exit(1)
        return

    setup_cli_logging("bte.modules.customer_discovery")

    db_path = Path(config.db_path)
    sources_config = load_sources_config()
    rate_limits, daily_budgets = build_rate_limits(sources_config)
    click.echo(f"Running customer discovery for: {candidate.workflow}...")

    try:
        with Scraper(db_path, rate_limits=rate_limits, daily_budgets=daily_budgets) as scraper:
            engine = DiscoveryEngine(scraper, conn)
            pain_points = engine.run(candidate)
    except DiscoveryError as exc:
        click.echo(f"Error: {exc}", err=True)
        ctx.exit(1)
        return

    if not pain_points:
        click.echo("No pain points discovered.")
        return

    click.echo(f"\nFound {len(pain_points)} pain point(s):\n")
    for pp in pain_points:
        click.echo(f"  {pp.id}  freq={pp.frequency.value:.2f}  {pp.description[:60]}")
