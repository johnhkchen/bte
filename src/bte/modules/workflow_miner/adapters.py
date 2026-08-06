"""Source adapters for the Workflow Miner.

Each adapter knows how to generate search queries from an operator profile,
fetch results via the shared Scraper, and parse source-specific formats into
normalized SourceDocument objects.
"""

from __future__ import annotations

import json
import logging
from typing import Protocol, runtime_checkable

from bte.core import llm
from bte.core.config import OperatorProfile
from bte.core.scraper import Scraper
from bte.core.source_config import SourcesConfig, get_api_key
from bte.core.sources import hackernews, stackexchange, devto, onet
from bte.modules.workflow_miner.models import SourceDocument

logger = logging.getLogger(__name__)


@runtime_checkable
class MinerSourceAdapter(Protocol):
    """Protocol for workflow miner source adapters."""

    source_name: str

    def make_queries(self, profile: OperatorProfile) -> list[str]: ...

    def fetch(self, scraper: Scraper, queries: list[str]) -> list[SourceDocument]: ...


def _profile_summary(profile: OperatorProfile) -> str:
    """Format an operator profile into a compact summary for LLM prompts."""
    caps = []
    for c in profile.capabilities:
        subs = ", ".join(c.subcategories) if c.subcategories else c.category
        caps.append(f"{c.category} ({c.proficiency}): {subs}")
    return (
        f"Operator capabilities: {'; '.join(caps)}\n"
        f"Tools: {', '.join(profile.tools)}\n"
        f"Domain experience: {', '.join(profile.domain_experience)}\n"
        f"Delivery speed: {profile.delivery_speed}"
    )


# ---------------------------------------------------------------------------
# Hacker News (Algolia API)
# ---------------------------------------------------------------------------

_HN_QUERY_SYSTEM = (
    "You generate Hacker News search queries for market research. "
    "Given an operator's capabilities, produce 3-5 search queries that would find "
    "Ask HN posts and discussions about manual, expensive, or repetitive production "
    "workflows the operator could potentially automate.\n"
    "Format: one search query per line, no extra text.\n"
    "Focus on pain points, frustrations, and expensive manual processes."
)


class HackerNewsMinerAdapter:
    """Fetches workflow discussions from Hacker News via Algolia API."""

    source_name = "hackernews"

    def make_queries(self, profile: OperatorProfile) -> list[str]:
        prompt = (
            f"{_profile_summary(profile)}\n\n"
            "Generate Hacker News search queries to find discussions about manual "
            "production workflows this operator could automate."
        )
        raw = llm.complete(prompt, system=_HN_QUERY_SYSTEM)
        queries = [line.strip() for line in raw.strip().splitlines() if line.strip()]
        return [hackernews.build_search_url(q) for q in queries]

    def fetch(
        self, scraper: Scraper, queries: list[str]
    ) -> list[SourceDocument]:
        docs: list[SourceDocument] = []
        for url in queries:
            result = scraper.fetch(url, extract_text=False)
            if not result.ok:
                logger.warning("HN fetch failed for %s: %s", url, result.error)
                continue
            try:
                data = json.loads(result.content)
            except (json.JSONDecodeError, TypeError):
                logger.warning("HN response not valid JSON for %s", url)
                continue
            for hit in hackernews.parse_algolia_response(data):
                content = hit["story_text"] or hit["title"]
                docs.append(
                    SourceDocument(
                        source=self.source_name,
                        url=hit["url"],
                        title=hit["title"],
                        content=content,
                        metadata={"points": hit["points"]},
                    )
                )
        return docs


# ---------------------------------------------------------------------------
# StackExchange
# ---------------------------------------------------------------------------

_SE_QUERY_SYSTEM = (
    "You generate StackExchange search queries for market research. "
    "Given an operator's capabilities, produce 3-5 search queries and "
    "StackExchange site names that would find Q&A about manual, expensive, "
    "or repetitive workflows.\n"
    "Format: one line per query as 'site:query' (e.g. 'stackoverflow:automate manual report generation').\n"
    "No extra text. Choose sites where professionals ask about their workflows "
    "(stackoverflow, superuser, softwareengineering, serverfault, dba, etc.)."
)


