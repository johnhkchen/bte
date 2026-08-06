"""Signal recording and retrieval.

Stateless functions for recording signals against experiments and
querying them with optional filters.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime
from typing import Any

from bte.core.db import list_models, store_model
from bte.core.models import (
    Signal,
    SignalSource,
    SignalType,
)
from bte.modules.signal_evaluator.experiments import get_experiment


def record_signal(
    conn: sqlite3.Connection,
    experiment_id: str,
    source: SignalSource,
    signal_type: SignalType,
    value: dict[str, Any],
    raw_evidence: str,
) -> Signal:
    """Record a signal against an experiment.

    Raises ValueError if the experiment does not exist.
    """
    get_experiment(conn, experiment_id)  # validates existence

    signal = Signal(
        id=_next_signal_id(conn),
        experiment_id=experiment_id,
        source=source,
        type=signal_type,
        value=value,
        raw_evidence=raw_evidence,
    )
    store_model(conn, "signals", signal)
    return signal


def list_signals(
    conn: sqlite3.Connection,
    experiment_id: str,
    *,
    source: SignalSource | None = None,
    signal_type: SignalType | None = None,
    after: datetime | None = None,
    before: datetime | None = None,
) -> list[Signal]:
    """List signals for an experiment with optional filters.

    Args:
        experiment_id: Required. Only signals for this experiment.
        source: Filter by signal source.
        signal_type: Filter by signal type.
        after: Only signals with timestamp after this datetime.
        before: Only signals with timestamp before this datetime.

    Returns signals ordered by timestamp descending (newest first).
    """
    all_signals = list_models(conn, "signals", Signal)
    result = [s for s in all_signals if s.experiment_id == experiment_id]

    if source is not None:
        result = [s for s in result if s.source == source]
    if signal_type is not None:
        result = [s for s in result if s.type == signal_type]
    if after is not None:
        result = [s for s in result if s.timestamp > after]
    if before is not None:
        result = [s for s in result if s.timestamp < before]

    result.sort(key=lambda s: s.timestamp, reverse=True)
    return result


def _next_signal_id(conn: sqlite3.Connection) -> str:
    """Generate the next sequential signal ID (SIG-001, SIG-002, ...)."""
    signals = list_models(conn, "signals", Signal)
    if not signals:
        return "SIG-001"

    max_num = 0
    for sig in signals:
        if sig.id.startswith("SIG-"):
            try:
                num = int(sig.id[4:])
                max_num = max(max_num, num)
            except ValueError:
                continue
    return f"SIG-{max_num + 1:03d}"
