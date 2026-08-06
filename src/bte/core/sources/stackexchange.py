"""StackExchange API URL builder and response parser.

API docs: https://api.stackexchange.com/docs
Optional free key (register at stackapps.com) raises daily quota from 300 to 10 000.
"""

from __future__ import annotations

from html import unescape
from typing import Any
from urllib.parse import urlencode


def build_search_url(
    query: str,
    site: str = "stackoverflow",
    *,
    api_key: str | None = None,
    page_size: int = 25,
) -> str:
    """Build a StackExchange ``/search/advanced`` API URL.

    Args:
        query: Free-text search query.
        site: SE site name (e.g. "stackoverflow", "superuser", "photo").
        api_key: Optional API key for higher quotas.
        page_size: Results per page (max 100).
    """
    params: dict[str, str | int] = {
        "q": query,
        "site": site,
        "sort": "relevance",
        "filter": "withbody",
        "pagesize": page_size,
    }
    if api_key:
        params["key"] = api_key
    return f"https://api.stackexchange.com/2.3/search/advanced?{urlencode(params)}"


def parse_response(raw: dict[str, Any]) -> list[dict[str, Any]]:
    """Parse a StackExchange API response into question data.

    Returns a list of dicts with keys: title, content, url, score, tags.
    """
    questions: list[dict[str, Any]] = []
    for item in raw.get("items", []):
        title = unescape(item.get("title", ""))
        body = item.get("body", "")
        answers = item.get("answers", [])
        answer_texts = [a.get("body", "") for a in answers[:3]]
        content_parts = [body] + answer_texts
        questions.append({
            "title": title,
            "content": "\n---\n".join(p for p in content_parts if p),
            "url": item.get("link", ""),
            "score": item.get("score", 0),
            "tags": item.get("tags", []),
        })
    return questions
