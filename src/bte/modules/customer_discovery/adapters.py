"""Community source adapters for customer discovery.

Each adapter knows how to generate queries for its source, fetch results
via the shared Scraper infrastructure, and parse source-specific formats
into normalized CommunityPost objects.
"""

from __future__ import annotations

import json
import logging
from typing import Protocol, runtime_checkable

from bte.core import llm
from bte.core.models import DomainCandidate
from bte.core.scraper import Scraper
from bte.core.source_config import SourcesConfig, get_api_key
from bte.core.sources import devto, discourse, hackernews, stackexchange
from bte.modules.customer_discovery.models import CommunityPost

logger = logging.getLogger(__name__)


@runtime_checkable
class SourceAdapter(Protocol):
    """Protocol for community source adapters."""

    source_name: str

    def make_queries(self, candidate: DomainCandidate) -> list[str]: ...

    def fetch(self, scraper: Scraper, queries: list[str]) -> list[CommunityPost]: ...


# ---------------------------------------------------------------------------
# Review Sites (G2 / Capterra) — kept from original
# ---------------------------------------------------------------------------

_REVIEW_QUERY_SYSTEM = (
    "You generate product review search URLs for market research. "
    "Given a domain candidate (industry, role, workflow), produce 2-4 URLs "
    "for G2 or Capterra review pages of tools used in this domain. "
    "Format: one URL per line, no extra text.\n"
    "URL patterns:\n"
    "  https://www.g2.com/products/{product}/reviews\n"
    "  https://www.capterra.com/p/{id}/{product}/reviews/\n"
    "Choose products that the target persona actually uses."
)


class ReviewSiteAdapter:
    """Fetches product reviews from G2 and Capterra."""

    source_name = "g2"

    def make_queries(self, candidate: DomainCandidate) -> list[str]:
        prompt = (
            f"Industry: {candidate.industry}\n"
            f"Role: {candidate.role}\n"
            f"Workflow: {candidate.workflow}\n\n"
            "Generate review site URLs for discovering pain points with tools in this domain."
        )
        raw = llm.complete(prompt, system=_REVIEW_QUERY_SYSTEM)
        urls = [
            line.strip() for line in raw.strip().splitlines()
            if line.strip().startswith("https://")
            and ("g2.com" in line or "capterra.com" in line)
        ]
        return urls

    def fetch(self, scraper: Scraper, queries: list[str]) -> list[CommunityPost]:
        posts: list[CommunityPost] = []
        for url in queries:
            result = scraper.fetch(url, extract_text=True)
            if not result.ok:
                logger.warning("Review site fetch failed for %s: %s", url, result.error)
                continue
            source = "capterra" if "capterra.com" in url else "g2"
            posts.append(CommunityPost(
                source=source,
                url=url,
                title=f"Reviews from {url.split('/')[4] if len(url.split('/')) > 4 else 'unknown'}",
                content=result.content,
                metadata={},
            ))
        return posts


# ---------------------------------------------------------------------------
# StackExchange — refactored to use shared parser
# ---------------------------------------------------------------------------

_SE_QUERY_SYSTEM = (
    "You generate StackExchange search queries for market research. "
    "Given a domain candidate (industry, role, workflow), produce 2-4 search "
    "queries with StackExchange site names. "
    "Format: one line per query as 'site:query' (e.g. 'photo:batch editing workflow').\n"
    "No extra text. Choose StackExchange sites where the target persona asks questions "
    "(e.g., stackoverflow, superuser, photo, video, dba, serverfault)."
)


class StackExchangeAdapter:
    """Fetches Q&A discussion from StackExchange public API."""

    source_name = "stackexchange"

    def __init__(self, config: SourcesConfig | None = None) -> None:
        self._config = config or SourcesConfig()

    def make_queries(self, candidate: DomainCandidate) -> list[str]:
        prompt = (
            f"Industry: {candidate.industry}\n"
            f"Role: {candidate.role}\n"
            f"Workflow: {candidate.workflow}\n\n"
            "Generate StackExchange search queries for discovering pain points."
        )
        raw = llm.complete(prompt, system=_SE_QUERY_SYSTEM)
        api_key = get_api_key(self._config.stackexchange)
        urls: list[str] = []
        for line in raw.strip().splitlines():
            line = line.strip()
            if ":" not in line:
                continue
            site, _, query = line.partition(":")
            site = site.strip()
            query = query.strip()
            if site and query:
                urls.append(stackexchange.build_search_url(query, site, api_key=api_key))
        return urls

    def fetch(self, scraper: Scraper, queries: list[str]) -> list[CommunityPost]:
        posts: list[CommunityPost] = []
        for url in queries:
            result = scraper.fetch(url, extract_text=False)
            if not result.ok:
                logger.warning("StackExchange fetch failed for %s: %s", url, result.error)
                continue
            try:
                data = json.loads(result.content)
            except (json.JSONDecodeError, TypeError):
                continue
            for q in stackexchange.parse_response(data):
                posts.append(CommunityPost(
                    source=self.source_name,
                    url=q["url"],
                    title=q["title"],
                    content=q["content"],
                    metadata={"score": q["score"], "tags": q["tags"]},
                ))
        return posts


# ---------------------------------------------------------------------------
# Hacker News
# ---------------------------------------------------------------------------

_HN_QUERY_SYSTEM = (
    "You generate Hacker News search queries for customer discovery. "
    "Given a domain candidate (industry, role, workflow), produce 3-5 search "
    "queries to find Ask HN posts and discussions about this workflow's pain points.\n"
    "Format: one search query per line, no extra text.\n"
    "Focus on complaints, frustrations, and requests for better tooling."
)


