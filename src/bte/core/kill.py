"""Kill operations for domain candidates.

Stateless functions for killing candidates and querying the kill list.
Used by CLI commands and (later) the Portfolio Manager.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime

from bte.core.db import list_models, load_model, store_model
from bte.core.models import DomainCandidate, DomainStatus, KillReason


def kill_candidate(
    conn: sqlite3.Connection,
    candidate_id: str,
    kill_reason: KillReason,
) -> DomainCandidate:
    """Kill a domain candidate with a structured reason.

    Raises ValueError if the candidate is not found or already killed.
    """
    candidate = load_model(conn, "domain_candidates", candidate_id, DomainCandidate)
    if candidate is None:
        raise ValueError(f"Candidate not found: {candidate_id}")
    if candidate.status == DomainStatus.KILLED:
        raise ValueError(f"Candidate already killed: {candidate_id}")

    candidate.status = DomainStatus.KILLED
    candidate.kill_reason = kill_reason
    candidate.killed_at = datetime.now()
    store_model(conn, "domain_candidates", candidate)
    return candidate


def list_killed(conn: sqlite3.Connection) -> list[DomainCandidate]:
    """Return all killed domain candidates, most recently killed first."""
    all_candidates = list_models(conn, "domain_candidates", DomainCandidate)
    killed = [c for c in all_candidates if c.status == DomainStatus.KILLED]
    killed.sort(key=lambda c: c.killed_at or c.created_at, reverse=True)
    return killed
