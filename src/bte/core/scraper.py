"""Reusable scraping infrastructure for BTE.

Provides rate-limited, robots.txt-compliant HTTP fetching with retry,
caching, and HTML text extraction. Built on httpx and BeautifulSoup.
"""

from __future__ import annotations

import logging
import random
import sqlite3
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse, urlunparse, urlencode, parse_qs
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup
from pydantic import BaseModel, Field

from bte.core.db import DEFAULT_DB_PATH

logger = logging.getLogger(__name__)

DEFAULT_USER_AGENT = "BTE/1.0"
DEFAULT_TIMEOUT = 30.0
DEFAULT_RATE_LIMIT = 1.0  # seconds between requests per domain
DEFAULT_CACHE_TTL = 3600  # seconds
MAX_RETRIES = 3
BASE_RETRY_DELAY = 1.0
ROBOTS_TTL = 86400  # 24 hours

_REMOVE_TAGS = {"script", "style", "nav", "header", "footer", "aside", "form"}


class ScrapeResult(BaseModel):
    """Structured result from a scrape operation."""

    url: str
    ok: bool
    status_code: int | None = None
    content: str = ""
    raw_html: str | None = None
    error: str | None = None
    retrieved_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    cached: bool = False


def _normalize_url(url: str) -> str:
    """Normalize a URL: lowercase scheme+host, sort query params."""
    parsed = urlparse(url)
    scheme = parsed.scheme.lower()
    netloc = parsed.netloc.lower()
    path = parsed.path or "/"
    query_params = parse_qs(parsed.query, keep_blank_values=True)
    sorted_query = urlencode(sorted(query_params.items()), doseq=True)
    return urlunparse((scheme, netloc, path, parsed.params, sorted_query, ""))


def _get_domain(url: str) -> str:
    """Extract the domain (netloc) from a URL."""
    return urlparse(url).netloc.lower()


def _extract_text(html: str) -> str:
    """Extract readable text from HTML, stripping navigation and chrome."""
    soup = BeautifulSoup(html, "html.parser")

    # Find the best content container
    content = soup.find("article") or soup.find("main") or soup.find("body")
    if content is None:
        content = soup

    # Remove non-content tags
    for tag in content.find_all(_REMOVE_TAGS):
        tag.decompose()

    text = content.get_text(separator="\n", strip=True)

    # Collapse multiple blank lines
    lines = text.splitlines()
    result: list[str] = []
    prev_blank = False
    for line in lines:
        stripped = line.strip()
        if not stripped:
            if not prev_blank:
                result.append("")
            prev_blank = True
        else:
            result.append(stripped)
            prev_blank = False

    return "\n".join(result).strip()


class BudgetExhausted(Exception):
    """Raised when a domain's daily request budget is exhausted."""


class _RateLimiter:
    """Per-domain request throttling via simple sleep with optional daily budgets."""

    def __init__(
        self,
        default_interval: float = DEFAULT_RATE_LIMIT,
        overrides: dict[str, float] | None = None,
        daily_budgets: dict[str, int] | None = None,
    ) -> None:
        self._default_interval = default_interval
        self._overrides = overrides or {}
        self._daily_budgets = daily_budgets or {}
        self._last_request: dict[str, float] = {}
        # domain -> (count, date) — resets on new calendar day
        self._daily_counts: dict[str, tuple[int, date]] = {}

    def check_budget(self, domain: str) -> bool:
        """Return True if the domain still has daily budget remaining."""
        budget = self._daily_budgets.get(domain)
        if budget is None or budget <= 0:
            return True  # unlimited
        today = date.today()
        entry = self._daily_counts.get(domain)
        if entry is None or entry[1] != today:
            return True  # new day or first request
        return entry[0] < budget

    def _increment_budget(self, domain: str) -> None:
        """Record a request against the daily budget for a domain."""
        if domain not in self._daily_budgets:
            return
        today = date.today()
        entry = self._daily_counts.get(domain)
        if entry is None or entry[1] != today:
            self._daily_counts[domain] = (1, today)
        else:
            self._daily_counts[domain] = (entry[0] + 1, today)

    def wait(self, domain: str) -> None:
        """Sleep if needed to respect the rate limit for a domain.

        Raises BudgetExhausted if the daily budget is used up.
        """
        if not self.check_budget(domain):
            raise BudgetExhausted(
                f"Daily budget exhausted for {domain} "
                f"({self._daily_budgets[domain]} requests/day)"
            )

        interval = self._overrides.get(domain, self._default_interval)
        last = self._last_request.get(domain)
        if last is not None:
            elapsed = time.monotonic() - last
            needed = interval - elapsed
            if needed > 0:
                time.sleep(needed)
        self._last_request[domain] = time.monotonic()
        self._increment_budget(domain)


