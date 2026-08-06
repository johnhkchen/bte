# Design: T-001-04 Customer Discovery Engine Core

## 1. Key Design Decisions

### 1.1 Module Architecture: Class with functional pipeline stages

**Chosen**: `DiscoveryEngine` class wrapping a pipeline of pure-ish functions.

The engine holds shared resources (Scraper, DB connection) — this is "significant
internal state" per project convention, so a class is warranted. But each pipeline
stage (query generation, fetching, extraction, clustering, scoring) is a standalone
function that takes explicit inputs and returns outputs. The class orchestrates; the
functions do the work.

```python
class DiscoveryEngine:
    def __init__(self, scraper, conn): ...
    def run(self, candidate: DomainCandidate) -> list[PainPoint]: ...
```

Internally calls: `generate_queries()` → `fetch_sources()` → `extract_complaints()`
→ `cluster_complaints()` → `build_pain_points()` → store to DB.

**Rejected alternatives**:
- *Pure function pipeline* — No natural place to hold scraper/conn; would need to
  thread them through every call. Class is cleaner.
- *Single mega-function* — Would be 200+ lines. Pipeline stages need independent
  testing and potential reuse.

### 1.2 Source Adapters: Protocol-based with per-source implementations

**Chosen**: A `SourceAdapter` Protocol defining the common interface. Three concrete
implementations: `RedditAdapter`, `ReviewSiteAdapter`, `StackExchangeAdapter`.

```python
class SourceAdapter(Protocol):
    source_name: str
    def make_queries(self, candidate: DomainCandidate) -> list[str]: ...
    def fetch(self, scraper: Scraper, queries: list[str]) -> list[CommunityPost]: ...
```

Each adapter knows how to:
1. Generate source-specific search queries from a domain candidate
2. Fetch results using the shared Scraper infrastructure
3. Parse source-specific response formats into normalized `CommunityPost` objects

The engine iterates over a list of adapters — adding new sources is just adding a new
adapter, no engine changes needed.

**Rejected alternatives**:
- *Dict-based config with a single parameterized fetcher* — Sources differ too much
  (Reddit returns JSON, review sites return HTML, StackExchange has its own API format).
  A unified fetcher would need so many conditionals it's worse than separate classes.
- *ABC with inheritance* — Protocol is lighter, no registration ceremony, and matches
  the project's preference for structural typing.

### 1.3 LLM Pipeline: Map-reduce over text chunks

**Chosen**: Two-phase LLM processing.

**Phase 1 — Map (per-chunk extraction)**: Each `CommunityPost` is processed independently
by `llm.extract()` to produce a list of `ComplaintSnippet` objects. This keeps individual
LLM calls small and bounded. Posts are batched into groups (e.g., 5-10 short posts per
call) to reduce API call count while staying within context limits.

**Phase 2 — Reduce (clustering + scoring)**: All extracted snippets are fed into a
single LLM call (or chunked if very large) that clusters them into themes, generates
personas, estimates WTP, identifies channels, and scores intensity/frequency. Output
is a list of `PainPointAnalysis` objects that map directly to the final `PainPoint` model.

Cross-source validation happens naturally in Phase 2: the LLM sees snippets tagged with
their source, and the system prompt instructs it to score multi-source complaints higher.

**Rejected alternatives**:
- *Single mega-prompt* — Too much text for one call. A domain candidate with 100+ posts
  across sources could exceed context limits. Map-reduce keeps each call manageable.
- *Three-phase (extract → cluster → score)* — Extra API call with marginal benefit.
  Clustering and scoring are naturally intertwined (frequency IS the cluster size,
  intensity comes from the language in the cluster). Two phases is sufficient.
- *Embedding-based clustering* — Would require an embedding model dependency and
  similarity computation. LLM-based clustering fits the "LLM-native" project philosophy
  and handles semantic similarity better for this domain.

### 1.4 Intermediate Data Models: Pydantic throughout

**Chosen**: Pydantic models for all pipeline intermediates.

```python
class CommunityPost(BaseModel):
    """Normalized text unit from any source."""
    source: str          # "reddit", "g2", "stackexchange"
    url: str
    title: str
    content: str         # body text
    author_role: str | None = None  # if identifiable
    metadata: dict[str, Any] = {}

class ComplaintSnippet(BaseModel):
    """Single complaint extracted from community text."""
    pain_description: str        # what hurts
    user_language: list[str]     # exact phrases they used
    current_solution: str | None = None
    source: str
    url: str

class ComplaintCluster(BaseModel):
    """Grouped complaints forming a pain theme — LLM Phase 2 output."""
    theme: str
    description: str
    snippets: list[ComplaintSnippet]
    persona: Persona
    channels: list[Channel]
    intensity: Score
    frequency: Score
    willingness_to_pay: Estimate
    current_solutions: list[Solution]
```

These are internal pipeline types, not persisted. Only the final `PainPoint` objects
hit the DB. The intermediates exist for type safety, testability, and as LLM extraction
targets (`llm.extract()` needs a Pydantic model).

**Rejected**: Raw dicts — loses type safety, makes LLM extraction parsing fragile,
inconsistent with project conventions.

### 1.5 Query Generation: LLM-powered, source-aware

**Chosen**: Each source adapter has a `make_queries()` method that uses `llm.complete()`
to generate source-specific search queries from the domain candidate.

