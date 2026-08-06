# Structure: T-001-01 Scraping Infrastructure

## 1. Files Created

### `src/bte/core/scraper.py` (new — main implementation)

Contains all scraping infrastructure. Single file, no sub-package.

**Public interface:**

```python
class ScrapeResult(BaseModel):
    """Structured result from a scrape operation."""
    url: str
    ok: bool
    status_code: int | None = None
    content: str = ""
    raw_html: str | None = None
    error: str | None = None
    retrieved_at: datetime
    cached: bool = False

class Scraper:
    """Reusable HTTP client with rate limiting, robots.txt, retry, caching."""

    def __init__(
        self,
        db_path: Path = DEFAULT_DB_PATH,
        rate_limits: dict[str, float] | None = None,
        default_rate_limit: float = 1.0,
        user_agent: str = "BTE/1.0",
        timeout: float = 30.0,
        max_retries: int = 3,
        default_cache_ttl: int = 3600,
    ) -> None: ...

    def fetch(
        self,
        url: str,
        *,
        cache_ttl: int | None = None,
        extract_text: bool = True,
    ) -> ScrapeResult: ...

    def close(self) -> None: ...
    def __enter__(self) -> Scraper: ...
    def __exit__(self, *args) -> None: ...
```

**Internal components (private, within the same file):**

```python
def _normalize_url(url: str) -> str: ...
def _get_domain(url: str) -> str: ...
def _extract_text(html: str) -> str: ...

class _RateLimiter:
    """Per-domain request throttling."""
    def __init__(self, default_interval: float, overrides: dict[str, float]): ...
    def wait(self, domain: str) -> None: ...

class _RobotsChecker:
    """robots.txt fetching, caching, and URL checking."""
    def __init__(self, client: httpx.Client, user_agent: str): ...
    def is_allowed(self, url: str) -> bool: ...

class _ResponseCache:
    """SQLite-backed response cache with TTL."""
    def __init__(self, db_path: Path): ...
    def get(self, url: str) -> ScrapeResult | None: ...
    def put(self, url: str, result: ScrapeResult, ttl: int) -> None: ...
```

### `tests/test_scraper.py` (new — unit tests)

All tests use mocked HTTP (no network). Structure:

```python
class TestScrapeResult:          # result model construction, ok/error states
class TestNormalizeUrl:           # URL normalization edge cases
class TestExtractText:            # HTML → text extraction logic
class TestRateLimiter:            # per-domain throttling behavior
class TestRobotsChecker:          # robots.txt allow/deny/cache/failure
class TestResponseCache:          # SQLite cache get/put/TTL expiry
class TestScraperFetch:           # integration of all components via fetch()
class TestScraperRetry:           # retry behavior on 429, 5xx, timeouts
```

## 2. Files Modified

### `src/bte/core/db.py` (minor modification)

Add the `scrape_cache` table to `_SCHEMA`:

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

This is appended to the existing `_SCHEMA` string. No changes to existing functions.

## 3. Files NOT Modified

- `src/bte/core/models.py` — `ScrapeResult` lives in scraper.py, not models.py. It's scraper-specific, not a cross-module data contract.
- `src/bte/core/config.py` — no scraper config in BTEConfig yet. Scraper takes config via constructor. If global scraper config is needed later, it can be added then.
- `src/bte/core/llm.py` — no interaction with scraper.
- `src/bte/cli/main.py` — no CLI commands for scraper yet.
- `pyproject.toml` — all dependencies already declared.

## 4. Module Boundaries

### What scraper.py owns
- HTTP request execution (httpx client lifecycle)
- Per-domain rate limiting state
- robots.txt fetching, parsing, caching
- Retry logic with backoff
- Response caching (SQLite reads/writes)
- HTML → text extraction
- URL normalization

### What scraper.py does NOT own
- Source-specific parsing (job posting extraction, Reddit thread parsing) — belongs in modules
- Scheduling / periodic fetching — separate concern
- Authentication / API keys for specific services — modules handle this
- Browser automation — explicitly deferred

### Dependency Direction

```
modules/workflow_miner ──→ core/scraper ──→ core/db (cache table)
modules/customer_discovery ──→ core/scraper ──→ httpx (HTTP)
                                           ──→ bs4 (HTML parsing)
                                           ──→ urllib.robotparser (robots.txt)
```

Scraper depends on: db.py (for cache storage), httpx, beautifulsoup4, stdlib.
Scraper does NOT depend on: models.py, config.py, llm.py, any module.

## 5. Internal Organization of scraper.py

Order of definitions in the file:

1. **Imports** — stdlib, httpx, bs4, pydantic, internal (db)
2. **Constants** — DEFAULT_USER_AGENT, DEFAULT_TIMEOUT, DEFAULT_RATE_LIMIT, etc.
3. **ScrapeResult** — Pydantic model (public)
4. **_normalize_url / _get_domain** — utility functions (private)
5. **_extract_text** — HTML → text (private)
6. **_RateLimiter** — per-domain throttling (private class)
7. **_RobotsChecker** — robots.txt handling (private class)
8. **_ResponseCache** — SQLite cache (private class)
9. **Scraper** — main public class, composes the above

Each internal component is testable independently (tests access them via module import).

## 6. Data Flow Through fetch()

```
fetch(url)
  │
  ├─ normalize URL
  ├─ check _ResponseCache → hit? return cached ScrapeResult
  ├─ check _RobotsChecker → blocked? return ScrapeResult(ok=False, error="blocked by robots.txt")
  ├─ _RateLimiter.wait(domain)
  ├─ httpx request (with retry loop)
  │   ├─ success → extract text → cache → return ScrapeResult(ok=True)
  │   ├─ transient error (429/5xx/timeout) → backoff → retry
  │   └─ permanent error (4xx/DNS/SSL) → return ScrapeResult(ok=False)
  └─ max retries exceeded → return ScrapeResult(ok=False, error="max retries exceeded")
```

## 7. Test Infrastructure

Tests use `pytest`. No new test dependencies needed.

**Mocking strategy:**
- `_RobotsChecker` tests: inject an httpx client with `MockTransport` that returns controlled robots.txt content
- `_ResponseCache` tests: use an in-memory SQLite database (`:memory:`)
- `Scraper.fetch()` tests: inject a mock httpx client via constructor parameter (add `_client` kwarg for test injection)
- `_RateLimiter` tests: mock `time.sleep` and `time.monotonic` to verify timing logic without actual delays

**Test isolation:** Each test creates its own Scraper/component instance. No shared state between tests.

## 8. Error Categories

| Error                      | ScrapeResult fields                                  |
|----------------------------|------------------------------------------------------|
| robots.txt blocked         | ok=False, error="Blocked by robots.txt: {url}"       |
| HTTP 4xx (not 429)         | ok=False, status_code=N, error="HTTP {N}: {reason}"  |
| Max retries on 429/5xx     | ok=False, status_code=N, error="Max retries exceeded" |
| Connection/timeout error   | ok=False, error="Connection error: {details}"         |
| Invalid URL                | ok=False, error="Invalid URL: {url}"                  |
| Successful fetch           | ok=True, status_code=200, content=extracted_text      |
| Cache hit                  | ok=True, cached=True, content=cached_text             |
