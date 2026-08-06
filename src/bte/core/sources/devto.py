"""DEV.to (Forem) API URL builder and response parser.

API docs: https://developers.forem.com/api/v1
No authentication required for public endpoints.  Rate limit: 3 req/s.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import quote_plus, urlencode


def build_search_url(
    *,
    tag: str | None = None,
    query: str | None = None,
    per_page: int = 25,
) -> str:
    """Build a DEV.to articles listing URL.

    Args:
        tag: Filter by a single tag.
        query: Free-text search (uses /articles?search=...).
        per_page: Results per page (max 1000).

    At least one of ``tag`` or ``query`` should be provided.
    """
    params: dict[str, str | int] = {"per_page": per_page}
    if tag:
        params["tag"] = tag
    if query:
        # DEV.to doesn't have a proper search endpoint on /articles,
        # but we can use the /articles endpoint with a state filter.
        # The actual search endpoint is /search/feed_content.
        pass

    # If we have a query, use the search-style endpoint
    if query:
        return (
            f"https://dev.to/search/feed_content?"
            f"per_page={per_page}&search_fields={quote_plus(query)}"
            f"&class_name=Article"
        )

    return f"https://dev.to/api/articles?{urlencode(params)}"


def parse_articles_response(raw: list[dict[str, Any]] | dict[str, Any]) -> list[dict[str, Any]]:
    """Parse a DEV.to articles listing response.

    Handles both ``/api/articles`` (returns list) and ``/search/feed_content``
    (returns ``{"result": [...]}``) formats.

    Returns a list of dicts with keys: title, url, description, tags, reactions.
    """
    # Normalize to list of article dicts
    if isinstance(raw, dict):
        items = raw.get("result", [])
    else:
        items = raw

    articles: list[dict[str, Any]] = []
    for item in items:
        title = item.get("title") or ""
        if not title:
            continue
        # Search endpoint uses "path", articles endpoint uses "url"
        url = item.get("url") or ""
        if not url:
            path = item.get("path") or ""
            if path:
                url = f"https://dev.to{path}"
        articles.append({
            "title": title,
            "url": url,
            "description": item.get("description") or "",
            "tags": _extract_tags(item),
            "reactions": item.get("public_reactions_count", 0) or item.get("positive_reactions_count", 0),
        })
    return articles


def _extract_tags(item: dict[str, Any]) -> list[str]:
    """Extract tags from either list format or comma-separated string."""
    tags = item.get("tag_list") or item.get("tags") or []
    if isinstance(tags, str):
        return [t.strip() for t in tags.split(",") if t.strip()]
    return list(tags)
