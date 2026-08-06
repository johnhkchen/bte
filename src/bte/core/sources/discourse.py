"""Discourse forum URL builder and response parser.

Works with any public Discourse instance (Make, n8n, etc.).
Rate limit: ~200 req/min per instance.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import quote_plus


def build_search_url(base_url: str, query: str) -> str:
    """Build a Discourse search API URL.

    Args:
        base_url: Instance base URL, e.g. ``https://community.make.com``.
        query: Free-text search query.
    """
    base = base_url.rstrip("/")
    return f"{base}/search.json?q={quote_plus(query)}"


def build_topic_url(base_url: str, topic_id: int) -> str:
    """Build a Discourse topic detail URL (JSON).

    Args:
        base_url: Instance base URL.
        topic_id: Numeric topic ID.
    """
    base = base_url.rstrip("/")
    return f"{base}/t/{topic_id}.json"


def parse_search_response(
    raw: dict[str, Any],
    base_url: str,
) -> list[dict[str, Any]]:
    """Parse a Discourse search response.

    Returns a list of dicts with keys: title, url, blurb, category.
    """
    base = base_url.rstrip("/")
    results: list[dict[str, Any]] = []
    for topic in raw.get("topics", []):
        title = topic.get("title") or ""
        if not title:
            continue
        topic_id = topic.get("id", "")
        slug = topic.get("slug", "")
        results.append({
            "title": title,
            "url": f"{base}/t/{slug}/{topic_id}" if slug else f"{base}/t/{topic_id}",
            "blurb": topic.get("blurb") or topic.get("excerpt") or "",
            "category": topic.get("category_id", ""),
        })
    return results
