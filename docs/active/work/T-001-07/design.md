# T-001-07 Design: Intelligence Layer Validation

## Decision: Two-Track Validation

The ticket has two distinct deliverables with different constraints:

1. **Manual validation** — Run real pipeline, evaluate output quality with human
   judgment. Requires live LLM + network. Cannot be automated in CI.
2. **CI integration test** — Exercise mine → discover pipeline end-to-end with
   mocked LLM. Must be deterministic and fast.

These are independent tracks. The integration test is code; the manual validation
is a documented procedure with recorded results.

## Track 1: CI Integration Test

### Option A: Single test file with realistic mock data

One new test file `tests/test_integration_mine_discover.py` that:
- Creates an operator profile
- Runs WorkflowMiner with FakeAdapters + mocked LLM → DomainCandidates
- Picks the top candidate
- Runs DiscoveryEngine with mock adapters + mocked LLM → PainPoints
- Asserts the full chain: profile → candidates → pain points with evidence linkage

**Pros**: Simple, mirrors real usage, easy to maintain. One file, one flow.
**Cons**: Mock data must be carefully crafted to be realistic enough to test
quality properties (user language specificity, channel concreteness, etc.).

### Option B: Parameterized tests with multiple scenarios

Same structure but parameterized across different operator profiles and domains
(e.g., photography workflow, legal workflow, SaaS workflow).

**Pros**: More coverage of edge cases.
**Cons**: More mock data to maintain. Diminishing returns — the LLM is mocked,
so we're really just testing data flow, not output quality.

### Option C: Shared fixture library

Extract mock data into a conftest.py fixture library shared across existing and
new tests.

**Pros**: DRY, consistent test data.
**Cons**: Over-engineering. Existing tests work fine with inline data. Adding a
shared fixture layer for one new test isn't justified.

**Decision: Option A.** A single integration test file with one well-crafted
scenario. The mock data should be realistic enough to verify:
- DomainCandidate flows into DiscoveryEngine
- PainPoint.domain_candidate_id links back to the candidate
- Evidence, user_language, persona, channels are populated
- Candidate status transitions to INVESTIGATING
- Both modules write to the same DB

This is a data-flow and contract test, not an output-quality test. Quality
evaluation belongs in Track 2.

## Track 2: Manual Validation

### Approach: Validation script + results documentation

Write a self-contained validation script (`scripts/validate_intelligence_layer.py`)
that:
1. Configures a realistic operator profile (the builder's actual capabilities)
2. Runs `bte mine` programmatically against 2+ source types
3. Displays candidates with scores and evidence
4. Takes the top candidate, runs `bte discover` programmatically
5. Displays pain points with user language, personas, channels
6. Writes structured output to `docs/active/work/T-001-07/validation-results.md`

The script is a convenience wrapper — the same thing could be done with CLI
commands. But having it scripted means results are reproducible and the
evaluation criteria are explicit.

**Operator profile**: The builder's real capabilities — Python/LLM tooling,
web scraping, data processing. This grounds the validation in reality rather
than synthetic scenarios.

**Evaluation rubric** (documented in results):
- Candidate viability: Would the operator actually pursue this?
- Evidence quality: Do quotes come from real sources? Are URLs valid?
- User language: Verbatim phrases or LLM-generated generic text?
- Persona specificity: Role + situation + behavior, not "marketing professional"
- Channel concreteness: Specific subreddit names, not "social media"

## Follow-Up Ticket Strategy

Any quality issues discovered during manual validation get filed as separate
tickets. Categories to watch for:
- Scoring calibration (pain_intensity always 0.8+, no discrimination)
- Query generation quality (adapters producing bad URLs)
- Deduplication failures (same workflow appearing twice)
- Persona vagueness (generic descriptions despite specific prompts)
- Channel hallucination (LLM inventing subreddit names)

## What We're NOT Doing

- **No end-to-end tests with real LLM**: Too slow, non-deterministic, costs money.
  Real LLM validation is the manual track.
- **No load testing**: Single-operator system, not relevant yet.
- **No adapter-specific integration tests**: Already covered in existing test files.
- **No changes to production code**: This ticket is validation, not modification.
  If issues are found, they go into follow-up tickets.
