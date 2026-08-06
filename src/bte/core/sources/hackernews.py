"""Hacker News (Algolia API) URL builder and response parser.

API docs: https://hn.algolia.com/api
No authentication required.  Be polite (~0.5 req/s).
"""

from __future__ import annotations

from typing import Any
from urllib.parse import quote_plus


def build_search_url(
    query: str,
    *,
    tags: str = "story",
    hits_per_page: int = 20,
) -> str:
    """Build an Algolia HN search URL.

    Args:
        query: Free-text search query.
        tags: Algolia tag filter (e.g. "story", "ask_hn", "show_hn").
        hits_per_page: Max results per page (max 1000).
    """
    q = quote_plus(query)
    return (
        f"https://hn.algolia.com/api/v1/search?query={q}"
        f"&tags={tags}&hitsPerPage={hits_per_page}"
    )


def parse_algolia_response(raw: dict[str, Any]) -> list[dict[str, Any]]:
    """Extract story data from an Algolia search response.

    Returns a list of dicts with keys: title, url, points, story_text, objectID.
    """
    results: list[dict[str, Any]] = []
    for hit in raw.get("hits", []):
        title = hit.get("title") or ""
        if not title:
            continue
        results.append({
            "title": title,
            "url": f"https://news.ycombinator.com/item?id={hit.get('objectID', '')}",
            "points": hit.get("points", 0),
            "story_text": hit.get("story_text") or "",
            "objectID": hit.get("objectID", ""),
        })
    return results
