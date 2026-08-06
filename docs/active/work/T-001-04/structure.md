# Structure: T-001-04 Customer Discovery Engine Core

## 1. File Changes Overview

### New files

```
src/bte/modules/customer_discovery/
  models.py      — internal pipeline types (CommunityPost, ComplaintSnippet, wrapper models)
  adapters.py    — SourceAdapter protocol + RedditAdapter, ReviewSiteAdapter, StackExchangeAdapter
  pipeline.py    — LLM pipeline functions (extract_complaints, build_pain_points)
  engine.py      — DiscoveryEngine class (orchestrator)

tests/
  test_discovery_adapters.py   — source adapter unit tests
  test_discovery_pipeline.py   — LLM pipeline unit tests
  test_discovery_engine.py     — integration test
```

### Modified files

```
src/bte/modules/customer_discovery/__init__.py  — re-export DiscoveryEngine
```

### No files deleted

---

## 2. Module: `customer_discovery/models.py`

Internal Pydantic types for the pipeline. Not persisted — only final `PainPoint` objects
hit the DB. These exist as LLM extraction targets and for type safety between stages.

### Types

**`CommunityPost`** — Normalized text unit from any source.
- `source: str` ("reddit", "g2", "capterra", "stackexchange")
- `url: str`
- `title: str`
- `content: str` (body text, comments flattened for Reddit)
- `author_role: str | None` (reviewer title from G2/Capterra, if extractable)
- `metadata: dict[str, Any]` (source-specific: score, num_comments, star_rating, etc.)

**`ComplaintSnippet`** — Single complaint extracted from community text (LLM Phase 1 output).
- `pain_description: str`
- `user_language: list[str]` (exact phrases from the source)
- `current_solution: str | None`
- `source: str`
- `url: str`

**`ComplaintExtractionResult`** — Wrapper for `llm.extract()` (which returns a single BaseModel).
- `snippets: list[ComplaintSnippet]`

**`PainPointAnalysis`** — LLM Phase 2 output, maps to final `PainPoint`.
- `theme: str`
- `description: str`
- `user_language: list[str]`
- `frequency: Score`
- `intensity: Score`
- `current_solutions: list[Solution]`
- `willingness_to_pay: Estimate`
- `persona: Persona`
- `channels: list[Channel]`
- `evidence_urls: list[str]` (source URLs for traceability)
- `source_names: list[str]` (which sources contributed — for cross-source scoring)

**`DiscoveryAnalysisResult`** — Wrapper for Phase 2 `llm.extract()`.
- `pain_points: list[PainPointAnalysis]`

`Score`, `Estimate`, `Solution`, `Persona`, `Channel` are imported from `core.models`.

---

## 3. Module: `customer_discovery/adapters.py`

### Protocol

**`SourceAdapter`** (Protocol)
- `source_name: str` — identifier ("reddit", "g2", "stackexchange")
- `make_queries(candidate: DomainCandidate) -> list[str]` — generate search queries
- `fetch(scraper: Scraper, queries: list[str]) -> list[CommunityPost]` — fetch and parse

Each adapter receives the `Scraper` at call time (not construction) so the engine owns
the shared scraper instance. Query generation uses `llm.complete()` — the adapter calls
it internally, which keeps LLM usage explicit per adapter.

### RedditAdapter

- `source_name = "reddit"`
- `make_queries`: LLM generates subreddit + search term pairs from domain candidate.
  Returns URLs like `https://www.reddit.com/r/{sub}/search.json?q={term}&restrict_sr=1&sort=relevance&t=all`.
- `fetch`: For each query URL, calls `scraper.fetch(url, extract_text=False)` to get raw
  JSON. Parses Reddit's JSON listing format: extracts post title, selftext, top comments.
  For posts with high comment counts, fetches the comment thread JSON separately.
  Normalizes into `CommunityPost` objects. Continues on individual fetch failures.

Helper functions (module-private):
- `_parse_reddit_listing(json_text: str) -> list[dict]` — extract post data from Reddit JSON
- `_parse_reddit_comments(json_text: str) -> list[str]` — flatten comment tree to text list

### ReviewSiteAdapter

- `source_name = "g2"` (covers G2 and Capterra)
- `make_queries`: LLM generates product category search URLs for G2/Capterra from domain
  candidate. Returns review page URLs.
