"""CLI command for running the Workflow Miner."""

from __future__ import annotations

from pathlib import Path

import click

from bte.cli.formatting import composite_score, setup_cli_logging
from bte.core.config import BTEConfig
from bte.core.scraper import Scraper
from bte.core.source_config import build_rate_limits, load_sources_config
from bte.modules.workflow_miner import WorkflowMiner
from bte.modules.workflow_miner.adapters import (
    DevToMinerAdapter,
    HackerNewsMinerAdapter,
    MinerSourceAdapter,
    ONetMinerAdapter,
    StackExchangeMinerAdapter,
)
from bte.modules.workflow_miner.miner import MinerError

_ADAPTER_MAP: dict[str, type[MinerSourceAdapter]] = {
    "hackernews": HackerNewsMinerAdapter,
    "stackexchange": StackExchangeMinerAdapter,
    "onet": ONetMinerAdapter,
    "devto": DevToMinerAdapter,
}


@click.command()
@click.option(
    "--sources",
    default=None,
    help="Comma-separated source names (hackernews, stackexchange, onet, devto). Default: all.",
)
@click.option(
    "--limit",
    default=None,
    type=int,
    help="Maximum number of candidates to surface.",
)
@click.pass_context
def mine(ctx: click.Context, sources: str | None, limit: int | None) -> None:
    """Run the Workflow Miner to discover domain candidates."""
    config: BTEConfig = ctx.obj["config"]
    conn = ctx.obj["conn"]

    if not config.operator.name:
        click.echo(
            "Error: no operator profile configured. Run 'bte init' first.", err=True
        )
        ctx.exit(1)
        return

    sources_config = load_sources_config()

    # Build adapter list
    adapters: list[MinerSourceAdapter] | None = None
    if sources:
        names = [s.strip().lower() for s in sources.split(",")]
        adapters = []
        for name in names:
            cls = _ADAPTER_MAP.get(name)
            if cls is None:
                click.echo(
                    f"Error: unknown source '{name}'. Available: {', '.join(_ADAPTER_MAP)}",
                    err=True,
                )
                ctx.exit(1)
                return
            adapters.append(cls(config=sources_config) if name in ("stackexchange", "onet") else cls())

    setup_cli_logging("bte.modules.workflow_miner")

    db_path = Path(config.db_path)
    rate_limits, daily_budgets = build_rate_limits(sources_config)
    click.echo("Mining workflow opportunities...")

    try:
        with Scraper(db_path, rate_limits=rate_limits, daily_budgets=daily_budgets) as scraper:
            miner = WorkflowMiner(scraper, conn, config.operator, adapters=adapters)
            candidates = miner.run()
    except MinerError as exc:
        click.echo(f"Error: {exc}", err=True)
        ctx.exit(1)
        return

    if limit and len(candidates) > limit:
        candidates = candidates[:limit]

    if not candidates:
        click.echo("No new candidates found.")
        return

    click.echo(f"\nFound {len(candidates)} candidate(s):\n")
    for c in candidates:
        click.echo(f"  {c.id}  {composite_score(c):.2f}  {c.industry} / {c.workflow}")
