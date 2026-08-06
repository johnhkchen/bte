"""Workflow Miner orchestrator.

Coordinates source adapters and the LLM pipeline to produce DomainCandidate
objects from an operator's capability profile.
"""

from __future__ import annotations

import logging
import sqlite3
from uuid import uuid4

from bte.core import llm
from bte.core.config import OperatorProfile
from bte.core.db import list_models, store_model
from bte.core.models import DomainCandidate, DomainStatus, Evidence
from bte.core.scraper import Scraper
from bte.modules.workflow_miner.adapters import (
    DevToMinerAdapter,
    HackerNewsMinerAdapter,
    MinerSourceAdapter,
    ONetMinerAdapter,
    StackExchangeMinerAdapter,
)
from bte.modules.workflow_miner.models import (
    KillFilterResult,
    ScoredCandidate,
    SourceDocument,
)
from bte.modules.workflow_miner.pipeline import extract_signals, score_candidates

logger = logging.getLogger(__name__)

_KILL_FILTER_SYSTEM = """\
You compare new domain candidates against a list of previously killed domains.
Two domains are "similar" if they target essentially the same workflow, even if
described with different words, different industries, or different levels of specificity.

Examples of similar pairs:
- "wedding photography editing" ↔ "event photography post-processing"
- "manual invoice data entry" ↔ "bookkeeping document processing"
- "podcast audio cleanup" ↔ "audio post-production for shows"

Examples of NOT similar:
- "photo culling" ↔ "video editing" (different media, different workflow)
- "real estate listing copywriting" ↔ "real estate photo editing" (same industry, different workflow)

For each candidate, determine if it is similar to ANY killed domain. Be conservative:
if in doubt, mark as not similar. We'd rather surface a borderline candidate than
accidentally suppress a genuinely new opportunity.\
"""


class MinerError(Exception):
    """Raised when the miner cannot produce results."""


class WorkflowMiner:
    """Orchestrates source fetching and LLM analysis to discover domain candidates.

    Usage:
        with Scraper(db_path) as scraper:
            miner = WorkflowMiner(scraper, conn, profile)
            candidates = miner.run()
    """

    def __init__(
        self,
        scraper: Scraper,
        conn: sqlite3.Connection,
        profile: OperatorProfile,
        adapters: list[MinerSourceAdapter] | None = None,
    ) -> None:
        self._scraper = scraper
        self._conn = conn
        self._profile = profile
        self._adapters: list[MinerSourceAdapter] = adapters or [
            HackerNewsMinerAdapter(),
            StackExchangeMinerAdapter(),
            ONetMinerAdapter(),
            DevToMinerAdapter(),
        ]

    def run(self) -> list[DomainCandidate]:
        """Run full mining pipeline: fetch -> extract -> score -> filter -> store.

        Returns a list of new DomainCandidate objects stored to the DB.
        Raises MinerError if no sources produce data.
        """
        # 1. Fetch from all source adapters
        all_docs = self._fetch_all_sources()
        if not all_docs:
            raise MinerError("All sources failed to produce data")

        # 2. Extract workflow signals (Phase 1)
        signals = extract_signals(all_docs)
        if not signals:
            return []

        # 3. Score and deduplicate (Phase 2)
        scored = score_candidates(signals, self._profile)

        # 4. Filter against kill list (exact then fuzzy)
        killed = self._get_killed_candidates()
        if killed:
            scored = self._exact_filter(scored, killed)
            if scored:
                scored = self._fuzzy_filter(scored, killed)

        # 5. Convert to DomainCandidate and store
        candidates = [self._to_domain_candidate(s) for s in scored]
        for candidate in candidates:
            store_model(self._conn, "domain_candidates", candidate)

        return candidates

    def _fetch_all_sources(self) -> list[SourceDocument]:
        """Run all adapters, collecting documents. Continues on per-adapter failures."""
        all_docs: list[SourceDocument] = []
        for adapter in self._adapters:
            try:
                queries = adapter.make_queries(self._profile)
                docs = adapter.fetch(self._scraper, queries)
                all_docs.extend(docs)
                logger.info(
                    "Adapter %s returned %d documents",
                    adapter.source_name,
                    len(docs),
                )
            except Exception:
                logger.exception(
                    "Adapter %s failed", adapter.source_name
                )
        return all_docs

    def _get_killed_candidates(self) -> list[DomainCandidate]:
        """Load all killed domain candidates."""
        all_candidates = list_models(self._conn, "domain_candidates", DomainCandidate)
        return [c for c in all_candidates if c.status == DomainStatus.KILLED]

    def _exact_filter(
        self, scored: list[ScoredCandidate], killed: list[DomainCandidate]
    ) -> list[ScoredCandidate]:
        """Fast pre-filter: remove candidates that exactly match a killed domain."""
        killed_keys = {self._candidate_key(c) for c in killed}
        return [
            c for c in scored
            if self._scored_key(c) not in killed_keys
        ]

    def _fuzzy_filter(
        self, scored: list[ScoredCandidate], killed: list[DomainCandidate]
    ) -> list[ScoredCandidate]:
        """LLM-assisted fuzzy filter: remove candidates semantically similar to killed domains.

        Falls back to returning all candidates if the LLM call fails.
        """
        killed_descriptions = [
            f"- {c.industry}: {c.workflow}" for c in killed
        ]
        candidate_descriptions = [
            f"{i+1}. {c.industry}: {c.workflow}" for i, c in enumerate(scored)
        ]

        prompt = (
            "## Killed Domains\n"
            + "\n".join(killed_descriptions)
            + "\n\n## New Candidates\n"
            + "\n".join(candidate_descriptions)
            + "\n\nFor each new candidate, determine if it is similar to any killed domain."
        )

        try:
            result = llm.extract(prompt, KillFilterResult, system=_KILL_FILTER_SYSTEM)
        except Exception:
            logger.exception("Fuzzy kill filter LLM call failed, keeping all candidates")
            return scored

        # Build a set of workflows the LLM flagged as similar
        suppressed = {
            m.candidate_workflow.lower().strip()
            for m in result.matches
            if m.is_similar
        }

        return [
            c for c in scored
            if c.workflow.lower().strip() not in suppressed
        ]

    def _to_domain_candidate(self, scored: ScoredCandidate) -> DomainCandidate:
        """Convert a ScoredCandidate to the core DomainCandidate model."""
        return DomainCandidate(
            id=uuid4().hex[:12],
            industry=scored.industry,
            role=scored.role,
            workflow=scored.workflow,
            pain_intensity=scored.pain_intensity,
            market_size=scored.market_size,
            willingness_to_pay=scored.willingness_to_pay,
            capability_match=scored.capability_match,
            competition_density=scored.competition_density,
            evidence=[
                Evidence(
                    source=scored.industry,
                    url=url,
                    quote=scored.evidence_quotes[i] if i < len(scored.evidence_quotes) else "",
                )
                for i, url in enumerate(scored.evidence_urls)
            ],
        )

    @staticmethod
    def _candidate_key(c: DomainCandidate) -> str:
        return f"{c.industry.lower().strip()}::{c.workflow.lower().strip()}"

    @staticmethod
    def _scored_key(c: ScoredCandidate) -> str:
        return f"{c.industry.lower().strip()}::{c.workflow.lower().strip()}"