- `fetch`: Calls `scraper.fetch(url, extract_text=True)` for HTML pages. Parses extracted
  text to identify review blocks (review text, reviewer role). Creates one `CommunityPost`
  per review page (aggregating reviews on the page) or per individual review if parseable.
  Falls back to treating the entire extracted text as a single post if structure isn't
  parseable.

### StackExchangeAdapter

- `source_name = "stackexchange"`
- `make_queries`: LLM generates search queries + relevant SE site names from domain
  candidate. Returns API URLs like
  `https://api.stackexchange.com/2.3/search/advanced?q={query}&site={site}&sort=relevance&filter=withbody`.
- `fetch`: Calls `scraper.fetch(url, extract_text=False)` for JSON responses. Parses
  StackExchange API format (items array with title, body, answers). Normalizes into
  `CommunityPost` with question + top answers merged as content.

### Adapter list

The engine receives `list[SourceAdapter]` at construction. Default set:
`[RedditAdapter(), ReviewSiteAdapter(), StackExchangeAdapter()]`.

---

## 4. Module: `customer_discovery/pipeline.py`

Pure-ish functions for LLM processing. Each function takes explicit inputs and returns
outputs — no hidden state.

### `extract_complaints(posts: list[CommunityPost], batch_size: int = 5) -> list[ComplaintSnippet]`

LLM Phase 1: Map over post batches.

- Groups posts into batches of `batch_size`.
- For each batch, formats post content into a prompt with system instructions to extract
  complaints in users' own language.
- Calls `llm.extract(prompt, ComplaintExtractionResult)` to get structured snippets.
- Aggregates all snippets across batches.
- Returns empty list if no complaints found (not an error — some domains may have low
  signal on certain sources).

### `build_pain_points(snippets: list[ComplaintSnippet], candidate: DomainCandidate) -> list[PainPointAnalysis]`

LLM Phase 2: Reduce — cluster, score, generate personas, estimate WTP.

- Takes all extracted snippets (capped at ~200 if very large, prioritizing source diversity).
- Formats into a prompt with the domain candidate context and instructions to:
  - Cluster similar complaints into themes
  - For each cluster: generate a specific persona, score frequency/intensity, identify
    current solutions and their shortcomings, estimate willingness to pay, identify channels
  - Score multi-source complaints higher (cross-source validation)
- Calls `llm.extract(prompt, DiscoveryAnalysisResult)`.
- Returns the list of `PainPointAnalysis` objects.

### Prompt templates

Prompts are string constants at module level (not separate files). Two main prompts:
- `_EXTRACTION_SYSTEM` — system prompt for Phase 1 (complaint extraction)
- `_ANALYSIS_SYSTEM` — system prompt for Phase 2 (clustering + scoring)

Both emphasize: user's language not analyst's language, evidence-based, specific personas.

---

## 5. Module: `customer_discovery/engine.py`

### `DiscoveryEngine`

```
class DiscoveryEngine:
    __init__(self, scraper: Scraper, conn: sqlite3.Connection,
             adapters: list[SourceAdapter] | None = None)
    run(self, candidate: DomainCandidate) -> list[PainPoint]
```

**Constructor**: Stores scraper, conn, adapters (defaults to all three). No other state.

**`run()` method** — the full pipeline:

1. For each adapter (try/except per adapter, log failures, continue):
   a. `adapter.make_queries(candidate)` → queries
   b. `adapter.fetch(scraper, queries)` → posts
   c. Collect all posts
2. If zero posts from all adapters, raise `DiscoveryError` (nothing to analyze).
3. `extract_complaints(all_posts)` → snippets
4. If zero snippets, return empty list (no pain found — valid outcome).
5. `build_pain_points(snippets, candidate)` → analyses
6. Convert each `PainPointAnalysis` to `PainPoint`:
   - Generate `id` via `uuid4().hex[:12]`
   - Set `domain_candidate_id = candidate.id`
   - Map `evidence_urls` to `Evidence` objects
   - Copy `persona`, `channels`, `current_solutions`, scores directly
7. Store each `PainPoint` via `db.store_model(conn, "pain_points", pp)`
8. Update `candidate.status` to `DomainStatus.INVESTIGATING`, store via `db.store_model`
9. Return the list of `PainPoint` objects.

### `DiscoveryError`

Simple exception subclass for engine-level failures (all sources failed, etc.).
Defined in engine.py.

---

## 6. Module: `customer_discovery/__init__.py`

