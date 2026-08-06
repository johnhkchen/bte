# Structure: T-001-03 workflow-miner-core

## Files Modified

### `src/bte/core/models.py`
- Add `willingness_to_pay: Score` field to `DomainCandidate`
- Default value: `Score(value=0.0, reasoning="not assessed")` for backward compat

## Files Created

### `src/bte/modules/workflow_miner/models.py`
Internal pipeline types. Not persisted — only `DomainCandidate` hits the DB.

```python
class SourceDocument(BaseModel):
    source: str              # "indeed", "upwork", "reddit"
    url: str
    title: str
    content: str
    metadata: dict[str, Any] = {}

class WorkflowSignal(BaseModel):
    industry: str
    role: str
    workflow: str
    pain_indicators: list[str]
    automation_potential: str
    source: str
    url: str

class SignalExtractionResult(BaseModel):
    signals: list[WorkflowSignal]

class ScoredCandidate(BaseModel):
    industry: str
    role: str
    workflow: str
    pain_intensity: Score
    market_size: Estimate
    willingness_to_pay: Score
    capability_match: Score
    competition_density: Score
    evidence_quotes: list[str]
    evidence_urls: list[str]
    reasoning: str

class MinerAnalysisResult(BaseModel):
    candidates: list[ScoredCandidate]
```

### `src/bte/modules/workflow_miner/adapters.py`
Source adapters for the three data sources.

```python
@runtime_checkable
class MinerSourceAdapter(Protocol):
    source_name: str
    def make_queries(self, profile: OperatorProfile) -> list[str]: ...
    def fetch(self, scraper: Scraper, queries: list[str]) -> list[SourceDocument]: ...

class IndeedAdapter:
    source_name = "indeed"
    # LLM generates Indeed search URLs from operator capabilities
    # Fetches HTML, parses job listings into SourceDocument

class UpworkAdapter:
    source_name = "upwork"
    # LLM generates Upwork search URLs from operator capabilities
    # Fetches HTML, parses gig listings into SourceDocument

class RedditMinerAdapter:
    source_name = "reddit"
    # LLM generates Reddit search URLs for workflow-related subreddits
    # Fetches JSON, parses listings (reusing patterns from discovery)
```

Each adapter:
- `make_queries(profile)`: uses `llm.complete()` with source-specific system prompt
  to generate search URLs from operator capabilities
- `fetch(scraper, queries)`: iterates URLs, calls `scraper.fetch()`, parses
  source-specific format into `SourceDocument` objects

### `src/bte/modules/workflow_miner/pipeline.py`
LLM pipeline — two-phase map-reduce.

```python
MAX_SIGNALS = 200

def extract_signals(
    docs: list[SourceDocument], batch_size: int = 5
) -> list[WorkflowSignal]:
    """Phase 1: Batch source documents → workflow signals via LLM."""

def score_candidates(
    signals: list[WorkflowSignal],
    profile: OperatorProfile,
) -> list[ScoredCandidate]:
    """Phase 2: All signals + profile → scored, deduplicated candidates."""

def _cap_signals(
    signals: list[WorkflowSignal], limit: int
) -> list[WorkflowSignal]:
    """Cap with source-diverse round-robin (same pattern as discovery)."""

def _format_extraction_prompt(docs: list[SourceDocument]) -> str: ...
def _format_scoring_prompt(
    signals: list[WorkflowSignal], profile: OperatorProfile
) -> str: ...
```

### `src/bte/modules/workflow_miner/miner.py`
Orchestrator — the top-level entry point.

```python
class MinerError(Exception): ...

class WorkflowMiner:
    def __init__(
        self,
        scraper: Scraper,
        conn: sqlite3.Connection,
        profile: OperatorProfile,
        adapters: list[MinerSourceAdapter] | None = None,
    ) -> None: ...

    def run(self) -> list[DomainCandidate]:
        """Full mining pipeline: fetch → extract → score → dedup → filter → store."""
        # 1. Fetch from all source adapters
        # 2. Extract workflow signals (Phase 1)
        # 3. Score and deduplicate (Phase 2)
        # 4. Filter against kill list
        # 5. Convert to DomainCandidate, store to DB
        # 6. Return new candidates

    def _fetch_all_sources(self) -> list[SourceDocument]: ...
    def _get_kill_list(self) -> set[str]: ...
    def _is_killed(self, candidate: ScoredCandidate, killed: set[str]) -> bool: ...
    def _to_domain_candidate(self, scored: ScoredCandidate) -> DomainCandidate: ...
```

### `tests/test_miner_pipeline.py`
Unit tests for the LLM pipeline functions.

- `TestExtractSignals`: tests batching, empty input, signal structure
- `TestScoreCandidates`: tests scoring output, empty input, profile inclusion in prompt
- `TestCapSignals`: tests round-robin source diversity, edge cases

### `tests/test_miner_adapters.py`
Unit tests for source adapters.

- `TestIndeedAdapter`: make_queries output format, fetch parses HTML
- `TestUpworkAdapter`: make_queries output format, fetch parses HTML
- `TestRedditMinerAdapter`: make_queries output format, fetch parses JSON
- All use `httpx.MockTransport` for HTTP, mock `llm.complete` for query generation

### `tests/test_miner.py`
Integration test for WorkflowMiner orchestrator.

- `TestWorkflowMiner.test_run_produces_candidates`: mock adapters + LLM, verify
  DomainCandidate output stored to DB
- `TestWorkflowMiner.test_kill_list_filtering`: pre-store killed candidates, verify
  they're excluded from output
- `TestWorkflowMiner.test_deduplication`: feed duplicate signals from different
  sources, verify consolidated output

## Module Boundary

### Public interface (from `__init__.py`)
```python
from bte.modules.workflow_miner.miner import WorkflowMiner, MinerError
```

### Internal (not exported)
- `models.py` types (SourceDocument, WorkflowSignal, etc.)
- `adapters.py` adapter classes
- `pipeline.py` functions

Callers (CLI, other modules) only interact via `WorkflowMiner.run()`.

## File Dependencies

```
core/models.py  ←  (add willingness_to_pay)
core/config.py  ←  (read OperatorProfile — no changes)
core/scraper.py ←  (use Scraper — no changes)
core/llm.py     ←  (use complete/extract — no changes)
core/db.py      ←  (use store_model/list_models — no changes)

workflow_miner/
  models.py     ←  imports from core.models (Score, Estimate)
  adapters.py   ←  imports from core.llm, core.scraper, core.config, .models
  pipeline.py   ←  imports from core.llm, core.config, .models
  miner.py      ←  imports from core.db, core.models, core.scraper, core.config,
                    .adapters, .pipeline, .models
```

No circular dependencies. Each file imports only from core or sibling files.
