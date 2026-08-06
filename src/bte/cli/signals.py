"""CLI commands for recording and browsing signals."""

from __future__ import annotations

from datetime import datetime

import click

from bte.cli.formatting import format_table
from bte.core.models import SignalSource, SignalType
from bte.modules.signal_evaluator.signals import (
    list_signals,
    record_signal,
)


_TYPE_CHOICES = [t.value for t in SignalType]
_SOURCE_CHOICES = [s.value for s in SignalSource]


@click.group()
@click.pass_context
def signals(ctx: click.Context) -> None:
    """Record and browse experiment signals."""


@signals.command("record")
@click.argument("experiment_id")
@click.option(
    "--type",
    "signal_type",
    type=click.Choice(_TYPE_CHOICES, case_sensitive=False),
    required=True,
    help="Signal type.",
)
@click.option(
    "--source",
    type=click.Choice(_SOURCE_CHOICES, case_sensitive=False),
    default="operator_annotation",
    help="Signal source (default: operator_annotation).",
)
@click.option("--evidence", default="", help="Raw text evidence.")
@click.pass_context
def signals_record(
    ctx: click.Context,
    experiment_id: str,
    signal_type: str,
    source: str,
    evidence: str,
) -> None:
    """Record a signal for an experiment."""
    conn = ctx.obj["conn"]

    description = click.prompt("What happened?")
    numeric_raw = click.prompt("Numeric value (enter to skip)", default="", show_default=False)

    value: dict = {"description": description}
    if numeric_raw:
        try:
            value["numeric"] = float(numeric_raw)
        except ValueError:
            click.echo("Warning: could not parse numeric value, skipping.", err=True)

    if not evidence:
        evidence = description

    try:
        signal = record_signal(
            conn,
            experiment_id,
            SignalSource(source),
            SignalType(signal_type),
            value,
            evidence,
        )
    except ValueError as e:
        click.echo(f"Error: {e}", err=True)
        ctx.exit(1)
        return

    click.echo(f"\nRecorded signal {signal.id}")
    click.echo(f"  Experiment: {signal.experiment_id}")
    click.echo(f"  Type: {signal.type.value}")
    click.echo(f"  Source: {signal.source.value}")


@signals.command("list")
@click.argument("experiment_id")
@click.option(
    "--type",
    "signal_type",
    type=click.Choice(_TYPE_CHOICES, case_sensitive=False),
    default=None,
    help="Filter by signal type.",
)
@click.option(
    "--source",
    type=click.Choice(_SOURCE_CHOICES, case_sensitive=False),
    default=None,
    help="Filter by signal source.",
)
@click.option(
    "--since",
    default=None,
    help="Only signals after this date (YYYY-MM-DD).",
)
@click.pass_context
def signals_list(
    ctx: click.Context,
    experiment_id: str,
    signal_type: str | None,
    source: str | None,
    since: str | None,
) -> None:
    """List signals for an experiment."""
    conn = ctx.obj["conn"]

    after = None
    if since:
        try:
            after = datetime.strptime(since, "%Y-%m-%d")
        except ValueError:
            click.echo("Error: --since must be YYYY-MM-DD format.", err=True)
            ctx.exit(1)
            return

    sigs = list_signals(
        conn,
        experiment_id,
        source=SignalSource(source) if source else None,
        signal_type=SignalType(signal_type) if signal_type else None,
        after=after,
    )

    headers = ["ID", "Type", "Source", "Evidence", "Timestamp"]
    rows = [
        [
            s.id,
            s.type.value,
            s.source.value,
            s.raw_evidence[:40],
            f"{s.timestamp:%Y-%m-%d %H:%M}",
        ]
        for s in sigs
    ]
    click.echo(format_table(headers, rows))