Re-exports:
```python
from bte.modules.customer_discovery.engine import DiscoveryEngine, DiscoveryError
```

---

## 7. Tests: `tests/test_discovery_adapters.py`

Class-per-adapter structure. All HTTP mocked via `httpx.MockTransport`.

### `TestRedditAdapter`
- `test_make_queries_returns_reddit_urls` — mock `llm.complete`, verify URLs have reddit.com and .json
- `test_fetch_parses_listing` — mock HTTP returning sample Reddit JSON → verify CommunityPost fields
- `test_fetch_handles_failed_request` — mock HTTP 404 → verify empty list (graceful degradation)
- `test_comments_flattened` — mock comment thread JSON → verify comments appear in content

### `TestReviewSiteAdapter`
- `test_make_queries_returns_review_urls` — mock LLM → verify G2/Capterra URLs
- `test_fetch_parses_html_reviews` — mock HTTP returning sample review HTML → verify CommunityPost
- `test_author_role_extracted` — verify reviewer title captured when present

### `TestStackExchangeAdapter`
- `test_make_queries_returns_api_urls` — mock LLM → verify api.stackexchange.com URLs
- `test_fetch_parses_api_response` — mock HTTP returning SE JSON → verify CommunityPost
- `test_answers_included_in_content` — verify question + answers merged

---

## 8. Tests: `tests/test_discovery_pipeline.py`

LLM calls mocked via `unittest.mock.patch("bte.modules.customer_discovery.pipeline.extract")`
and `patch("bte.modules.customer_discovery.pipeline.complete")`.

### `TestExtractComplaints`
- `test_extracts_from_single_batch` — 3 posts → mock LLM returns snippets → verify list
- `test_batching` — 12 posts with batch_size=5 → verify 3 LLM calls made
- `test_empty_posts` — empty list → returns empty list, no LLM calls
- `test_preserves_source_and_url` — verify snippet source/url traced to original post

### `TestBuildPainPoints`
- `test_clusters_into_pain_points` — feed snippets from 2 sources → verify PainPointAnalysis objects
- `test_cross_source_scores_higher` — snippets from reddit+g2 vs reddit-only → verify frequency score ordering
- `test_caps_large_snippet_lists` — 300 snippets → verify capped before LLM call
- `test_empty_snippets` — empty list → returns empty list

---

## 9. Tests: `tests/test_discovery_engine.py`

Integration test with both HTTP and LLM mocked. DB is `:memory:` SQLite.

### `TestDiscoveryEngine`
- `test_run_end_to_end` — full pipeline: mock HTTP + mock LLM → verify PainPoints stored in DB with correct fields
- `test_source_failure_continues` — one adapter raises → others still run → PainPoints produced
- `test_all_sources_fail_raises` — all adapters fail → DiscoveryError raised
- `test_candidate_status_updated` — after run, candidate status is INVESTIGATING in DB
- `test_no_complaints_returns_empty` — community text with no complaints → empty PainPoint list

---

## 10. Ordering of Changes

Build bottom-up so each layer is testable before the next depends on it:

1. `models.py` — no dependencies, just Pydantic types
2. `adapters.py` + `test_discovery_adapters.py` — depends on models + Scraper
3. `pipeline.py` + `test_discovery_pipeline.py` — depends on models + llm
4. `engine.py` + `test_discovery_engine.py` — depends on adapters + pipeline + db
5. `__init__.py` — just re-exports, last

---

## 11. Interface Boundaries

### Public interface (from `__init__.py`)
- `DiscoveryEngine(scraper, conn, adapters=None)`
- `DiscoveryEngine.run(candidate) -> list[PainPoint]`
- `DiscoveryError`

### Internal interfaces (not exported)
- `SourceAdapter` protocol — consumed only by engine
- `CommunityPost`, `ComplaintSnippet`, `PainPointAnalysis` — pipeline intermediates
- `extract_complaints()`, `build_pain_points()` — consumed only by engine
- Adapter implementations — consumed only by engine's default adapter list

### Dependencies on core (all existing, no changes needed)
- `core.models` — `DomainCandidate`, `PainPoint`, `Evidence`, `Score`, `Estimate`, `Persona`, `Channel`, `Solution`, `DomainStatus`
- `core.scraper` — `Scraper`, `ScrapeResult`
- `core.db` — `store_model`, `init_db`
- `core.llm` — `complete`, `extract`

No changes to any core module.
