# Progress: T-001-04 Customer Discovery Engine Core

## Completed

### Step 1: Internal pipeline models — DONE
- Created `src/bte/modules/customer_discovery/models.py`
- Types: CommunityPost, ComplaintSnippet, ComplaintExtractionResult, PainPointAnalysis, DiscoveryAnalysisResult
- Imports from core.models verified

### Step 2: Source adapters — DONE
- Created `src/bte/modules/customer_discovery/adapters.py`
- SourceAdapter Protocol + RedditAdapter, ReviewSiteAdapter, StackExchangeAdapter
- Created `tests/test_discovery_adapters.py` — 20 tests, all passing
- Reddit JSON parsing, comment tree flattening, graceful failure
- Review site HTML extraction with source detection (g2 vs capterra)
- StackExchange API parsing with answer merging

### Step 3: LLM pipeline — DONE
- Created `src/bte/modules/customer_discovery/pipeline.py`
- extract_complaints(): Phase 1 map with configurable batch size
- build_pain_points(): Phase 2 reduce with cross-source validation prompting
- _cap_snippets(): Source-diverse round-robin capping at MAX_SNIPPETS=200
- Created `tests/test_discovery_pipeline.py` — 13 tests, all passing

### Step 4: Engine orchestrator — DONE
- Created `src/bte/modules/customer_discovery/engine.py`
- DiscoveryEngine class with per-adapter try/except graceful degradation
- DiscoveryError for total failure (all sources fail or return nothing)
- PainPointAnalysis → PainPoint conversion with evidence mapping
- Candidate status update to INVESTIGATING on success
- Updated `__init__.py` to re-export DiscoveryEngine, DiscoveryError
- Created `tests/test_discovery_engine.py` — 8 tests, all passing

### Step 5: Verification — DONE
- `uv run pytest` — 102 tests pass (41 new + 61 existing)
- `uv run ruff check src/bte/modules/customer_discovery/` — all checks passed
- Public API importable: `from bte.modules.customer_discovery import DiscoveryEngine, DiscoveryError`

## Deviations from Plan

None. Implementation followed the plan exactly.

## Files Created

| File | Lines | Purpose |
|------|-------|---------|
| `src/bte/modules/customer_discovery/models.py` | 64 | Internal pipeline types |
| `src/bte/modules/customer_discovery/adapters.py` | 209 | Source adapters (Reddit, G2/Capterra, StackExchange) |
| `src/bte/modules/customer_discovery/pipeline.py` | 148 | LLM map-reduce pipeline |
| `src/bte/modules/customer_discovery/engine.py` | 118 | Engine orchestrator |
| `tests/test_discovery_adapters.py` | 261 | 20 adapter tests |
| `tests/test_discovery_pipeline.py` | 196 | 13 pipeline tests |
| `tests/test_discovery_engine.py` | 238 | 8 integration tests |

## Files Modified

| File | Change |
|------|--------|
| `src/bte/modules/customer_discovery/__init__.py` | Re-export DiscoveryEngine, DiscoveryError |