class _RobotsChecker:
    """robots.txt fetching, caching, and URL checking."""

    def __init__(self, client: httpx.Client, user_agent: str = DEFAULT_USER_AGENT) -> None:
        self._client = client
        self._user_agent = user_agent
        self._cache: dict[str, tuple[RobotFileParser, float]] = {}

    def is_allowed(self, url: str) -> bool:
        """Check if the URL is allowed by robots.txt. Fail-open on errors."""
        parsed = urlparse(url)
        domain = parsed.netloc.lower()
        robots_url = f"{parsed.scheme}://{domain}/robots.txt"

        parser = self._get_parser(domain, robots_url)
        if parser is None:
            return True

        return parser.can_fetch(self._user_agent, url)

    def _get_parser(self, domain: str, robots_url: str) -> RobotFileParser | None:
        """Get a cached or fresh RobotFileParser for the domain."""
        cached = self._cache.get(domain)
        if cached is not None:
            parser, fetched_at = cached
            if time.monotonic() - fetched_at < ROBOTS_TTL:
                return parser

        try:
            response = self._client.get(robots_url, follow_redirects=True)
            if response.status_code == 404:
                # No robots.txt — cache as None to indicate "allow all"
                self._cache[domain] = (None, time.monotonic())
                return None
            if response.status_code != 200:
                logger.warning("robots.txt fetch returned %d for %s", response.status_code, domain)
                return None
            parser = RobotFileParser()
            parser.parse(response.text.splitlines())
            self._cache[domain] = (parser, time.monotonic())
            return parser
        except httpx.HTTPError:
            logger.warning("Failed to fetch robots.txt for %s, allowing access", domain)
            return None


_CACHE_SCHEMA = """
CREATE TABLE IF NOT EXISTS scrape_cache (
    url TEXT PRIMARY KEY,
    content TEXT NOT NULL,
    content_type TEXT,
    status_code INTEGER,
    fetched_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);
"""


class _ResponseCache:
    """SQLite-backed response cache with TTL."""

    def __init__(self, db_path: Path | str = DEFAULT_DB_PATH) -> None:
        if str(db_path) == ":memory:":
            self._conn = sqlite3.connect(":memory:")
        else:
            path = Path(db_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            self._conn = sqlite3.connect(str(path))
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(_CACHE_SCHEMA)

    def get(self, url: str) -> ScrapeResult | None:
        """Look up a cached response. Returns None on miss or expiry."""
        normalized = _normalize_url(url)
        row = self._conn.execute(
            "SELECT * FROM scrape_cache WHERE url = ?", (normalized,)
        ).fetchone()
        if row is None:
            return None

        expires_at = datetime.fromisoformat(row["expires_at"])
        if datetime.now(timezone.utc) >= expires_at:
            self._conn.execute("DELETE FROM scrape_cache WHERE url = ?", (normalized,))
            self._conn.commit()
            return None

        return ScrapeResult(
            url=url,
            ok=True,
            status_code=row["status_code"],
            content=row["content"],
            retrieved_at=datetime.fromisoformat(row["fetched_at"]),
            cached=True,
        )

    def put(self, url: str, result: ScrapeResult, ttl: int) -> None:
        """Store a response in the cache with the given TTL in seconds."""
        normalized = _normalize_url(url)
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=ttl)
        self._conn.execute(
            "INSERT OR REPLACE INTO scrape_cache (url, content, content_type, status_code, "
            "fetched_at, expires_at) VALUES (?, ?, ?, ?, ?, ?)",
            (
                normalized,
                result.content,
                None,
                result.status_code,
                result.retrieved_at.isoformat(),
                expires_at.isoformat(),
            ),
        )
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()


