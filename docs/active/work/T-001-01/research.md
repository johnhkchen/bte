# Research: T-001-01 Scraping Infrastructure

## 1. Current Codebase State

### Source Layout

```
src/bte/
  __init__.py              (empty)
  cli/main.py              (82 lines — Click CLI, status/init commands)
  core/
    config.py              (48 lines — OperatorProfile, BTEConfig, ~/.bte/config.json)
    db.py                  (101 lines — SQLite layer, JSON blob storage, WAL mode)
    llm.py                 (73 lines — Anthropic API wrapper, structured extraction)
    models.py              (237 lines — Pydantic v2 data contracts)
  modules/                 (10 packages, all stubs — no logic yet)
```

No scraping code exists. `src/bte/core/scraper.py` is a clean-slate creation.

### Dependencies Declared (pyproject.toml)

| Package        | Version Installed | Role                   |
|---------------|-------------------|------------------------|
| httpx          | 0.28.1           | HTTP client            |
| beautifulsoup4 | 4.14.3           | HTML parsing           |
| pydantic       | 2.12.5           | Data contracts         |
| click          | 8.3.1            | CLI framework          |
| anthropic      | 0.79.0           | LLM API                |

All dependencies needed for scraping are already available. No new packages required.

## 2. Established Patterns

### Error Handling
- `llm.py`: no internal retry or error handling — delegates to caller
- `db.py`: relies on sqlite3 exceptions propagating
- Pattern: caller-responsibility, no global error suppression

### Sync vs Async
- Entire codebase is synchronous
- httpx supports both; sync aligns with current architecture

### Code Organization
- `core/` uses module-level functions, not classes (db.py, llm.py)
- `config.py` uses Pydantic BaseModel for structured config
- Dependency injection via function arguments (e.g., `conn` passed to db functions)

### Type Conventions
- Python 3.12+ syntax: `str | None`, `[T: BaseModel]`
- Pydantic Field() for defaults and documentation
- Enums for constrained values (status, stage, source types)

### Data Storage
- SQLite with WAL journaling, foreign keys enabled
- JSON blob per model row: `(id TEXT PRIMARY KEY, data TEXT)`
- Round-trip: `model.model_dump_json()` → store → `model_class.model_validate_json()` → load

### Evidence Model (models.py)
```python
class Evidence(BaseModel):
    source: str           # "upwork", "reddit", "indeed"
    url: str | None = None
    quote: str
    retrieved_at: datetime = Field(default_factory=datetime.now)
```

Every scraped result must produce Evidence objects. The `retrieved_at` field enables cache-freshness reasoning downstream.

## 3. Specification Requirements

### Data Sources to Support (spec 4.1, 4.2)

**Workflow Miner sources:** Indeed, LinkedIn, Glassdoor, Upwork, Fiverr, 99designs, SaaS pricing pages, industry forums, Reddit, trade publications, Bureau of Labor Statistics.

**Customer Discovery sources:** subreddits, StackExchange, Facebook groups, Quora, Slack/Discord, G2, Capterra, Trustpilot, YouTube comments, Twitter/X, niche blogs.

### Ethical/Legal Constraints (spec section 10)
- Rate limiting: configurable per domain
- robots.txt: fetch, cache, check before every request
- Public data only — no login, no account impersonation
- Respectful defaults (conservative rate limits)

### Explicitly Deferred
- Playwright/browser automation (until a source requires JS rendering)
- Source-specific adapters (belong in T-001-03 and T-001-04, not T-001-01)

## 4. Integration Points

### Who Consumes scraper.py

| Consumer                  | Ticket   | What They Need                          |
|---------------------------|----------|-----------------------------------------|
| Workflow Miner            | T-001-03 | Fetch job postings, freelancer listings  |
| Customer Discovery Engine | T-001-04 | Fetch forums, reviews, community threads |

Both modules need: fetch URL → get content → handle failure gracefully.
Neither should think about rate limits, robots.txt, caching, or retries.

### What scraper.py Consumes

| Dependency       | Integration                                        |
|------------------|----------------------------------------------------|
| `core/config.py` | Rate limit settings, scraper configuration          |
| `core/models.py` | Evidence model for structured output                |
| `core/db.py`     | Cache storage (if using SQLite for cache)           |
| stdlib           | `urllib.robotparser` for robots.txt parsing         |

## 5. Acceptance Criteria Mapping

| Criterion                        | Key Technical Concern                                    |
|----------------------------------|----------------------------------------------------------|
| httpx client wrapper             | Connection pooling, timeout defaults, User-Agent          |
| Per-domain rate limiting         | Token bucket or sliding window, configurable per domain   |
| robots.txt compliance            | stdlib urllib.robotparser, cache per domain with TTL       |
| Retry with exponential backoff   | 429, 5xx, timeouts; configurable max retries              |
| Response caching with TTL        | Storage choice: SQLite table vs filesystem vs in-memory   |
| HTML → text extraction           | BeautifulSoup strip nav/chrome, keep content paragraphs   |
| Structured error handling        | Result type (success/failure) vs raw exceptions           |
| Unit tests                       | Rate limiting, robots.txt blocking, retry, caching        |
| No browser automation            | Clean boundary; no Playwright dependency                  |

## 6. Key Decisions Needed in Design Phase

### Cache storage mechanism
Options: SQLite table (consistent with db.py pattern), filesystem (simple), in-memory dict (lost between runs). SQLite is most aligned with existing architecture but adds coupling. Filesystem is simplest for HTTP caching semantics.

### Rate limiter implementation
Options: token bucket (smooth), sliding window (bursty), simple delay (naive). Need per-domain state. Must work within sync execution model.

### Result type design
Options: return Pydantic model with status field, raise custom exceptions, return `tuple[content, error]`. Existing pattern (llm.py) lets exceptions propagate — but ticket says "structured error handling, not raw exceptions."

### robots.txt caching granularity
Per-domain is clear. TTL for robots.txt cache needs a default (hours? days?). Must handle fetch failures gracefully (fail-open vs fail-closed on robots.txt fetch error).

### HTML extraction scope
"Strip nav/chrome, keep content" is subjective. Need to decide: extract `<main>` or `<article>` if present? Fall back to `<body>` minus `<nav>`, `<header>`, `<footer>`, `<aside>`? Return plain text or preserve some structure (paragraphs)?

### Scraper API surface
Single function `fetch(url) → result`? Class with configuration? Builder pattern? Must balance simplicity for callers with configurability for different source types.

## 7. Constraints Summary

- **Must use:** httpx (declared), BeautifulSoup4 (declared), stdlib robotparser
- **Must be:** synchronous, consistent with core/ patterns
- **Must produce:** Evidence-compatible output (url, retrieved_at)
- **Must not:** add new dependencies, implement browser automation, build source-specific adapters
- **Must handle:** rate limits, robots.txt, retries, caching, HTML extraction, errors — all transparently to callers
