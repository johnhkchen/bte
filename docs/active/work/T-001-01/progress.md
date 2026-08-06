# Progress: T-001-01 Scraping Infrastructure

## Completed

### Step 1: ScrapeResult model + URL utilities
- `ScrapeResult` Pydantic model with ok/error/cached/retrieved_at fields
- `_normalize_url()` — lowercase scheme+host, sort query params
- `_get_domain()` — extract domain from URL
- Tests: 8 passing (TestNormalizeUrl, TestGetDomain, TestScrapeResult)

### Step 2: HTML text extraction
- `_extract_text()` with BeautifulSoup html.parser
- Prefers `<article>` → `<main>` → `<body>`
- Removes script, style, nav, header, footer, aside, form
- Collapses blank lines
- Tests: 8 passing (TestExtractText)

### Step 3: Rate limiter
- `_RateLimiter` class with per-domain configurable intervals
- Uses `time.monotonic()` + `time.sleep()` for delay
- Tests: 4 passing (TestRateLimiter)

### Step 4: robots.txt checker
- `_RobotsChecker` with stdlib `urllib.robotparser`
- Caches per domain with 24h TTL
- Fail-open on fetch errors (404, 5xx, connection errors)
- Fixed: default RobotFileParser returns False for can_fetch — cache None for 404
- Fixed: RFC 9309 user-agent matching uses product token (before /)
- Tests: 6 passing (TestRobotsChecker)

### Step 5: Response cache
- `_ResponseCache` with SQLite-backed storage
- TTL-based expiry with automatic cleanup on read
- Added `scrape_cache` table to both `db.py` _SCHEMA and scraper's own schema
- Tests: 4 passing (TestResponseCache)

### Step 6: Scraper class with fetch + retry
- `Scraper` class composing all components
- Full fetch pipeline: validate → cache → robots → rate limit → HTTP → extract → cache → return
- Exponential backoff with jitter on 429/5xx/timeouts
- Respects Retry-After header on 429
- Context manager support
- `_client` injection for testing
- Fixed: retry loop `break` on last attempt to reach "Max retries" return
- Tests: 12 passing (TestScraperFetch, TestScraperRetry)

### Step 7: Lint and verification
- ruff check passes with no errors
- Full test suite: 45 tests, all passing
- No regressions

## Bugs Found and Fixed During Implementation

1. **Default RobotFileParser.can_fetch() returns False** — Python 3.13's robotparser returns False on an uninitialized parser. Fixed by caching `None` for 404 responses instead of a default parser.

2. **RFC 9309 user-agent matching** — Python 3.13's robotparser extracts the product token (before `/`) for matching. `User-agent: BTE/1.0` in robots.txt doesn't match query for `BTE/1.0` because the product token is `BTE`. Tests updated to use `User-agent: BTE` (correct per RFC 9309).

3. **Retry loop exit on last attempt** — When the final retry attempt received a retryable error (429/5xx), the code fell through to the "non-retryable error" return instead of "max retries exceeded". Fixed with explicit `break` on last attempt.

## Files Created/Modified

- `src/bte/core/scraper.py` (new — 268 lines)
- `tests/test_scraper.py` (new — 362 lines)
- `src/bte/core/db.py` (modified — added scrape_cache table to schema)

## Acceptance Criteria Status

- [x] Reusable HTTP client wrapper in `src/bte/core/scraper.py` built on httpx
- [x] Configurable per-domain rate limiting (requests per second/minute)
- [x] robots.txt fetching and respect (cache robots.txt per domain, check before requests)
- [x] Retry with exponential backoff on transient failures (429, 5xx, timeouts)
- [x] Response caching with configurable TTL (avoid re-fetching unchanged content)
- [x] HTML → text extraction using BeautifulSoup (strip nav/chrome, keep content)
- [x] Structured error handling — callers get clear success/failure, not raw exceptions
- [x] Unit tests covering rate limiting, robots.txt blocking, retry behavior, caching
- [x] No browser automation yet (Playwright deferred until a source requires JS rendering)
