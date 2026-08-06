# T-002-04 Design: Portfolio Manager Core

## Decision 1: Recommendation Engine Architecture

### Options Considered

**A. Pure rules-based**: deterministic thresholds on score + trajectory → recommendation.
Simple, testable, but can't generate nuanced pivot reasoning.

**B. Pure LLM**: feed all data to LLM, get back recommendation. Flexible but
non-deterministic, hard to test, expensive per experiment.

**C. Rules-based classification + LLM reasoning (chosen)**. Deterministic rules produce
the recommendation type (`double_down`, `continue`, `pivot`, `kill`). LLM generates
the natural-language reasoning, pivot suggestions, and briefing narrative. Best of both:
testable core logic, nuanced explanations.

### Rationale
The spec says "recommendation engine (rules-based + LLM reasoning for nuanced pivot
suggestions)." Option C matches this directly. Rules handle the four-way classification
reliably. LLM adds value where human judgment matters — explaining *why* and suggesting
*what to pivot to*.

## Decision 2: Recommendation Classification Rules

Each experiment gets classified by combining `CompositeScore.overall`, per-dimension
scores, `SignalTrajectory`, and kill criteria status.

**Kill**: any kill criteria breached (metric below threshold AND past timeframe), OR
trajectory DECLINING with overall score below 0.3. Kill criteria are sacred — checked
first.

**Double down**: overall score ≥ 0.6 AND trajectory RISING. Strong signal getting
stronger.

**Pivot**: overall score < 0.6 AND at least one dimension ≥ 0.6 (something is working,
but the whole isn't). Mixed signal with a bright spot.

**Continue**: everything else. Signal present but not decisive in either direction. Also
the default for early experiments (< 7 days old) unless kill criteria are breached.

These thresholds will be constants in the module, not config values. They can be
promoted to config later if needed.

### Kill Criteria Metric Mapping

Map `KillCriteria.metric` to `CompositeScore` fields by name. Known mappings:
`demand` → `scores.demand`, `engagement` → `scores.engagement`,
`willingness_to_pay` → `scores.willingness_to_pay`,
`organic_growth` → `scores.organic_growth`, `overall` → `scores.overall`.

If the metric doesn't match a known dimension, the kill criterion is flagged as
"unresolvable" in the recommendation but doesn't auto-trigger kill. The operator set it
with a custom metric — the PM notes it needs manual review.

Timeframe check: `datetime.now() - experiment.created_at > timedelta(days=timeframe_days)`.
Kill criteria only trigger after the timeframe has elapsed (the experiment gets the
specified runway before being judged).

## Decision 3: Portfolio-Level Analysis

Four analyses, each a pure function on the list of experiments + pipeline data:

1. **Over-investment detection**: if any single experiment has been active for > 2× the
   median age of active experiments, flag it. Also flag if active count exceeds
   `max_concurrent_experiments`.

2. **Pipeline health**: count `DomainCandidate` with status `NEW` or `INVESTIGATING`,
   count `PainPoint`s without linked experiments. Report ratio of pipeline to active.

3. **Experiment velocity**: count experiments created in last 30 days vs. killed in last
   30 days. Healthy = creating at least as many as killing.

4. **Resource allocation**: simple proportional recommendation. Experiments recommended
   `double_down` get 2× share, `continue` gets 1× share, `pivot` gets 1× share (for
   the pivot work), `kill` gets 0× share. Normalize to percentages.

## Decision 4: Weekly Review Briefing

Two-phase generation:

**Phase 1 (deterministic)**: assemble structured data — per-experiment metrics,
recommendations, portfolio analysis, pipeline summary. All pure functions.

**Phase 2 (LLM)**: feed the structured data to `llm.complete()` with a system prompt
that produces the markdown briefing. The LLM adds narrative, connects dots between
experiments, and generates pivot suggestions for `pivot` recommendations.

Using `llm.complete()` (not `extract()`) for the briefing because the output is
free-form markdown, not structured data. For pivot suggestions specifically, use
`llm.extract()` to get structured `PivotSuggestion` objects.

## Decision 5: Decision Recording

**`ReviewDecision` model** stored in a new `review_decisions` table:
- `id`: sequential `RD-001` format.
- `experiment_id`: which experiment.
- `review_date`: when.
- `recommendation`: what the PM recommended (the enum value).
- `decision`: what the operator actually decided.
- `override_reason`: populated when decision ≠ recommendation.
- `notes`: optional operator notes.

One `ReviewDecision` per experiment per review cycle. The `PortfolioReview` model is
the full review object but is NOT persisted — it's generated on demand and presented
to the operator. Only the decisions (the operator's responses) are stored.

## Decision 6: Module Organization

```
portfolio_manager/
  __init__.py          # Re-export public API
  models.py            # Recommendation, ReviewDecision, PortfolioReview, etc.
  recommendations.py   # Rules-based classification + kill criteria checking
  analysis.py          # Portfolio-level analysis functions
  review.py            # Briefing generation orchestrator (calls LLM)
```

All functions are stateless, `conn` as first parameter. The `review.py` module
orchestrates: score all → classify each → analyze portfolio → generate briefing.

## Rejected Alternatives

- **Storing full PortfolioReview in DB**: overkill. Reviews are generated on demand.
  Only decisions (the operator's actual choices) are persisted.
- **Complex resource tracking**: no existing infrastructure for time tracking. Keep it
  simple — recommend proportional allocation based on recommendation types.
- **Configurable recommendation thresholds**: premature. Hardcode as module constants.
  Easy to extract to config later if operators need tuning.
- **Async LLM calls**: project convention is all-sync.
- **Separate table per model**: follow existing pattern of one table for the new
  entity type (`review_decisions`).
