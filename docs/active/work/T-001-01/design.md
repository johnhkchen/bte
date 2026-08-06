# Design: T-001-01 Scraping Infrastructure

## 1. Overall Approach

A single module `src/bte/core/scraper.py` providing a `Scraper` class that wraps httpx with rate limiting, robots.txt compliance, retry logic, response caching, and HTML extraction. Callers get a high-level interface; all HTTP concerns are internal.

### Why a class, not module-level functions

The existing core modules (db.py, llm.py) use module-level functions. However, the scraper has significant per-instance state: rate limiter state per domain, robots.txt cache, response cache, httpx client with connection pooling. A class is the natural container. The alternative — module globals or passing state dicts through every function — would be worse.

The class will be lightweight: construct with config, call `fetch()`, done. No deep inheritance or plugin system.

## 2. Decision: Result Type

**Options considered:**

A. **Pydantic result model** — `ScrapeResult` with `ok: bool`, `content`, `error`, `metadata`. Callers check `result.ok`.
B. **Raise custom exceptions** — `ScraperError` hierarchy. Callers use try/except.
C. **Return tuple** — `(content | None, error | None)`. Go-style.

**Decision: Option A — Pydantic result model.**

Rationale: Aligns with the Pydantic-everywhere pattern in the codebase. A `ScrapeResult` model carries structured metadata (url, status_code, content_type, retrieved_at, cached) alongside the content. Custom exceptions would work but lose metadata on the error path. Tuples are untyped.

```
ScrapeResult:
  url: str
  ok: bool
  status_code: int | None
  content: str              # extracted text if ok, empty if not
  raw_html: str | None      # original HTML, stored only if requested
  error: str | None         # human-readable error description
  retrieved_at: datetime
  cached: bool              # whether this came from cache
```

## 3. Decision: Rate Limiter

**Options considered:**

A. **Token bucket** — smooth rate, good for sustained scraping.
B. **Sliding window** — tracks actual request timestamps, exact compliance.
C. **Simple sleep** — `time.sleep(1/rate)` before each request.

**Decision: Option C — Simple per-domain delay with `time.sleep()`.**

Rationale: The scraper is synchronous and single-threaded. Token bucket and sliding window are designed for concurrent access. With sync execution, a simple minimum-interval-between-requests achieves the same effect with zero complexity. Store `last_request_time` per domain, compute `needed_delay = interval - elapsed`, sleep if positive.

Default: 1 request per second per domain. Configurable via a `dict[str, float]` mapping domain → minimum interval in seconds.

**Rejected:** Token bucket — overengineered for sync single-threaded use. Sliding window — same issue, plus memory overhead for timestamp lists.

## 4. Decision: robots.txt Handling

**Implementation:** Use `urllib.robotparser.RobotFileParser` from stdlib.

**Cache strategy:** In-memory dict mapping domain → `(RobotFileParser, fetched_at)`. TTL: 24 hours (robots.txt changes infrequently). On cache miss or expiry, fetch `{scheme}://{domain}/robots.txt` via the httpx client (bypassing rate limiter for this meta-request).

**Failure policy: Fail-open.** If robots.txt fetch fails (404, timeout, error), assume allowed. Rationale: many sites don't have robots.txt (404 is the norm for small sites). A fetch error shouldn't block all scraping for that domain. Log a warning.

**User-Agent for robots.txt:** Use `BTE/1.0` as the identifier. Check `can_fetch("BTE/1.0", url)` and also check `can_fetch("*", url)` — respect whichever is more restrictive.

**Rejected alternatives:**
- Fail-closed (deny on robots.txt error) — too aggressive, breaks on 404s
- Third-party robots.txt libraries — unnecessary, stdlib handles RFC 9309

## 5. Decision: Retry with Backoff

**Strategy:** Retry on transient failures: HTTP 429, 5xx status codes, and connection/timeout errors. Use exponential backoff: `base * 2^attempt` seconds with jitter.

**Parameters:**
- `max_retries: int = 3`
- `base_delay: float = 1.0` (seconds)
- Jitter: uniform random `[0, base_delay)` added to each delay
- 429 with `Retry-After` header: respect it (sleep for that duration)

**Not retried:** 4xx (except 429), DNS resolution failures, SSL errors. These indicate permanent problems.

**Implementation:** Simple loop in the fetch method. No external retry library.

**Rejected:**
- tenacity library — external dependency, not needed for a simple loop
- Fixed delay — doesn't adapt to server pressure
- No jitter — can cause thundering herd if multiple fetches retry simultaneously

## 6. Decision: Response Cache

**Options considered:**

A. **SQLite table** — consistent with db.py pattern, persists across runs.
B. **Filesystem** — one file per cached response, simple.
C. **In-memory dict** — simplest, lost between runs.

**Decision: Option A — SQLite table in the BTE database.**

