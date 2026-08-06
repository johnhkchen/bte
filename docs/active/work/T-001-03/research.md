# Research: T-001-03 workflow-miner-core

## What This Ticket Builds

The Workflow Miner (Module 1A) — the prospecting arm of BTE. It scans data sources
(job boards, freelancer platforms, forums) for industries/roles with expensive manual
production processes, then scores and ranks them against the operator's capabilities.
Spec philosophy: **breadth over depth** — surface candidates, don't validate them.

## Dependencies Delivered

### T-001-01: Scraping Infrastructure (`core/scraper.py`)
- `Scraper` class: rate-limited, robots.txt-compliant HTTP with retry, caching
- `ScrapeResult` Pydantic model: structured ok/error responses
- `fetch(url, cache_ttl, extract_text)` — full pipeline: cache → robots → rate limit → retry → extract
- `_extract_text(html)` via BeautifulSoup (strips nav/chrome)
- SQLite-backed response cache with TTL, per-domain rate limiter
- Testable via `_client` injection (httpx.MockTransport)

### T-001-02: Operator Capability Profile (`core/config.py`)
- `OperatorProfile`: name, capabilities (list[Capability]), tools, delivery_speed,
  cost_structure, quality_tier, domain_experience, strengths, constraints
- `Capability`: category (from CAPABILITY_CATEGORIES), subcategories, proficiency
- Loadable via `load_config().operator`
- Backward-compatible migration from old list[str] format

## Core Data Types (from `core/models.py`)

### DomainCandidate — the miner's primary output
```python
class DomainCandidate(BaseModel):
    id: str
    industry: str
    role: str
    workflow: str
    pain_intensity: Score          # value 0-1 + reasoning
    market_size: Estimate          # low/mid/high + unit + reasoning
    capability_match: Score
    competition_density: Score
    evidence: list[Evidence]       # source, url, quote, retrieved_at
    status: DomainStatus           # new/investigating/testing/active/killed
    kill_reason: str | None
    created_at: datetime
```

Missing from model: `willingness_to_pay` (listed in spec's 5 scoring dimensions).
The model has 4 of 5 dimensions — WTP is absent. Ticket AC #5 explicitly calls for
all 5. This needs to be added to DomainCandidate.

### Evidence — the provenance chain
```python
class Evidence(BaseModel):
    source: str
    url: str | None
    quote: str
    retrieved_at: datetime
```

### Score, Estimate — reusable scoring types
- `Score`: value (0.0-1.0), reasoning
- `Estimate`: low, mid, high, unit, reasoning

## Database Layer (`core/db.py`)

- Generic JSON-blob storage: `store_model(conn, table, model)`, `load_model(...)`, `list_models(...)`
- `domain_candidates` table already exists in schema
- No query filtering — `list_models` loads all rows. For kill-list filtering, we'll
  need to either filter in Python or add a filtered query function.

## LLM Wrapper (`core/llm.py`)

- `complete(prompt, system, model, max_tokens, temperature)` → str
- `extract(prompt, model_class, system, model, max_tokens)` → T (Pydantic model)
- Handles JSON schema injection and markdown fence stripping
- The customer_discovery module uses `llm.extract()` for structured LLM output — same pattern applies here.

## Existing Pattern: Customer Discovery Module

The customer_discovery module (T-001-04, built in parallel) provides the closest
architectural reference:

### Module structure
```
customer_discovery/
  __init__.py          # docstring only
  models.py            # Internal pipeline types (CommunityPost, ComplaintSnippet, etc.)
  adapters.py          # SourceAdapter protocol + RedditAdapter, ReviewSiteAdapter, StackExchangeAdapter
  pipeline.py          # LLM map-reduce: extract_complaints → build_pain_points
  engine.py            # Orchestrator: DiscoveryEngine.run(candidate) → list[PainPoint]
```

### Adapter protocol
```python
@runtime_checkable
class SourceAdapter(Protocol):
    source_name: str
    def make_queries(self, candidate: DomainCandidate) -> list[str]: ...
    def fetch(self, scraper: Scraper, queries: list[str]) -> list[CommunityPost]: ...
```

### Key patterns
- `make_queries` uses LLM to generate source-specific search URLs
- `fetch` uses shared Scraper, parses source-specific response formats
- Pipeline batches posts for LLM extraction, then clusters/analyzes
- Engine orchestrates: fetch all sources → LLM Phase 1 → LLM Phase 2 → store
- Tests mock `llm.complete`/`llm.extract` and use `httpx.MockTransport`

## What the Workflow Miner Needs (vs. Customer Discovery)

The miner has a fundamentally different input/output pattern:

| Aspect | Customer Discovery | Workflow Miner |
|--------|-------------------|----------------|
| Input | DomainCandidate (already exists) | OperatorProfile + raw data sources |
| Output | PainPoint (deep) | DomainCandidate (broad) |
| Goal | Depth — validate one candidate | Breadth — find many candidates |
| LLM task | Extract complaints → cluster pain points | Identify workflows → score against capabilities |
| Dedup | Not needed (single candidate) | Needed (same workflow from multiple sources) |

### Source adapters needed (per AC)
1. **Job posting** (Indeed/LinkedIn public listings) — scrape job descriptions for
   manual/repetitive workflow signals
2. **Freelancer platform** (Upwork/Fiverr) — scrape gig listings for expensive
   manual services that could be automated
3. **Community/forum** (Reddit) — scrape discussions for people complaining about
   expensive/slow production work

### LLM pipeline stages
1. **Signal extraction**: raw text from sources → identify workflows that are
   manual, expensive, repetitive
2. **Capability matching**: cross-reference workflows against operator profile
3. **Scoring**: rate each candidate on 5 dimensions (pain, market, WTP, capability, competition)
4. **Deduplication**: merge same-workflow candidates from different sources

### Kill list integration
- Load existing killed DomainCandidates from DB (status == "killed")
- Filter out candidates matching killed workflows/industries before storing

## Constraints and Assumptions

1. **No browser automation** — scraping is HTTP-only (no JS rendering)
2. **Public data only** — no API keys for Indeed/LinkedIn/Upwork (scrape public pages)
3. **Source-specific parsing** — job boards, freelancer sites, and Reddit all have
   different response formats that adapters must handle
4. **LLM context limits** — large source volumes need batching (pattern from discovery pipeline)
5. **DomainCandidate model needs WTP field** — current model lacks `willingness_to_pay`
   which is one of the 5 scoring dimensions per spec

## Open Questions for Design Phase

1. Should the miner's SourceAdapter protocol be the same as customer_discovery's,
   or a separate protocol? (Different: discovery takes a DomainCandidate as query
   input; miner takes an OperatorProfile)
2. How to implement deduplication — LLM-based semantic similarity or simpler
   heuristic (industry+workflow string match)?
3. Should scoring be a single LLM call per candidate or batch multiple candidates?
4. What constitutes a "known industry" for the integration test AC?
