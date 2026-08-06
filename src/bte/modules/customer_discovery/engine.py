"""Discovery engine orchestrator for customer discovery.

Coordinates source adapters and the LLM pipeline to produce PainPoint
objects from a DomainCandidate.
"""

from __future__ import annotations

import logging
import sqlite3
from uuid import uuid4

from bte.core.db import store_model
from bte.core.models import (
    DomainCandidate,
    DomainStatus,
    Evidence,
    PainPoint,
)
from bte.core.scraper import Scraper
from bte.modules.customer_discovery.adapters import (
    DevToAdapter,
    HackerNewsAdapter,
    ReviewSiteAdapter,
    SourceAdapter,
    StackExchangeAdapter,
)
from bte.modules.customer_discovery.models import (
    CommunityPost,
    PainPointAnalysis,
)
from bte.modules.customer_discovery.pipeline import (
    build_pain_points,
    extract_complaints,
)

logger = logging.getLogger(__name__)


class DiscoveryError(Exception):
    """Raised when the discovery engine cannot produce results."""


class DiscoveryEngine:
    """Orchestrates community source fetching and LLM analysis to discover pain points.

    Usage:
        with Scraper(db_path) as scraper:
            engine = DiscoveryEngine(scraper, conn)
            pain_points = engine.run(candidate)
    """

    def __init__(
        self,
        scraper: Scraper,
        conn: sqlite3.Connection,
        adapters: list[SourceAdapter] | None = None,
    ) -> None:
        self._scraper = scraper
        self._conn = conn
        self._adapters: list[SourceAdapter] = adapters or [
            HackerNewsAdapter(),
            ReviewSiteAdapter(),
            StackExchangeAdapter(),
            DevToAdapter(),
        ]

    def run(self, candidate: DomainCandidate) -> list[PainPoint]:
        """Run full discovery pipeline on a domain candidate.

        Returns a list of PainPoint objects stored to the DB.
        Raises DiscoveryError if no sources produce data.
        """
        # 1. Fetch from all sources
        all_posts = self._fetch_all_sources(candidate)
        if not all_posts:
            raise DiscoveryError(
                f"All sources failed for domain candidate {candidate.id}"
            )

        # 2. Extract complaints (Phase 1)
        snippets = extract_complaints(all_posts)
        if not snippets:
            return []

        # 3. Cluster and analyze (Phase 2)
        analyses = build_pain_points(snippets, candidate)

        # 4. Convert to PainPoint objects and store
        pain_points = [
            self._to_pain_point(analysis, candidate) for analysis in analyses
        ]
        for pp in pain_points:
            store_model(self._conn, "pain_points", pp)

        # 5. Update candidate status
        candidate.status = DomainStatus.INVESTIGATING
        store_model(self._conn, "domain_candidates", candidate)

        return pain_points

    def _fetch_all_sources(
        self, candidate: DomainCandidate
    ) -> list[CommunityPost]:
        """Run all adapters, collecting posts. Continues on per-adapter failures."""
        all_posts: list[CommunityPost] = []
        for adapter in self._adapters:
            try:
                queries = adapter.make_queries(candidate)
                posts = adapter.fetch(self._scraper, queries)
                all_posts.extend(posts)
                logger.info(
                    "Adapter %s returned %d posts", adapter.source_name, len(posts)
                )
            except Exception:
                logger.exception(
                    "Adapter %s failed for candidate %s",
                    adapter.source_name,
                    candidate.id,
                )
        return all_posts

    def _to_pain_point(
        self, analysis: PainPointAnalysis, candidate: DomainCandidate
    ) -> PainPoint:
        """Convert a PainPointAnalysis to the core PainPoint model."""
        return PainPoint(
            id=uuid4().hex[:12],
            domain_candidate_id=candidate.id,
            description=analysis.description,
            user_language=analysis.user_language,
            frequency=analysis.frequency,
            intensity=analysis.intensity,
            current_solutions=analysis.current_solutions,
            willingness_to_pay=analysis.willingness_to_pay,
            persona=analysis.persona,
            channels=analysis.channels,
            evidence=[
                Evidence(source=", ".join(analysis.source_names), url=url, quote="")
                for url in analysis.evidence_urls
            ],
        )
