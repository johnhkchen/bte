# Plan: T-001-01 Scraping Infrastructure

## Implementation Steps

Each step is a committable unit. Tests are written alongside or immediately after the code they cover.

---

### Step 1: ScrapeResult model + URL utilities

**Create** `src/bte/core/scraper.py` with:
- Imports
- `ScrapeResult` Pydantic model
- `_normalize_url(url)` — lowercase scheme+host, sort query params
- `_get_domain(url)` — extract domain from URL

**Test:** `tests/test_scraper.py` with `TestScrapeResult` and `TestNormalizeUrl` classes.

**Verify:** `uv run pytest tests/test_scraper.py -v`

---

### Step 2: HTML text extraction

**Add** `_extract_text(html)` to `scraper.py`:
- Parse with BeautifulSoup `html.parser`
- Prefer `<article>` → `<main>` → `<body>`
- Remove script, style, nav, header, footer, aside, form tags
- Return cleaned text

**Test:** `TestExtractText` — verify tag stripping, content extraction from article/main/body, handling of malformed HTML, empty content.

**Verify:** `uv run pytest tests/test_scraper.py::TestExtractText -v`

---

### Step 3: Rate limiter

**Add** `_RateLimiter` class to `scraper.py`:
- `__init__(default_interval, overrides)` — stores config
- `wait(domain)` — computes elapsed since last request for domain, sleeps if needed
- Uses `time.monotonic()` for timing, `time.sleep()` for delays

**Test:** `TestRateLimiter` — mock `time.monotonic` and `time.sleep` to verify correct delay calculation without actual sleeps.

**Verify:** `uv run pytest tests/test_scraper.py::TestRateLimiter -v`

---

### Step 4: robots.txt checker

**Add** `_RobotsChecker` class to `scraper.py`:
- `__init__(client, user_agent)` — stores httpx client and user agent string
- `is_allowed(url)` — fetches and caches robots.txt per domain, checks with `urllib.robotparser`
- 24-hour TTL on robots.txt cache
- Fail-open on fetch errors (log warning, return True)

**Test:** `TestRobotsChecker` — mock httpx transport to return controlled robots.txt content. Test allowed, disallowed, missing robots.txt (404), fetch error, cache behavior.

**Verify:** `uv run pytest tests/test_scraper.py::TestRobotsChecker -v`

---

### Step 5: Response cache

**Modify** `src/bte/core/db.py` — append `scrape_cache` table to `_SCHEMA`.

**Add** `_ResponseCache` class to `scraper.py`:
- `__init__(db_path)` — opens SQLite connection, ensures table exists
- `get(url)` — lookup by normalized URL, check expiry, return ScrapeResult or None
- `put(url, result, ttl)` — store with computed expires_at
- `close()` — close connection

**Test:** `TestResponseCache` — use in-memory SQLite. Test cache miss, cache hit, TTL expiry (use mocked datetime), cache overwrite.

**Verify:** `uv run pytest tests/test_scraper.py::TestResponseCache -v`

---

### Step 6: Scraper class — core fetch with retry

**Add** `Scraper` class to `scraper.py`:
- Constructor: create httpx.Client, _RateLimiter, _RobotsChecker, _ResponseCache
- `fetch(url, *, cache_ttl, extract_text)` — full pipeline: cache check → robots check → rate limit → HTTP request with retry → extract text → cache store → return result
- Retry loop: exponential backoff with jitter on 429/5xx/timeouts
- Respect `Retry-After` header on 429
- `close()` — cleanup httpx client and cache connection
- `__enter__`/`__exit__` — context manager

Accept optional `_client` parameter in constructor for test injection.

**Test:** `TestScraperFetch` and `TestScraperRetry`:
- Successful fetch end-to-end (mocked HTTP)
- Cache hit skips HTTP
- robots.txt block returns error result
- Rate limiting delays between same-domain requests
- Retry on 429 with backoff
- Retry on 500 with backoff
- No retry on 404
- Max retries exceeded returns error
- Context manager cleanup

**Verify:** `uv run pytest tests/test_scraper.py -v`

---

### Step 7: Lint and final verification

- `uv run ruff check src/bte/core/scraper.py`
- `uv run ruff check tests/test_scraper.py`
- `uv run pytest tests/test_scraper.py -v` — full test suite passes
- `uv run pytest` — no regressions in existing tests

---

## Testing Strategy

| Component        | Test Approach                                    | Mocking                        |
|------------------|--------------------------------------------------|--------------------------------|
| ScrapeResult     | Direct construction, field validation            | None                           |
| URL utilities    | Input/output pairs                               | None                           |
| _extract_text    | HTML strings → expected text output              | None                           |
| _RateLimiter     | Verify sleep calls with correct durations        | time.monotonic, time.sleep     |
| _RobotsChecker   | Controlled robots.txt responses                  | httpx MockTransport            |
| _ResponseCache   | SQLite read/write/expiry                         | In-memory SQLite, mock time    |
| Scraper.fetch    | End-to-end with controlled HTTP responses        | httpx MockTransport            |
| Retry logic      | Status code sequences triggering retry/failure   | httpx MockTransport            |

## Acceptance Criteria Verification

After Step 7, verify each acceptance criterion:

- [x] `src/bte/core/scraper.py` exists with httpx wrapper → Step 6
- [x] Per-domain rate limiting → Step 3
- [x] robots.txt compliance → Step 4
- [x] Retry with exponential backoff → Step 6
- [x] Response caching with TTL → Step 5
- [x] HTML → text extraction → Step 2
- [x] Structured error handling (ScrapeResult) → Step 1
- [x] Unit tests for all components → Steps 1-6
- [x] No browser automation → not implemented (correct)