class Scraper:
    """Reusable HTTP client with rate limiting, robots.txt, retry, and caching."""

    def __init__(
        self,
        db_path: Path | str = DEFAULT_DB_PATH,
        rate_limits: dict[str, float] | None = None,
        daily_budgets: dict[str, int] | None = None,
        default_rate_limit: float = DEFAULT_RATE_LIMIT,
        user_agent: str = DEFAULT_USER_AGENT,
        timeout: float = DEFAULT_TIMEOUT,
        max_retries: int = MAX_RETRIES,
        default_cache_ttl: int = DEFAULT_CACHE_TTL,
        *,
        _client: httpx.Client | None = None,
    ) -> None:
        self._user_agent = user_agent
        self._max_retries = max_retries
        self._default_cache_ttl = default_cache_ttl

        self._client = _client or httpx.Client(
            headers={"User-Agent": user_agent},
            timeout=timeout,
            follow_redirects=True,
        )
        self._owns_client = _client is None

        self._rate_limiter = _RateLimiter(default_rate_limit, rate_limits, daily_budgets)
        self._robots = _RobotsChecker(self._client, user_agent)
        self._cache = _ResponseCache(db_path)

    def fetch(
        self,
        url: str,
        *,
        cache_ttl: int | None = None,
        extract_text: bool = True,
        headers: dict[str, str] | None = None,
    ) -> ScrapeResult:
        """Fetch a URL with full pipeline: cache, robots, rate limit, retry, extract."""
        ttl = cache_ttl if cache_ttl is not None else self._default_cache_ttl

        # Validate URL
        parsed = urlparse(url)
        if not parsed.scheme or not parsed.netloc:
            return ScrapeResult(url=url, ok=False, error=f"Invalid URL: {url}")

        # Check cache
        if ttl > 0:
            cached = self._cache.get(url)
            if cached is not None:
                return cached

        # Check robots.txt
        if not self._robots.is_allowed(url):
            return ScrapeResult(url=url, ok=False, error=f"Blocked by robots.txt: {url}")

        # Rate limit + daily budget
        domain = _get_domain(url)
        try:
            self._rate_limiter.wait(domain)
        except BudgetExhausted as exc:
            return ScrapeResult(url=url, ok=False, error=str(exc))

        # Fetch with retry
        last_error: str | None = None
        last_status: int | None = None

        for attempt in range(self._max_retries + 1):
            try:
                response = self._client.get(url, headers=headers)
                last_status = response.status_code

                if response.status_code == 200:
                    raw_html = response.text
                    content = _extract_text(raw_html) if extract_text else raw_html
                    result = ScrapeResult(
                        url=url,
                        ok=True,
                        status_code=200,
                        content=content,
                        raw_html=raw_html if not extract_text else None,
                    )
                    if ttl > 0:
                        self._cache.put(url, result, ttl)
                    return result

                if response.status_code == 429 or response.status_code >= 500:
                    last_error = f"HTTP {response.status_code}"
                    if attempt < self._max_retries:
                        delay = self._retry_delay(attempt, response)
                        time.sleep(delay)
                        continue
                    break  # last attempt, fall through to max-retries return

                # Non-retryable error (4xx except 429)
                return ScrapeResult(
                    url=url,
                    ok=False,
                    status_code=response.status_code,
                    error=f"HTTP {response.status_code}",
                )

            except (httpx.TimeoutException, httpx.ConnectError, httpx.ReadError) as exc:
                last_error = f"Connection error: {exc}"
                if attempt < self._max_retries:
                    delay = self._retry_delay(attempt)
                    time.sleep(delay)
                    continue
                break  # last attempt, fall through to max-retries return

        return ScrapeResult(
            url=url,
            ok=False,
            status_code=last_status,
            error=f"Max retries exceeded: {last_error}",
        )

    def _retry_delay(self, attempt: int, response: httpx.Response | None = None) -> float:
        """Calculate retry delay with exponential backoff and jitter."""
        if response is not None and response.status_code == 429:
            retry_after = response.headers.get("retry-after")
            if retry_after:
                try:
                    return float(retry_after)
                except ValueError:
                    pass

        delay = BASE_RETRY_DELAY * (2**attempt)
        jitter = random.uniform(0, BASE_RETRY_DELAY)
        return delay + jitter

    def close(self) -> None:
        """Clean up resources."""
        if self._owns_client:
            self._client.close()
        self._cache.close()

    def __enter__(self) -> Scraper:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()
