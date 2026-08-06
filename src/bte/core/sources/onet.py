"""O*NET Web Services API URL builder and response parser.

API docs: https://services.onetcenter.org/reference/
Free API key required (register at services.onetcenter.org).
Auth: HTTP Basic with API key as username, empty password.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import quote_plus


_BASE_URL = "https://services.onetcenter.org/ws"


def build_keyword_search_url(keyword: str) -> str:
    """Build an O*NET keyword search URL.

    Args:
        keyword: Occupation search keyword.
    """
    return f"{_BASE_URL}/online/search?keyword={quote_plus(keyword)}"


def build_tasks_url(soc_code: str) -> str:
    """Build a URL to fetch tasks for a specific occupation.

    Args:
        soc_code: O*NET SOC code (e.g. "15-1252.00").
    """
    return f"{_BASE_URL}/online/occupations/{quote_plus(soc_code)}/summary/tasks"


def auth_header(api_key: str) -> dict[str, str]:
    """Build the HTTP Basic Auth header for O*NET API.

    The API uses the key as username with an empty password.
    """
    import base64

    credentials = base64.b64encode(f"{api_key}:".encode()).decode()
    return {"Authorization": f"Basic {credentials}"}


def parse_keyword_search(raw: dict[str, Any]) -> list[dict[str, Any]]:
    """Parse an O*NET keyword search response.

    Returns a list of dicts with keys: soc_code, title, description.
    """
    results: list[dict[str, Any]] = []
    for item in raw.get("occupation", []):
        code = item.get("code") or ""
        title = item.get("title") or ""
        if not code or not title:
            continue
        results.append({
            "soc_code": code,
            "title": title,
            "description": item.get("tags", {}).get("short_description", ""),
        })
    return results


def parse_tasks(raw: dict[str, Any]) -> list[dict[str, Any]]:
    """Parse an O*NET tasks response.

    Returns a list of dicts with keys: description, importance, relevance.
    """
    tasks: list[dict[str, Any]] = []
    for item in raw.get("task", []):
        desc = item.get("name") or item.get("description") or ""
        if not desc:
            continue
        # Score data may be nested under "score"
        score = item.get("score", {})
        tasks.append({
            "description": desc,
            "importance": score.get("value", 0),
            "relevance": item.get("relevance", 0),
        })
    return tasks
