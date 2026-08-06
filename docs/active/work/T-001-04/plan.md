# Plan: T-001-04 Customer Discovery Engine Core

## Implementation Steps

Each step is an atomic, testable unit. Steps 1-4 build bottom-up per the structure
doc. Step 5 is verification. All LLM/HTTP calls are mocked in tests.

---

### Step 1: Internal pipeline models (`customer_discovery/models.py`)

Create Pydantic models for pipeline intermediates.

**Types to define:**
- `CommunityPost` — normalized text unit from any source (source, url, title, content, author_role, metadata)
- `ComplaintSnippet` — single extracted complaint (pain_description, user_language, current_solution, source, url)
- `ComplaintExtractionResult` — wrapper with `snippets: list[ComplaintSnippet]` for `llm.extract()`
- `PainPointAnalysis` — Phase 2 output (theme, description, user_language, frequency, intensity, current_solutions, willingness_to_pay, persona, channels, evidence_urls, source_names)
- `DiscoveryAnalysisResult` — wrapper with `pain_points: list[PainPointAnalysis]`

**Imports from core.models:** `Score`, `Estimate`, `Solution`, `Persona`, `Channel`

**Verification:** `uv run python -c "from bte.modules.customer_discovery.models import ..."` imports cleanly.

---

### Step 2: Source adapters (`customer_discovery/adapters.py`) + tests

Build the three source adapters behind the `SourceAdapter` protocol.

**File: `adapters.py`**
- `SourceAdapter` Protocol: `source_name`, `make_queries(candidate) -> list[str]`, `fetch(scraper, queries) -> list[CommunityPost]`
- `RedditAdapter`:
  - `make_queries`: calls `llm.complete()` to generate subreddit + search term pairs, returns `.json` search URLs
  - `fetch`: calls `scraper.fetch(url, extract_text=False)`, parses Reddit JSON listing format
  - Helpers: `_parse_reddit_listing()`, `_parse_reddit_comments()`
- `ReviewSiteAdapter`:
  - `make_queries`: calls `llm.complete()` to generate G2/Capterra product search URLs
  - `fetch`: calls `scraper.fetch(url, extract_text=True)`, extracts review text from HTML
- `StackExchangeAdapter`:
  - `make_queries`: calls `llm.complete()` to generate `api.stackexchange.com` search URLs
  - `fetch`: calls `scraper.fetch(url, extract_text=False)`, parses SE API JSON

Each adapter: graceful on individual fetch failures (log + continue with partial results).

**File: `tests/test_discovery_adapters.py`**

Three test classes, one per adapter. All HTTP mocked via `httpx.MockTransport`, LLM mocked via `unittest.mock.patch`.

- `TestRedditAdapter`:
  - `test_make_queries_returns_reddit_urls`
  - `test_fetch_parses_listing` (sample Reddit JSON → correct CommunityPost fields)
  - `test_fetch_handles_failed_request` (404 → empty list)
  - `test_comments_flattened` (comment tree → flat text in content)
- `TestReviewSiteAdapter`:
  - `test_make_queries_returns_review_urls`
  - `test_fetch_parses_html_reviews`
  - `test_author_role_extracted`
- `TestStackExchangeAdapter`:
  - `test_make_queries_returns_api_urls`
  - `test_fetch_parses_api_response`
  - `test_answers_included_in_content`

**Verification:** `uv run pytest tests/test_discovery_adapters.py -v` passes.

---

### Step 3: LLM pipeline functions (`customer_discovery/pipeline.py`) + tests

Build the two-phase LLM processing pipeline.

**File: `pipeline.py`**

- Module-level prompt constants: `_EXTRACTION_SYSTEM`, `_ANALYSIS_SYSTEM`
  - Extraction prompt: instruct LLM to pull complaints in users' own words, preserve exact phrases, tag source
  - Analysis prompt: cluster complaints, generate specific personas, score intensity/frequency, estimate WTP, identify channels, weight multi-source complaints higher

- `extract_complaints(posts: list[CommunityPost], batch_size: int = 5) -> list[ComplaintSnippet]`
  - Batch posts into groups of `batch_size`
  - Each batch: format content into prompt → `llm.extract(prompt, ComplaintExtractionResult)`
  - Aggregate all snippets
  - Empty input → return empty list (no LLM call)

- `build_pain_points(snippets: list[ComplaintSnippet], candidate: DomainCandidate) -> list[PainPointAnalysis]`
  - Cap snippets at 200, prioritizing source diversity (round-robin across sources)
  - Format snippets + candidate context into prompt → `llm.extract(prompt, DiscoveryAnalysisResult)`
  - Empty input → return empty list (no LLM call)

