"""Shared formatting helpers for BTE CLI commands."""

from __future__ import annotations

import logging
import sys

from bte.core.models import DomainCandidate


def composite_score(candidate: DomainCandidate) -> float:
    """Compute a simple average of the four Score fields on a DomainCandidate."""
    return (
        candidate.pain_intensity.value
        + candidate.capability_match.value
        + candidate.willingness_to_pay.value
        + candidate.competition_density.value
    ) / 4


def format_table(headers: list[str], rows: list[list[str]]) -> str:
    """Format headers and rows into an aligned text table.

    All values must already be strings. Returns a multi-line string with
    a header row, separator, and data rows.
    """
    if not rows:
        return "  (no results)"

    widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            if i < len(widths):
                widths[i] = max(widths[i], len(cell))

    def _fmt_row(cells: list[str]) -> str:
        parts = []
        for i, cell in enumerate(cells):
            w = widths[i] if i < len(widths) else len(cell)
            parts.append(cell.ljust(w))
        return "  ".join(parts)

    lines = [_fmt_row(headers)]
    lines.append("  ".join("─" * w for w in widths))
    for row in rows:
        lines.append(_fmt_row(row))
    return "\n".join(lines)


def setup_cli_logging(namespace: str) -> None:
    """Add a stderr handler to the given logger namespace for CLI progress output."""
    logger = logging.getLogger(namespace)
    if not any(isinstance(h, logging.StreamHandler) for h in logger.handlers):
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(logging.Formatter("  → %(message)s"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
