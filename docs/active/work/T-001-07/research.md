# T-001-07 Research: Intelligence Layer Validation

## What This Ticket Is

End-to-end validation of the mine → discover pipeline against real data. Two
deliverables: (1) manual validation with live LLM + scraping to evaluate output
quality, and (2) integration tests with mocked LLM for CI regression coverage.

## Pipeline Architecture

### Workflow Miner (1A): `src/bte/modules/workflow_miner/`

Three-phase pipeline orchestrated by `WorkflowMiner.run()` in `miner.py`:

1. **Fetch** — Adapters (`IndeedAdapter`, `UpworkAdapter`, `RedditMinerAdapter`)
   generate search queries via LLM, fetch via `Scraper`, return `SourceDocument`s.
2. **Extract signals** (`pipeline.extract_signals`) — Batches docs (size=5), LLM
   extracts `WorkflowSignal` objects (industry, role, workflow, pain indicators).
   Capped at 200 signals with source-diverse round-robin.
3. **Score & dedup** (`pipeline.score_candidates`) — Single LLM call over all
   signals + operator profile → `ScoredCandidate` objects with 5 scoring
   dimensions. Merges duplicates across sources. Returns 5-20 ranked candidates.
4. **Kill filter** — Exact string match then LLM fuzzy semantic match against
   killed domains. Conservative bias (fail-open).

Output: `list[DomainCandidate]` stored in `domain_candidates` table.

### Customer Discovery (1B): `src/bte/modules/customer_discovery/`

Two-phase pipeline orchestrated by `DiscoveryEngine.run()` in `engine.py`:

1. **Fetch** — Adapters (`RedditAdapter`, `ReviewSiteAdapter`, `StackExchangeAdapter`)
   generate queries from candidate's industry/role/workflow, fetch `CommunityPost`s.
2. **Extract complaints** (`pipeline.extract_complaints`) — Batches posts (size=5),
   LLM extracts `ComplaintSnippet` objects with verbatim user language. Capped at
   200 snippets with source-diverse round-robin.
3. **Cluster & analyze** (`pipeline.build_pain_points`) — Single LLM call clusters
   snippets into 3-8 `PainPointAnalysis` objects with persona, channels, WTP,
   current solutions. Cross-source complaints weighted higher.

Output: `list[PainPoint]` stored in `pain_points` table. Candidate status →
INVESTIGATING.

## Data Models (core/models.py)

**DomainCandidate**: id, industry, role, workflow, 5 scoring dimensions (Score/Estimate),
evidence (list[Evidence] with source/url/quote), status (DomainStatus enum),
kill_reason.

**PainPoint**: id, domain_candidate_id, description, user_language (list[str] of
verbatim quotes), frequency/intensity (Score), current_solutions (list[Solution]),
willingness_to_pay (Estimate), persona (Persona with role/industry/description),
channels (list[Channel] with name/type), evidence (list[Evidence]).

## Infrastructure

- **Scraper** (`core/scraper.py`): robots.txt compliance, per-domain rate limiting
  (1 req/sec), SQLite response cache (1hr TTL), exponential backoff retry, HTML
  text extraction via BeautifulSoup.
- **LLM** (`core/llm.py`): `extract(prompt, model_class, system=)` → Pydantic
  validated JSON. Model: claude-sonnet-4-5, temp: 0.0, max_tokens: 8192.
- **DB** (`core/db.py`): SQLite, JSON blob storage. `store_model()`, `load_model()`,
  `list_models()`.
- **Config** (`core/config.py`): `OperatorProfile` with capabilities, tools,
  delivery_speed, quality_tier, domain_experience, strengths, constraints.

## CLI Commands

- `bte mine [--sources S] [--limit N]` — Runs WorkflowMiner, prints candidate table.
- `bte discover <candidate_id>` — Runs DiscoveryEngine, prints pain point table.
- `bte candidates list|show|promote` — Browse/manage candidates.
- `bte pain-points list|show` — Browse pain points.
- `bte init` — Configure operator profile.

## Existing Test Coverage

**Unit tests** (per-module): `test_miner_pipeline.py`, `test_miner_adapters.py`,
`test_discovery_pipeline.py`, `test_discovery_adapters.py`.

**Orchestrator tests**: `test_miner.py` (7 tests), `test_discovery_engine.py` (7 tests).
Each mocks LLM via `patch("...pipeline.llm.extract")` and adapters via
`FakeAdapter`/`MagicMock`. Covers: full pipeline, scoring dimensions, evidence
trails, kill filtering, dedup, error cases, status updates.

**CLI tests**: `test_cli_mine.py`, `test_cli_discover.py`. Use Click test runner.

**What's missing**: No test exercises the full mine → discover pipeline end-to-end
(miner produces candidates, discovery consumes them). Each module is tested in
isolation. The ticket explicitly asks for this.

## Validation Criteria Mapping

| Acceptance Criterion | Validation Method |
|---|---|
| Real operator profile | Manual: configure via `bte init` or direct JSON |
| Mine against 2+ source types | Manual: `bte mine --sources indeed,reddit` |
| 5+ candidates with non-trivial evidence | Manual: inspect `bte candidates list` + `show` |
| 1+ operator-recognized viable candidate | Manual: human judgment call |
| Discovery produces specific user language | Manual: inspect `bte pain-points show` |
| Personas specific enough to act on | Manual: check role+situation+behavior |
| Channel recommendations concrete | Manual: check for specific subreddit names |
| Evidence trails link to real sources | Manual: click evidence URLs |
| Integration tests (mocked LLM, CI) | Code: new test file |
| Document results | Artifact: validation-results.md |
| Follow-up tickets | Artifacts: new ticket files |

## Key Risks

1. **Scraping fragility**: Indeed/Upwork may block or return CAPTCHAs. Reddit JSON
   API is more reliable but rate-limited. Review sites may have anti-bot measures.
2. **LLM output variance**: Even at temp=0.0, structured extraction can produce
   different field values across runs. Validation needs to evaluate patterns, not
   exact values.
3. **Query quality depends on operator profile**: Vague profile → vague queries →
   poor results. Validation profile needs real, specific capabilities.
4. **robots.txt gotcha**: `RobotFileParser` with no rules returns `False` for
   `can_fetch()`, and UA matching uses product token only (see MEMORY.md).

## Files Relevant to This Ticket

```
src/bte/modules/workflow_miner/miner.py       # Miner orchestrator
src/bte/modules/workflow_miner/pipeline.py     # Miner LLM phases
src/bte/modules/workflow_miner/adapters.py     # Source adapters
src/bte/modules/customer_discovery/engine.py   # Discovery orchestrator
src/bte/modules/customer_discovery/pipeline.py # Discovery LLM phases
src/bte/modules/customer_discovery/adapters.py # Source adapters
src/bte/core/models.py                        # Data contracts
src/bte/core/config.py                        # Operator profile
src/bte/core/scraper.py                       # HTTP infrastructure
src/bte/core/llm.py                           # LLM wrapper
src/bte/cli/mine.py                           # CLI mine command
src/bte/cli/discover.py                       # CLI discover command
tests/test_miner.py                           # Existing miner tests
tests/test_discovery_engine.py                # Existing discovery tests
```