**File: `tests/test_discovery_pipeline.py`**

Mock `llm.extract` and `llm.complete` via `unittest.mock.patch`.

- `TestExtractComplaints`:
  - `test_extracts_from_single_batch` — 3 posts → mock returns snippets → verify list
  - `test_batching` — 12 posts, batch_size=5 → verify 3 LLM calls
  - `test_empty_posts` — [] → [] with no LLM calls
  - `test_preserves_source_and_url` — snippets carry original post source/url

- `TestBuildPainPoints`:
  - `test_clusters_into_pain_points` — snippets from 2 sources → verify PainPointAnalysis
  - `test_cross_source_scores_higher` — multi-source snippets → prompt includes cross-source instruction
  - `test_caps_large_snippet_lists` — 300 snippets → verify ≤200 passed to LLM
  - `test_empty_snippets` — [] → []

**Verification:** `uv run pytest tests/test_discovery_pipeline.py -v` passes.

---

### Step 4: Engine orchestrator (`customer_discovery/engine.py`) + integration tests + `__init__.py`

Wire everything together.

**File: `engine.py`**

- `DiscoveryError(Exception)` — raised when all sources fail
- `DiscoveryEngine`:
  - `__init__(self, scraper: Scraper, conn: sqlite3.Connection, adapters: list[SourceAdapter] | None = None)`
  - Default adapters: `[RedditAdapter(), ReviewSiteAdapter(), StackExchangeAdapter()]`
  - `run(self, candidate: DomainCandidate) -> list[PainPoint]`:
    1. For each adapter (try/except per adapter, log + continue):
       - `adapter.make_queries(candidate)` → queries
       - `adapter.fetch(self._scraper, queries)` → posts
    2. Zero posts from all → raise `DiscoveryError`
    3. `extract_complaints(all_posts)` → snippets
    4. Zero snippets → return `[]`
    5. `build_pain_points(snippets, candidate)` → analyses
    6. Convert `PainPointAnalysis` → `PainPoint`:
       - `id` = `uuid4().hex[:12]`
       - `domain_candidate_id` = `candidate.id`
       - `evidence_urls` → `Evidence` objects
       - Copy persona, channels, solutions, scores directly
    7. `db.store_model(conn, "pain_points", pp)` for each
    8. Update `candidate.status` to `DomainStatus.INVESTIGATING`, store to DB
    9. Return list of `PainPoint`

**File: `customer_discovery/__init__.py`** — update to re-export:
```python
from bte.modules.customer_discovery.engine import DiscoveryEngine, DiscoveryError
```

**File: `tests/test_discovery_engine.py`**

Both HTTP and LLM mocked. DB is `:memory:` SQLite.

- `TestDiscoveryEngine`:
  - `test_run_end_to_end` — mock adapters returning posts, mock LLM → PainPoints stored in DB
  - `test_source_failure_continues` — one adapter raises → others produce results
  - `test_all_sources_fail_raises` — all fail → `DiscoveryError`
  - `test_candidate_status_updated` — after run, candidate status is INVESTIGATING
  - `test_no_complaints_returns_empty` — LLM extracts no complaints → empty list, no error

**Verification:** `uv run pytest tests/test_discovery_engine.py -v` passes.

---

### Step 5: Full verification

- `uv run pytest` — all tests pass (existing + new)
- `uv run ruff check src/` — no lint errors
- `uv run python -c "from bte.modules.customer_discovery import DiscoveryEngine, DiscoveryError"` — public API importable

---

## Testing Strategy Summary

| Layer              | What's mocked             | What's tested                                  |
|--------------------|---------------------------|------------------------------------------------|
| Adapters           | HTTP (MockTransport), LLM | JSON/HTML parsing, query generation, graceful failure |
| Pipeline           | LLM (patch)               | Batching, snippet capping, prompt construction  |
| Engine integration | HTTP + LLM (via mock adapters) | Full pipeline flow, DB storage, error handling |

All tests use `:memory:` SQLite. No real HTTP or LLM calls in any test.

---

## Commit Plan

One commit per step:
1. `Add customer discovery internal pipeline models`
2. `Add source adapters for Reddit, review sites, StackExchange`
3. `Add LLM pipeline for complaint extraction and pain point analysis`
4. `Add DiscoveryEngine orchestrator and integration tests`
5. (no commit — verification only)