Rationale: The project is local-first SQLite. Adding a `scrape_cache` table is consistent. Cache persists across runs (important — avoid re-fetching data during multi-session work). The db.py module already handles connection management.

**Schema:**
```sql
CREATE TABLE IF NOT EXISTS scrape_cache (
    url TEXT PRIMARY KEY,
    content TEXT NOT NULL,
    content_type TEXT,
    status_code INTEGER,
    fetched_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);
```

**TTL:** Default 1 hour. Configurable per-call via `cache_ttl` parameter. Set to 0 to bypass cache.

**Cache key:** Normalized URL (lowercase scheme+host, sorted query params).

**Rejected:**
- Filesystem — adds another storage mechanism, harder to query/expire
- In-memory — lost between runs, forces unnecessary re-fetching

## 7. Decision: HTML → Text Extraction

**Approach:** BeautifulSoup4 with `html.parser` (stdlib, no lxml dependency).

**Extraction strategy:**
1. If `<article>` tag exists, extract from it (most content sites use this)
2. Else if `<main>` tag exists, extract from it
3. Else extract from `<body>`
4. Remove: `<script>`, `<style>`, `<nav>`, `<header>`, `<footer>`, `<aside>`, `<form>`
5. Get text via `soup.get_text(separator="\n", strip=True)`
6. Collapse multiple blank lines

**Return:** Plain text. No structure preservation. Modules that need HTML can access `raw_html` from ScrapeResult if requested.

**Rejected:**
- Readability-style algorithms (mozilla/readability) — external dependency, overkill
- Preserving markdown structure — adds complexity, modules don't need it yet
- Custom per-site extractors — belongs in modules (T-001-03/04), not infrastructure

## 8. Decision: Scraper API Surface

```python
class Scraper:
    def __init__(
        self,
        db_path: Path = DEFAULT_DB_PATH,
        rate_limits: dict[str, float] | None = None,  # domain → min interval
        default_rate_limit: float = 1.0,               # seconds between requests
        user_agent: str = "BTE/1.0",
        timeout: float = 30.0,
        max_retries: int = 3,
        default_cache_ttl: int = 3600,                 # seconds
    ): ...

    def fetch(self, url: str, *, cache_ttl: int | None = None, extract_text: bool = True) -> ScrapeResult: ...
    def close(self) -> None: ...
```

`fetch()` is the single entry point. It:
1. Normalizes the URL
2. Checks cache (if TTL > 0)
3. Checks robots.txt
4. Applies rate limiting
5. Makes the HTTP request with retry
6. Extracts text (if `extract_text=True`)
7. Caches the response
8. Returns `ScrapeResult`

Context manager support (`__enter__`/`__exit__`) for automatic cleanup.

**Why not separate fetch/extract functions:** Callers don't want to think about steps. One call, one result. The `extract_text=False` flag covers the rare case where a caller wants raw HTML.

## 9. Decision: Testing Strategy

**Unit tests, no network calls.** All HTTP interactions mocked via `httpx.MockTransport` or by injecting a mock client.

**Test coverage:**
- Rate limiting: verify delay between requests to same domain
- robots.txt: verify blocked URLs return error result, allowed URLs proceed
- Retry: verify retry on 429/5xx, no retry on 4xx, backoff timing
- Cache: verify cache hit returns stored data, cache miss fetches, TTL expiry
- HTML extraction: verify tag stripping, text extraction from article/main/body
- Error handling: verify ScrapeResult.ok=False with clear error messages

**Not tested:** actual network connectivity (integration tests deferred).

## 10. Rejected Alternatives

**async httpx:** The codebase is sync. Adding async for one module creates impedance mismatch. Can migrate later if needed.

**Scrapy framework:** Massive dependency, opaque pipeline architecture, designed for crawling not targeted fetching. Wrong tool.

**requests library:** httpx is already declared and is the modern replacement. No reason to add requests.

**Separate cache service (Redis, etc.):** Violates local-first architecture. SQLite is sufficient.

## Summary of Decisions

| Decision              | Choice                           | Key Reason                        |
|-----------------------|----------------------------------|-----------------------------------|
| Result type           | Pydantic `ScrapeResult`          | Consistent with codebase patterns |
| Rate limiter          | Simple per-domain sleep          | Sync/single-threaded, minimal     |
| robots.txt            | stdlib robotparser, fail-open    | No external deps, pragmatic       |
| Retry                 | Exponential backoff with jitter  | Standard, handles 429/5xx         |
| Cache                 | SQLite table with TTL            | Persists across runs, consistent  |
| HTML extraction       | BeautifulSoup strip-and-extract  | Already a dependency, sufficient  |
| API surface           | `Scraper` class with `fetch()`   | Clean single entry point          |
| Testing               | Unit tests with mocked HTTP      | Fast, reliable, no network        |