class HackerNewsAdapter:
    """Fetches community discussion from Hacker News via Algolia API."""

    source_name = "hackernews"

    def make_queries(self, candidate: DomainCandidate) -> list[str]:
        prompt = (
            f"Industry: {candidate.industry}\n"
            f"Role: {candidate.role}\n"
            f"Workflow: {candidate.workflow}\n\n"
            "Generate Hacker News search queries for discovering pain points."
        )
        raw = llm.complete(prompt, system=_HN_QUERY_SYSTEM)
        queries = [line.strip() for line in raw.strip().splitlines() if line.strip()]
        return [hackernews.build_search_url(q) for q in queries]

    def fetch(self, scraper: Scraper, queries: list[str]) -> list[CommunityPost]:
        posts: list[CommunityPost] = []
        for url in queries:
            result = scraper.fetch(url, extract_text=False)
            if not result.ok:
                logger.warning("HN fetch failed for %s: %s", url, result.error)
                continue
            try:
                data = json.loads(result.content)
            except (json.JSONDecodeError, TypeError):
                continue
            for hit in hackernews.parse_algolia_response(data):
                content = hit["story_text"] or hit["title"]
                posts.append(CommunityPost(
                    source=self.source_name,
                    url=hit["url"],
                    title=hit["title"],
                    content=content,
                    metadata={"points": hit["points"]},
                ))
        return posts


# ---------------------------------------------------------------------------
# Discourse (public forums)
# ---------------------------------------------------------------------------

_DISCOURSE_QUERY_SYSTEM = (
    "You generate search queries for Discourse community forums. "
    "Given a domain candidate (industry, role, workflow), produce 2-4 search "
    "queries to find discussions about this workflow's pain points.\n"
    "Format: one search query per line, no extra text.\n"
    "Focus on automation workflows, integration problems, and manual process complaints."
)


class DiscourseAdapter:
    """Fetches community discussion from public Discourse instances."""

    source_name = "discourse"

    def __init__(self, config: SourcesConfig | None = None) -> None:
        self._config = config or SourcesConfig()

    def make_queries(self, candidate: DomainCandidate) -> list[str]:
        prompt = (
            f"Industry: {candidate.industry}\n"
            f"Role: {candidate.role}\n"
            f"Workflow: {candidate.workflow}\n\n"
            "Generate search queries for Discourse automation communities."
        )
        raw = llm.complete(prompt, system=_DISCOURSE_QUERY_SYSTEM)
        queries = [line.strip() for line in raw.strip().splitlines() if line.strip()]
        urls: list[str] = []
        for inst in self._config.discourse_instances:
            for q in queries:
                urls.append(discourse.build_search_url(inst.base_url, q))
        return urls

    def fetch(self, scraper: Scraper, queries: list[str]) -> list[CommunityPost]:
        posts: list[CommunityPost] = []
        for url in queries:
            result = scraper.fetch(url, extract_text=False)
            if not result.ok:
                logger.warning("Discourse fetch failed for %s: %s", url, result.error)
                continue
            try:
                data = json.loads(result.content)
            except (json.JSONDecodeError, TypeError):
                continue
            # Derive base_url from the query URL
            from urllib.parse import urlparse
            parsed = urlparse(url)
            base_url = f"{parsed.scheme}://{parsed.netloc}"
            for topic in discourse.parse_search_response(data, base_url):
                posts.append(CommunityPost(
                    source=self.source_name,
                    url=topic["url"],
                    title=topic["title"],
                    content=topic["blurb"],
                    metadata={"category": topic["category"]},
                ))
        return posts


# ---------------------------------------------------------------------------
# DEV.to
# ---------------------------------------------------------------------------

_DEVTO_QUERY_SYSTEM = (
    "You generate DEV.to search queries for customer discovery. "
    "Given a domain candidate (industry, role, workflow), produce 2-4 search "
    "queries to find developer articles about this workflow's pain points.\n"
    "Format: one search query per line, no extra text.\n"
    "Focus on automation, workflow pain points, and manual process complaints."
)


class DevToAdapter:
    """Fetches developer articles from DEV.to."""

    source_name = "devto"

    def make_queries(self, candidate: DomainCandidate) -> list[str]:
        prompt = (
            f"Industry: {candidate.industry}\n"
            f"Role: {candidate.role}\n"
            f"Workflow: {candidate.workflow}\n\n"
            "Generate DEV.to search queries for discovering pain points."
        )
        raw = llm.complete(prompt, system=_DEVTO_QUERY_SYSTEM)
        queries = [line.strip() for line in raw.strip().splitlines() if line.strip()]
        return [devto.build_search_url(query=q) for q in queries]

    def fetch(self, scraper: Scraper, queries: list[str]) -> list[CommunityPost]:
        posts: list[CommunityPost] = []
        for url in queries:
            result = scraper.fetch(url, extract_text=False)
            if not result.ok:
                logger.warning("DEV.to fetch failed for %s: %s", url, result.error)
                continue
            try:
                data = json.loads(result.content)
            except (json.JSONDecodeError, TypeError):
                continue
            for article in devto.parse_articles_response(data):
                posts.append(CommunityPost(
                    source=self.source_name,
                    url=article["url"],
                    title=article["title"],
                    content=article["description"],
                    metadata={
                        "tags": article["tags"],
                        "reactions": article["reactions"],
                    },
                ))
        return posts
