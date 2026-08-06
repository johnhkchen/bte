# T-001-07 Plan: Intelligence Layer Validation

## Step 1: Write integration test — test_integration_mine_discover.py

Create `tests/test_integration_mine_discover.py` with:

- Realistic mock data: operator profile (Python/LLM dev with web/data skills),
  source documents (job postings, reddit threads), LLM responses (signals,
  scored candidates, complaint snippets, pain point analyses).
- `test_full_pipeline_mine_then_discover`: Run WorkflowMiner → pick top
  candidate → run DiscoveryEngine. Verify DB state at each stage.
- `test_pain_point_quality_properties`: Verify user_language, personas,
  channels, evidence are populated and specific.
- `test_evidence_chain_integrity`: Verify URLs are valid, quotes non-empty,
  domain_candidate_id linkage correct.

**Verify**: `uv run pytest tests/test_integration_mine_discover.py -v`

## Step 2: Write validation script — scripts/validate_intelligence_layer.py

Create `scripts/validate_intelligence_layer.py`:

- Hardcode a realistic operator profile matching the builder's actual skills.
- Initialize real DB + Scraper.
- Run WorkflowMiner with default adapters (indeed + reddit, skip upwork for
  reliability — Upwork blocks scrapers aggressively).
- Print candidate table.
- Select top candidate by composite score.
- Run DiscoveryEngine with default adapters.
- Print pain point details.
- Write structured results to validation-results.md.

**Verify**: Script runs without crashing (dry-run with mock if no API key).

## Step 3: Run manual validation

Execute the validation script with a live API key:

```bash
ANTHROPIC_API_KEY=... uv run python scripts/validate_intelligence_layer.py
```

Evaluate output against acceptance criteria:
- 5+ candidates with non-trivial evidence?
- 1+ operator-recognized viable candidate?
- Specific user language (not generic)?
- Personas with role + situation + behavior?
- Concrete channel recommendations?
- Evidence trails to real sources?

## Step 4: Document results

Write `docs/active/work/T-001-07/validation-results.md` with:
- Operator profile used
- Mining results (candidates, scores, evidence)
- Discovery results (pain points, user language, personas, channels)
- Quality assessment per criterion
- Issues found
- What worked, what was garbage, what needs tuning

## Step 5: File follow-up tickets

For each quality issue found in Step 4, create a ticket in
`docs/active/tickets/` with appropriate context and acceptance criteria.

## Step 6: Run full test suite

```bash
uv run pytest
uv run ruff check src/
```

Verify no regressions.

## Testing Strategy

- **Integration test** (Step 1): Mocked LLM, deterministic, runs in CI.
  Tests data flow and contracts, not output quality.
- **Manual validation** (Steps 3-4): Real LLM, evaluates output quality
  against spec criteria. Results documented, not automated.
- **Regression** (Step 6): Full suite confirms no breakage.
