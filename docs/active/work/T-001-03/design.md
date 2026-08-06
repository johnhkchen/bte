# Design: T-001-03 workflow-miner-core

## Decision 1: Source Adapter Protocol

### Options
A. **Reuse customer_discovery's SourceAdapter protocol** — same `make_queries(candidate)` / `fetch(scraper, queries)` interface.
B. **New MinerSourceAdapter protocol** — takes `OperatorProfile` instead of `DomainCandidate`, returns raw text chunks instead of `CommunityPost`.
C. **Shared base protocol with generic type parameter** — parameterize input/output types.

### Decision: B — New protocol

Rationale:
- The miner's adapters take an OperatorProfile (what CAN you do?) as context, not a
  DomainCandidate (what SHOULD we investigate?). Fundamentally different query generation.
- The miner adapters return raw source data (job postings, gig listings) that needs
  LLM analysis to identify workflows. Discovery adapters return community posts that
  are already about a known domain.
- Option C over-abstracts — the two modules share scraper usage but not data flow.
- Keeping protocols separate avoids coupling module evolution.

```python
@runtime_checkable
class MinerSourceAdapter(Protocol):
    source_name: str
    def make_queries(self, profile: OperatorProfile) -> list[str]: ...
    def fetch(self, scraper: Scraper, queries: list[str]) -> list[SourceDocument]: ...
```

## Decision 2: Internal Data Types

### SourceDocument — normalized raw input
```python
class SourceDocument(BaseModel):
    source: str        # "indeed", "upwork", "reddit"
    url: str
    title: str
    content: str       # extracted text
    metadata: dict[str, Any] = {}
```

Parallel to `CommunityPost` in customer_discovery. Same shape, different semantic
meaning — these are raw listings/posts that haven't been analyzed yet.

### WorkflowSignal — LLM Phase 1 output
```python
class WorkflowSignal(BaseModel):
    industry: str
    role: str
    workflow: str            # the manual process identified
    pain_indicators: list[str]  # quotes showing pain/expense
    automation_potential: str    # why this could be LLM-automated
    source: str
    url: str
```

### ScoredCandidate — LLM Phase 2 output (pre-dedup)
```python
class ScoredCandidate(BaseModel):
    industry: str
    role: str
    workflow: str
    pain_intensity: Score
    market_size: Estimate
    willingness_to_pay: Score   # new dimension
    capability_match: Score
    competition_density: Score
    evidence_quotes: list[str]
    evidence_urls: list[str]
    reasoning: str
```

## Decision 3: LLM Pipeline Architecture

### Options
A. **Single-pass**: feed all source docs + profile to one LLM call, get scored candidates.
B. **Two-phase map-reduce** (like discovery): Phase 1 extracts workflow signals per batch, Phase 2 scores + deduplicates.
C. **Three-phase**: extract → score individually → deduplicate+merge.

### Decision: B — Two-phase map-reduce

Rationale:
- Proven pattern from customer_discovery — same batching, same `llm.extract()`.
- Phase 1 (signal extraction) is embarrassingly parallel across source doc batches.
- Phase 2 (scoring + dedup) needs holistic view of all signals + operator profile.
- Three phases adds a scoring step that's better done in Phase 2 when the LLM has
  the full picture for relative scoring.

**Phase 1: Extract workflow signals**
- Input: batch of SourceDocuments
- Output: list of WorkflowSignal
- System prompt instructs: identify manual/expensive/repetitive production workflows
- Batched (5-10 docs per call) to stay within context limits

**Phase 2: Score and consolidate**
- Input: all WorkflowSignals + OperatorProfile
- Output: list of ScoredCandidate
- System prompt instructs: score on 5 dimensions, merge duplicates, rank
- Single call (cap signals at ~200, round-robin by source like discovery does)

## Decision 4: DomainCandidate Model Update

The `DomainCandidate` model in `core/models.py` is missing `willingness_to_pay`.
The spec's 5 scoring dimensions include it, and AC #5 requires all 5.

### Decision: Add `willingness_to_pay: Score` to DomainCandidate

This is a non-breaking additive change with a default value. Existing data won't
break because Pydantic handles missing fields with defaults.

```python
class DomainCandidate(BaseModel):
    ...
    willingness_to_pay: Score = Score(value=0.0, reasoning="not assessed")
    ...
```

Default ensures backward compatibility with existing DomainCandidate instances
(e.g., in customer_discovery tests).

## Decision 5: Deduplication Strategy

### Options
A. **LLM-based semantic dedup** — ask the LLM to merge similar workflows in Phase 2.
B. **Heuristic dedup** — normalize industry+workflow strings, merge exact matches.
C. **Hybrid** — LLM identifies similar workflows in Phase 2, Python merges evidence.

### Decision: A — LLM-based dedup in Phase 2

Rationale:
- The same workflow described differently across sources (e.g., "photo culling" vs
  "image selection and sorting") is the whole point of cross-source mining.
- String matching would miss these semantic overlaps.
- Phase 2 already sees all signals — adding "merge duplicates" to the prompt is
  natural. The LLM already does this well in discovery's Phase 2.
- Keep it simple: one LLM call handles scoring + dedup + ranking.

## Decision 6: Kill List Integration

### Options
A. **Pre-filter at query generation** — don't even search killed domains.
B. **Post-filter before storage** — mine everything, filter killed candidates at the end.
C. **Both** — inform query generation AND filter output.

### Decision: B — Post-filter

Rationale:
- Pre-filtering requires knowing the kill list at query time, complicating adapters.
- The kill list contains specific domain+workflow combinations, not search terms.
  An adapter searching for "manual processes in photography" might find a killed
  workflow alongside valid new ones — can't pre-filter at URL level.
- Post-filtering is simple: load killed candidates from DB, compare industry+workflow,
  drop matches. If needed, also pass kill list to the LLM in Phase 2 as context.
- Cost of mining a few extra signals that get filtered is negligible vs. added complexity.

## Decision 7: Source Adapters

### Job Posting Adapter (Indeed)
- Query: LLM generates Indeed search URLs from operator capabilities
- Fetch: scrape public Indeed search results pages (HTML)
- Parse: extract job titles, descriptions, requirements from HTML
- Signal: look for mentions of manual processes, repetitive tasks, high labor cost

### Freelancer Platform Adapter (Upwork)
- Query: LLM generates Upwork search URLs from operator capabilities
- Fetch: scrape public Upwork search results pages (HTML)
- Parse: extract gig titles, descriptions, budgets from HTML
- Signal: expensive recurring gigs indicate manual processes worth automating

### Reddit Adapter
- Query: LLM generates Reddit search URLs (subreddits where people discuss work processes)
- Fetch: JSON endpoint (like discovery), parse listings
- Parse: reuse `_parse_reddit_listing` patterns from discovery adapters
- Signal: people discussing slow/expensive/tedious workflows

## Rejected Alternatives

### Shared adapter base class (vs protocol)
Rejected — protocols with composition are the codebase convention. Base classes
would couple adapters unnecessarily. The adapters share no implementation, only interface.

### Storing intermediate pipeline data in DB
Rejected — only final DomainCandidate objects persist. Internal types
(SourceDocument, WorkflowSignal) are transient, same as discovery's approach.

### Separate scoring module
Rejected — scoring is integral to the miner's output. The spec says the miner
produces scored candidates. Extracting scoring into a separate module adds
indirection with no benefit at this stage.