For Reddit: generates subreddit names + search terms (e.g., "r/photography culling
workflow pain"). For review sites: generates product category queries. For StackExchange:
generates tagged question queries.

The LLM call is cheap (short prompt, short output) and produces much better queries than
template-based generation, because it can reason about industry jargon and adjacent terms.

**Rejected**: Template-based query generation — too rigid, misses industry-specific
terminology. A template for "photography" wouldn't know to search for "culling" or
"Lightroom alternatives" without the LLM's world knowledge.

### 1.6 Error Handling: Graceful per-source degradation

**Chosen**: Each source adapter runs independently. If Reddit fails (rate limited,
blocked, timeout), the engine continues with the other sources. The final output
includes whatever sources succeeded, with metadata indicating which sources contributed.

The `run()` method collects adapter results with try/except per adapter, logs failures,
and proceeds. At minimum one source must succeed for the pipeline to continue; if all
fail, raise an error.

This matches the existing Scraper pattern — `ScrapeResult.ok` signals success/failure
without exceptions for expected failures.

### 1.7 Reddit Adapter: JSON API without auth

Reddit exposes public JSON endpoints by appending `.json` to any URL:
- Subreddit search: `https://www.reddit.com/r/{sub}/search.json?q={query}&restrict_sr=1&sort=relevance&t=all`
- Post comments: `https://www.reddit.com/r/{sub}/comments/{id}.json`

Returns JSON with post data (title, selftext, score, num_comments) and comment trees.
No OAuth needed for read-only public access. The Scraper handles rate limiting (Reddit
asks for 1 req/sec for unauthenticated access — already the Scraper default).

The adapter will fetch via Scraper with `extract_text=False` (we want the raw JSON),
parse the Reddit JSON structure, and normalize into `CommunityPost` objects. Comments
are included as part of the post content (flattened, not tree-structured — the LLM
doesn't need threading context for complaint extraction).

### 1.8 Review Site Adapter: HTML scraping with role extraction

G2 and Capterra have public review pages. The adapter will:
1. Generate product search queries from the domain candidate
2. Fetch review listing pages via Scraper (HTML, `extract_text=True`)
3. Parse review text, star ratings, and reviewer role/title when available
4. Normalize into `CommunityPost` objects

Reviewer role is particularly valuable — it feeds persona generation with real titles
and organizational contexts.

Anti-scraping measures may block some requests. The adapter handles this gracefully
(partial results are fine, per 1.6).

### 1.9 StackExchange Adapter: Public API

StackExchange provides a well-structured public API at `api.stackexchange.com`:
- Search: `/search/advanced?q={query}&site={site}&sort=relevance`
- Returns JSON with question title, body, answers, tags, score

No API key required for low-volume read access (300 requests/day per IP without key).
The Scraper handles rate limiting and caching.

The adapter maps StackExchange sites to domain candidates (e.g., photography →
`photo.stackexchange.com`, video → `video.stackexchange.com`). The LLM query
generation step determines which sites are relevant.

## 2. Data Flow

```
DomainCandidate (from DB)
    │
    ├─→ RedditAdapter.make_queries() ──→ RedditAdapter.fetch() ──→ [CommunityPost]
    ├─→ ReviewAdapter.make_queries()  ──→ ReviewAdapter.fetch()  ──→ [CommunityPost]
    └─→ StackExAdapter.make_queries() ──→ StackExAdapter.fetch() ──→ [CommunityPost]
                                                                          │
                                                              (merge all posts)
                                                                          │
                                                                          ▼
                                                            extract_complaints()
                                                          (LLM map over batches)
                                                                          │
                                                                          ▼
                                                              [ComplaintSnippet]
                                                                          │
                                                                          ▼
                                                            build_pain_points()
                                                          (LLM reduce: cluster,
                                                           score, personas, WTP)
                                                                          │
                                                                          ▼
                                                               [PainPoint]
                                                                          │
                                                               store to DB
                                                       update candidate status
```

## 3. Testing Strategy

- **Source adapters**: Mock HTTP responses (Reddit JSON, review HTML, StackExchange JSON)
  via `httpx.MockTransport`. Verify parsing produces correct `CommunityPost` structure.
- **LLM pipeline**: Mock `llm.extract()` and `llm.complete()` via `unittest.mock.patch`.
  Feed known `CommunityPost` data → verify complaint extraction and clustering logic.
- **Integration**: Mock both HTTP and LLM → run `DiscoveryEngine.run()` end-to-end →
  verify `PainPoint` objects stored in `:memory:` SQLite match expected structure.
- **Cross-source validation**: Provide same complaint from two sources → verify higher
  frequency score than single-source complaint.

## 4. File Organization

All module code in `src/bte/modules/customer_discovery/`:
- `__init__.py` — re-exports `DiscoveryEngine`
- `engine.py` — `DiscoveryEngine` class, pipeline orchestration
- `adapters.py` — `SourceAdapter` protocol + Reddit, ReviewSite, StackExchange adapters
- `pipeline.py` — `extract_complaints()`, `build_pain_points()` (LLM pipeline functions)
- `models.py` — `CommunityPost`, `ComplaintSnippet`, `ComplaintCluster` (internal types)

Tests in `tests/`:
- `test_discovery_adapters.py` — source adapter unit tests
- `test_discovery_pipeline.py` — LLM pipeline unit tests
- `test_discovery_engine.py` — integration test

## 5. Risks Accepted

- **Reddit JSON endpoint stability**: Not a documented API; format could change.
  Mitigation: adapter parsing is isolated, easy to fix if format shifts.
- **Review site blocking**: G2/Capterra may block scraping. Mitigation: graceful
  degradation (1.6). We get whatever we can.
- **LLM extraction quality**: Depends on prompt engineering. Mitigation: unit tests
  with known community text → expected complaints. Iterate on prompts against tests.
- **Token limits on Phase 2**: If hundreds of snippets, the reduce call may be large.
  Mitigation: limit to top N snippets (e.g., 200) sorted by source diversity.
