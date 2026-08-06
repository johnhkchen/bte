# T-001-07 Structure: Intelligence Layer Validation

## New Files

### 1. `tests/test_integration_mine_discover.py`

End-to-end integration test: mine → discover with mocked LLM.

```
TestMineToDiscover:
    test_full_pipeline_mine_then_discover()
        - Create operator profile
        - Run WorkflowMiner with 2 FakeAdapters (indeed + reddit)
        - Mock LLM: Phase 1 returns 3 signals, Phase 2 returns 2 candidates
        - Assert: 2 DomainCandidates in DB with status=NEW
        - Pick top candidate by composite score
        - Run DiscoveryEngine with 2 mock adapters (reddit + g2)
        - Mock LLM: Phase 1 returns 4 snippets, Phase 2 returns 2 pain points
        - Assert: 2 PainPoints in DB linked to candidate
        - Assert: candidate status = INVESTIGATING

    test_pain_point_quality_properties()
        - Same pipeline setup
        - Assert: each pain point has non-empty user_language (list)
        - Assert: each persona has role, industry, description (all non-empty)
        - Assert: each pain point has >= 1 channel with specific name
        - Assert: each pain point has >= 1 evidence URL
        - Assert: domain_candidate_id matches the mined candidate

    test_evidence_chain_integrity()
        - Same pipeline setup
        - Assert: candidate evidence URLs are valid URLs (scheme + host)
        - Assert: pain point evidence URLs are valid URLs
        - Assert: candidate evidence quotes are non-empty strings
```

**Internal helpers** (module-level, not exported):
- `_make_conn()` — `:memory:` SQLite with `init_db()`
- `_make_scraper()` — httpx.MockTransport returning HTML
- `_make_profile()` — realistic OperatorProfile
- `_fake_miner_llm_responses()` — returns [SignalExtractionResult, MinerAnalysisResult]
- `_fake_discovery_llm_responses()` — returns [ComplaintExtractionResult, DiscoveryAnalysisResult]
- `FakeAdapter` classes for both miner and discovery adapters

### 2. `scripts/validate_intelligence_layer.py`

Manual validation runner. Not a test — a script for human-supervised runs.

```
main():
    1. Build operator profile (hardcoded realistic profile)
    2. Initialize DB + scraper
    3. Run WorkflowMiner with real adapters
    4. Print candidate summary table
    5. Select top candidate
    6. Run DiscoveryEngine with real adapters
    7. Print pain point details
    8. Write results to validation-results.md
```

Uses real LLM + real network. Requires `ANTHROPIC_API_KEY` env var.

### 3. `docs/active/work/T-001-07/validation-results.md`

Output of manual validation. Structure:

```
# Validation Results

## Operator Profile
(what was configured)

## Mining Results
- Source types used
- Number of candidates
- Per-candidate: industry, workflow, composite score, evidence summary
- Viability assessment (which ones are recognized as viable)

## Discovery Results
- Selected candidate
- Per-pain-point: description, user language, persona, channels
- Quality assessment per acceptance criterion

## Issues Found
- Scoring/analysis quality problems
- Follow-up ticket references

## Conclusions
- What worked, what was garbage, what needs tuning
```

## Modified Files

### 4. `docs/active/tickets/T-001-07.md`

Phase field updates as work progresses. No content changes.

## File Dependency Order

No ordering constraints between the test file and the validation script —
they're independent. The validation results file is produced by running the
script.

```
test_integration_mine_discover.py  (independent, CI)
validate_intelligence_layer.py     (independent, manual)
validation-results.md              (output of script)
```

## Module Boundaries

The integration test imports from:
- `bte.modules.workflow_miner.miner` (WorkflowMiner, MinerError)
- `bte.modules.workflow_miner.models` (SignalExtractionResult, etc.)
- `bte.modules.customer_discovery.engine` (DiscoveryEngine)
- `bte.modules.customer_discovery.models` (ComplaintExtractionResult, etc.)
- `bte.core.models` (DomainCandidate, PainPoint, etc.)
- `bte.core.db` (init_db, list_models, store_model)
- `bte.core.config` (OperatorProfile, Capability)
- `bte.core.scraper` (Scraper)

No new public interfaces. No changes to existing module boundaries.

The validation script imports the same modules and uses them directly
(not through CLI) for cleaner programmatic control.
