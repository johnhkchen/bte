# Plan: T-001-03 workflow-miner-core

## Step 1: Add willingness_to_pay to DomainCandidate

**Files**: `src/bte/core/models.py`
**Changes**: Add `willingness_to_pay: Score` field with default
**Verification**: Run `uv run pytest` — existing tests must still pass (backward compat)
**Commit**: "Add willingness_to_pay field to DomainCandidate model"

## Step 2: Create internal pipeline models

**Files**: `src/bte/modules/workflow_miner/models.py`
**Changes**: Define SourceDocument, WorkflowSignal, SignalExtractionResult,
ScoredCandidate, MinerAnalysisResult
**Verification**: Import check — `python -c "from bte.modules.workflow_miner.models import ..."`
**Commit**: "Add workflow miner internal pipeline models"

## Step 3: Implement LLM pipeline functions

**Files**: `src/bte/modules/workflow_miner/pipeline.py`
**Changes**:
- `extract_signals(docs, batch_size)` — Phase 1 map: batch source docs → WorkflowSignal
- `score_candidates(signals, profile)` — Phase 2 reduce: signals + profile → ScoredCandidate
- `_cap_signals(signals, limit)` — round-robin source capping
- `_format_extraction_prompt(docs)` and `_format_scoring_prompt(signals, profile)`
- System prompts for both phases
**Verification**: Unit tests (Step 4)
**Commit**: "Implement workflow miner LLM pipeline"

## Step 4: Unit tests for pipeline

**Files**: `tests/test_miner_pipeline.py`
**Tests**:
- `TestExtractSignals`:
  - `test_extracts_from_single_batch` — mock llm.extract, verify signal output
  - `test_batching` — 12 docs / batch_size 5 = 3 LLM calls
  - `test_empty_docs` — no LLM calls, empty return
- `TestScoreCandidates`:
  - `test_scores_signals` — mock llm.extract, verify ScoredCandidate output
  - `test_empty_signals` — no LLM calls, empty return
  - `test_prompt_includes_profile` — verify operator profile appears in prompt
  - `test_prompt_includes_signals` — verify workflow signals appear in prompt
- `TestCapSignals`:
  - `test_no_cap_when_under_limit`
  - `test_caps_at_limit`
  - `test_round_robin_source_diversity`
  - `test_handles_uneven_sources`
**Verification**: `uv run pytest tests/test_miner_pipeline.py`
**Commit**: "Add unit tests for workflow miner pipeline"

## Step 5: Implement source adapters

**Files**: `src/bte/modules/workflow_miner/adapters.py`
**Changes**:
- `MinerSourceAdapter` protocol
- `IndeedAdapter`: LLM query gen → scrape HTML → parse job listings
- `UpworkAdapter`: LLM query gen → scrape HTML → parse gig listings
- `RedditMinerAdapter`: LLM query gen → fetch JSON → parse listings
**Verification**: Unit tests (Step 6)
**Commit**: "Implement workflow miner source adapters"

## Step 6: Unit tests for adapters

**Files**: `tests/test_miner_adapters.py`
**Tests**:
- `TestIndeedAdapter`:
  - `test_make_queries_returns_urls` — mock llm.complete, check URL format
  - `test_fetch_parses_html` — MockTransport with sample HTML, verify SourceDocument
  - `test_fetch_handles_failure` — 404 response, empty return
- `TestUpworkAdapter`:
  - Same pattern as Indeed
- `TestRedditMinerAdapter`:
  - `test_make_queries_returns_reddit_urls`
  - `test_fetch_parses_json_listing`
  - `test_fetch_handles_failure`
**Verification**: `uv run pytest tests/test_miner_adapters.py`
**Commit**: "Add unit tests for workflow miner adapters"

## Step 7: Implement WorkflowMiner orchestrator

**Files**: `src/bte/modules/workflow_miner/miner.py`
**Changes**:
- `WorkflowMiner.__init__(scraper, conn, profile, adapters)`
- `WorkflowMiner.run()` — full pipeline: fetch → extract → score → kill filter → store
- `_fetch_all_sources()` — iterate adapters, collect SourceDocuments
- `_get_kill_list()` — load killed DomainCandidates from DB
- `_is_killed(candidate, killed)` — check industry+workflow against kill set
- `_to_domain_candidate(scored)` — convert ScoredCandidate → DomainCandidate
**Verification**: Integration tests (Step 8)
**Commit**: "Implement WorkflowMiner orchestrator"

## Step 8: Update __init__.py and write integration tests

**Files**:
- `src/bte/modules/workflow_miner/__init__.py` — export WorkflowMiner, MinerError
- `tests/test_miner.py`
**Tests**:
- `TestWorkflowMiner`:
  - `test_run_produces_candidates` — mock adapters + LLM, verify DomainCandidate
    objects stored in DB with correct fields
  - `test_kill_list_filtering` — pre-store killed candidates, verify excluded
  - `test_deduplication` — feed duplicate signals, verify consolidated output
  - `test_all_scoring_dimensions` — verify all 5 dimensions present on output
  - `test_evidence_trails` — verify evidence list populated with source URLs
**Verification**: `uv run pytest tests/test_miner.py`
**Commit**: "Add WorkflowMiner integration tests and public exports"

## Step 9: Full test suite + lint

**Verification**:
- `uv run pytest` — all tests pass
- `uv run ruff check src/` — no lint errors
**Commit**: Fix any issues found

## Testing Strategy Summary

| Layer | What | How |
|-------|------|-----|
| Pipeline | Scoring, batching, dedup, capping | Mock `llm.extract`, verify prompts and output structure |
| Adapters | Query gen, HTML/JSON parsing | Mock `llm.complete` + `httpx.MockTransport` |
| Orchestrator | End-to-end flow, kill list, DB storage | Mock adapters + LLM, `:memory:` SQLite |
| Scoring algorithm | All 5 dimensions present, 0-1 range | Assert on ScoredCandidate/DomainCandidate fields |

No live HTTP or LLM calls in any test. All external dependencies mocked.
