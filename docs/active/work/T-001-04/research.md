# Research: T-001-04 Customer Discovery Engine Core

## 1. Current Codebase State

### Source Layout (relevant files)

```
src/bte/
  core/
    models.py       (238 lines — PainPoint, Evidence, Persona, Channel, Solution, etc.)
    db.py           (110 lines — generic store_model/load_model/list_models, JSON blob storage)
    scraper.py      (377 lines — Scraper class: rate limiting, robots.txt, retry, caching, text extraction)
    llm.py          (73 lines  — complete() for text, extract() for structured Pydantic output)
    config.py       (48 lines  — OperatorProfile, BTEConfig)
  modules/
    customer_discovery/__init__.py  (6 lines — stub docstring, no logic)
    workflow_miner/__init__.py      (5 lines — stub docstring, no logic)
  cli/main.py       (82 lines — Click group, status/init commands)
tests/
  test_scraper.py   (495 lines — thorough unit/integration tests for scraper)
```

### Dependency: T-001-01 (Scraping Infrastructure) — DONE

The `Scraper` class provides the full fetch pipeline consumed by this ticket:
- `Scraper.fetch(url, cache_ttl=..., extract_text=...)` → `ScrapeResult`
- `ScrapeResult`: `ok`, `content` (extracted text or raw HTML), `error`, `status_code`, `cached`
- Handles: per-domain rate limiting, robots.txt checking, retry with backoff, SQLite response caching, HTML→text extraction via BeautifulSoup
- Constructor accepts `_client` for test injection (httpx.MockTransport pattern)
- Context manager support (`with Scraper(...) as scraper:`)

### Existing Data Models (models.py)

The ticket's output types are already fully defined:

| Model             | Fields                                                              |
|-------------------|---------------------------------------------------------------------|
| `PainPoint`       | id, domain_candidate_id, description, user_language, frequency, intensity, current_solutions, willingness_to_pay, persona, channels, evidence |
| `Evidence`        | source, url, quote, retrieved_at                                    |
| `Persona`         | role, industry, description, budget_authority, technical_sophistication |
| `Channel`         | name, type, url, estimated_reach                                    |
| `Solution`        | name, description, shortcomings, price                              |
| `Score`           | value (0-1), reasoning                                              |
| `Estimate`        | low, mid, high, unit, reasoning                                     |
| `DomainCandidate` | id, industry, role, workflow, pain_intensity, market_size, capability_match, competition_density, evidence, status |

No new model additions needed — the spec section 5.1 contracts are implemented.

### DB Layer (db.py)

Generic CRUD for any Pydantic model with an `id` field:
- `store_model(conn, "pain_points", pain_point)` — INSERT OR REPLACE
- `load_model(conn, "pain_points", id, PainPoint)` — load by id
- `list_models(conn, "pain_points", PainPoint)` — load all
- Tables exist: `pain_points`, `domain_candidates` (both in _SCHEMA)

No query/filter support beyond load-by-id and list-all. If filtering is needed (e.g., "all pain points for domain X"), it must either scan-and-filter in Python or add a SQL helper.

### LLM Layer (llm.py)

Two functions:
- `complete(prompt, system=..., model=..., max_tokens=..., temperature=...)` → `str`
- `extract(prompt, model_class, system=..., model=..., max_tokens=...)` → `T`

`extract` appends the JSON schema to the system prompt and parses the response. This is the structured extraction pattern the discovery engine will use heavily.

Key constraint: `max_tokens=8192` default. Large analysis tasks (chunked community text) may need higher limits or multi-pass strategies.

### LLM extract() limitations

- Creates a new `Anthropic()` client per call (no connection reuse)
- No streaming — full response buffered
- No retry on API errors (rate limits, overload)
- JSON parsing assumes single object — no list extraction helper
- These are acceptable for now but worth noting for later optimization

## 2. Spec Requirements (Section 4.2)

### Inputs
- DomainCandidate (industry, role, workflow) — already stored in DB
- Deep data sources: subreddits, forums, review sites, YouTube comments, Twitter, blogs

### Processing Pipeline
1. **Query generation**: domain candidate → targeted search queries per source type
2. **Community ingestion**: fetch large volumes of community discussion
3. **Complaint clustering**: group similar complaints, track frequency across sources
4. **Pain extraction**: structured PainPoint objects with user language, intensity, solutions
5. **Persona generation**: specific role+situation+behavior personas
6. **Channel identification**: where personas congregate, find tools
7. **WTP estimation**: from current spend, language intensity, failed DIY evidence
8. **Cross-source validation**: multi-source mentions score higher

### Outputs
- PainPoint objects (matching existing model exactly)
- Stored to `pain_points` table via db.py
- DomainCandidate status updated to "investigating"

### Key Design Principles
- User's language, not operator's language
- Evidence-based, not speculative (every claim traceable)
- Persona-specific (not "photographers" but "wedding photographers running solo...")

## 3. Community Source Analysis

### What adapters are needed (acceptance criteria)