class StackExchangeMinerAdapter:
    """Fetches Q&A from StackExchange public API."""

    source_name = "stackexchange"

    def __init__(self, config: SourcesConfig | None = None) -> None:
        self._config = config or SourcesConfig()

    def make_queries(self, profile: OperatorProfile) -> list[str]:
        prompt = (
            f"{_profile_summary(profile)}\n\n"
            "Generate StackExchange search queries to find Q&A about manual "
            "production workflows this operator could automate."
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

    def fetch(
        self, scraper: Scraper, queries: list[str]
    ) -> list[SourceDocument]:
        docs: list[SourceDocument] = []
        for url in queries:
            result = scraper.fetch(url, extract_text=False)
            if not result.ok:
                logger.warning("SE fetch failed for %s: %s", url, result.error)
                continue
            try:
                data = json.loads(result.content)
            except (json.JSONDecodeError, TypeError):
                logger.warning("SE response not valid JSON for %s", url)
                continue
            for q in stackexchange.parse_response(data):
                docs.append(
                    SourceDocument(
                        source=self.source_name,
                        url=q["url"],
                        title=q["title"],
                        content=q["content"],
                        metadata={"score": q["score"], "tags": q["tags"]},
                    )
                )
        return docs


# ---------------------------------------------------------------------------
# O*NET (Occupation Data)
# ---------------------------------------------------------------------------

_ONET_QUERY_SYSTEM = (
    "You generate O*NET occupation search keywords for market research. "
    "Given an operator's capabilities, produce 3-5 occupation keywords that "
    "describe roles with manual, expensive, or repetitive production workflows.\n"
    "Format: one keyword per line, no extra text.\n"
    "Focus on job roles that involve significant manual labor which could "
    "be automated with software (e.g. 'data entry', 'document review')."
)


class ONetMinerAdapter:
    """Fetches structured occupation task data from O*NET."""

    source_name = "onet"

    def __init__(self, config: SourcesConfig | None = None) -> None:
        self._config = config or SourcesConfig()

    def make_queries(self, profile: OperatorProfile) -> list[str]:
        api_key = get_api_key(self._config.onet)
        if not api_key:
            logger.warning("O*NET API key not configured (set ONET_API_KEY). Skipping.")
            return []
        prompt = (
            f"{_profile_summary(profile)}\n\n"
            "Generate O*NET occupation keywords to find roles with manual "
            "production workflows this operator could automate."
        )
        raw = llm.complete(prompt, system=_ONET_QUERY_SYSTEM)
        return [
            onet.build_keyword_search_url(line.strip())
            for line in raw.strip().splitlines()
            if line.strip()
        ]

    def fetch(
        self, scraper: Scraper, queries: list[str]
    ) -> list[SourceDocument]:
        api_key = get_api_key(self._config.onet)
        if not api_key:
            return []
        headers = onet.auth_header(api_key)
        headers["Accept"] = "application/json"

        docs: list[SourceDocument] = []
        for url in queries:
            result = scraper.fetch(url, extract_text=False, headers=headers)
            if not result.ok:
                logger.warning("O*NET search failed for %s: %s", url, result.error)
                continue
            try:
                data = json.loads(result.content)
            except (json.JSONDecodeError, TypeError):
                continue
            for occ in onet.parse_keyword_search(data):
                # Fetch tasks for this occupation
                tasks_url = onet.build_tasks_url(occ["soc_code"])
                tasks_result = scraper.fetch(tasks_url, extract_text=False, headers=headers)
                task_text = ""
                if tasks_result.ok:
                    try:
                        tasks_data = json.loads(tasks_result.content)
                        tasks = onet.parse_tasks(tasks_data)
                        task_text = "\n".join(
                            f"- {t['description']}" for t in tasks
                        )
                    except (json.JSONDecodeError, TypeError):
                        pass

                content = f"{occ['description']}\n\nKey tasks:\n{task_text}" if task_text else occ["description"]
                docs.append(
                    SourceDocument(
                        source=self.source_name,
                        url=f"https://www.onetonline.org/link/summary/{occ['soc_code']}",
                        title=f"{occ['title']} ({occ['soc_code']})",
                        content=content,
                        metadata={"soc_code": occ["soc_code"]},
                    )
                )
        return docs


# ---------------------------------------------------------------------------
# DEV.to
# ---------------------------------------------------------------------------

_DEVTO_QUERY_SYSTEM = (
    "You generate DEV.to search queries for market research. "
    "Given an operator's capabilities, produce 3-5 search queries that would "
    "find developer articles about manual, expensive, or repetitive workflows.\n"
    "Format: one search query per line, no extra text.\n"
    "Focus on automation pain points, workflow complaints, and manual processes."
)


class DevToMinerAdapter:
    """Fetches developer articles from DEV.to."""

    source_name = "devto"

    def make_queries(self, profile: OperatorProfile) -> list[str]:
        prompt = (
            f"{_profile_summary(profile)}\n\n"
            "Generate DEV.to search queries to find articles about manual "
            "production workflows this operator could automate."
        )
        raw = llm.complete(prompt, system=_DEVTO_QUERY_SYSTEM)
        queries = [line.strip() for line in raw.strip().splitlines() if line.strip()]
        return [devto.build_search_url(query=q) for q in queries]

    def fetch(
        self, scraper: Scraper, queries: list[str]
    ) -> list[SourceDocument]:
        docs: list[SourceDocument] = []
        for url in queries:
            result = scraper.fetch(url, extract_text=False)
            if not result.ok:
                logger.warning("DEV.to fetch failed for %s: %s", url, result.error)
                continue
            try:
                data = json.loads(result.content)
            except (json.JSONDecodeError, TypeError):
                logger.warning("DEV.to response not valid JSON for %s", url)
                continue
            for article in devto.parse_articles_response(data):
                docs.append(
                    SourceDocument(
                        source=self.source_name,
                        url=article["url"],
                        title=article["title"],
                        content=article["description"],
                        metadata={
                            "tags": article["tags"],
                            "reactions": article["reactions"],
                        },
                    )
                )
        return docs