1. **Reddit** (public subreddit search and thread ingestion)
   - Reddit's public JSON API: `https://www.reddit.com/r/{sub}/search.json?q=...`
   - Also: `https://www.reddit.com/r/{sub}.json` for listing posts
   - No auth needed for public read access
   - Rate limit: Reddit asks 1 req/sec for unauthenticated access
   - Returns JSON with post titles, selftext, comments

2. **Review sites** (G2/Capterra public reviews)
   - G2: HTML scraping of public review pages
   - Capterra: HTML scraping of public review pages
   - Both have anti-scraping measures; HTML extraction via existing Scraper will work for basic access
   - Review content: star ratings, review text, reviewer role, pros/cons

3. **At least one forum/community type**
   - StackExchange: public API (`api.stackexchange.com`) — well-structured JSON, no auth for read
   - Or: generic forum scraper using HTML extraction
   - StackExchange is cleaner and more reliable as a first target

### Source adapter pattern
Each source needs:
- Given a domain candidate, produce search queries relevant to that source
- Fetch results (using Scraper infrastructure)
- Parse source-specific response format (JSON or HTML) into normalized text chunks
- Return list of text chunks with source metadata (url, source name)

## 4. LLM Processing Pipeline

### Text volume challenge
A single subreddit search might return hundreds of posts with comments. Each post+comments can be thousands of words. Total text for one domain candidate across multiple sources could be 100K+ tokens.

### Chunking strategy needed
- LLM context windows are large but not unlimited
- Processing must chunk→summarize→analyze, not dump everything into one call
- Options: fixed-size chunks, per-post chunks, semantic chunks
- Per-post/per-review is natural for community content (each is a self-contained unit)

### Analysis pipeline shape
1. Chunk raw text into manageable units (per post, per review, per thread)
2. LLM pass 1: Extract complaint snippets from each chunk (what's the pain? in their words?)
3. LLM pass 2: Cluster complaints into themes, identify personas
4. LLM pass 3: Score and rank, estimate WTP, identify channels
5. Assemble into PainPoint objects

### Cross-source validation
- Same complaint from Reddit AND G2 = higher frequency/confidence
- Need to track source provenance through the pipeline
- Cluster deduplication must work across sources

## 5. DB Integration

### Storage requirements
- PainPoint objects → `pain_points` table (existing)
- DomainCandidate status update → `domain_candidates` table (existing)
- Intermediate data (raw community text, complaint snippets) — transient or cached?
  - Raw fetched content: already cached by Scraper's response cache
  - Extracted complaints/clusters: intermediate analysis artifacts
  - Decision needed: store intermediates for debugging/auditability, or discard?

### Querying
- "Get all pain points for domain X" requires filtering `domain_candidate_id`
- Current db.py has no filter support — must use `list_models` + Python filter, or add a helper
- Scale: dozens of pain points per domain candidate, not thousands — Python filter is fine

## 6. Existing Test Patterns

From test_scraper.py:
- `httpx.MockTransport` for HTTP mocking (no external calls in tests)
- `_make_client(handler)` and `_make_scraper(handler)` test factories
- `:memory:` SQLite for DB tests (no filesystem)
- Class-based test organization (`class TestXxx:`)
- `unittest.mock.patch` for time.sleep in rate limiting tests
- Tests exercise both unit (individual components) and integration (full pipeline)

For this ticket, tests need:
- Mock HTTP responses (community content) → verify complaint extraction
- Mock LLM calls → verify pipeline produces correct PainPoint structure
- `:memory:` DB → verify storage round-trip

## 7. Boundary Identification

### What belongs in this ticket
- Source adapters (Reddit, reviews, forum) — fetch + parse specific source formats
- Query generation — domain candidate → search queries
- LLM analysis pipeline — chunk → extract → cluster → score → assemble
- Integration: read DomainCandidate → produce PainPoints → store to DB

### What does NOT belong
- CLI command integration (separate concern, can be a follow-up)
- Event bus / module orchestration (spec 5.2 — not yet implemented anywhere)
- Operator interaction (injecting domain knowledge, selecting candidates) — UI concern
- Source-specific auth (OAuth for Reddit API, API keys for StackExchange) — public access first
- Playwright/JS rendering — explicitly deferred in T-001-01

### Dependencies
- T-001-01 (scraper) — DONE, available
- models.py — already has all needed types
- db.py — sufficient for storage needs
- llm.py — sufficient for structured extraction

## 8. Risks and Constraints

### API reliability
- Reddit JSON endpoint may throttle or change format
- Review sites may block scraping
- Mitigation: graceful degradation per source (if one source fails, continue with others)

### LLM cost
- Multiple LLM calls per domain candidate (query generation + N chunks + clustering + scoring)
- Estimate: 5-15 API calls per domain candidate depending on data volume
- Mitigation: chunk efficiently, cache intermediate results

### Quality of extraction
- LLM complaint extraction quality depends on prompt engineering
- Cross-source clustering is non-trivial
- Mitigation: unit tests with known community text → expected complaints

### Token limits
- Large community threads may exceed per-call context
- Mitigation: per-post/per-review chunking keeps individual calls manageable
