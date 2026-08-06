# T-002-06 Design: Signal Infrastructure Validation

## Decision: Single integration test file with scenario-driven structure

### Options Considered

**Option A: Multiple small test files per acceptance criterion**
One file per AC (test_ac1_experiments.py, test_ac2_signals.py, ...). Pros: isolation.
Cons: massive duplication of setup, doesn't actually test the *pipeline* — just
re-tests individual pieces with different data. This is what existing unit tests
already do.

**Option B: Single integration test with shared scenario state** (Chosen)
One file `tests/test_integration_signal_pipeline.py` that builds up a realistic
scenario across test classes, with shared fixtures providing the "world" state.
Each test class maps to an acceptance criterion. Tests within a class exercise
that criterion's specific assertions.

Rejected because of shared state risk? No — pytest fixtures with `scope="module"`
give us a single DB setup, and tests are read-only against it after the setup phase.
Mutations (like recording decisions) go in isolated tests with their own connections.

**Option C: Single monolithic test function**
One giant test that walks through the entire pipeline. Pros: simplicity. Cons:
failure localization is terrible — if step 3 fails, you can't tell what broke.

### Chosen Approach: Option B

#### Test Scenario Design

Two experiments with contrasting trajectories:

**Experiment A — "Strong Performer" (EXP-001)**
- Pain point: "Manual invoice processing takes 4 hours per week"
- Kill criteria: demand < 0.3 after 14 days
- Signals: strong demand, good engagement, some WTP, emerging organic growth
- Expected outcome: scores high, RISING trajectory, DOUBLE_DOWN recommendation

**Experiment B — "Underperformer" (EXP-002)**
- Pain point: "Scheduling meetings across time zones is painful"
- Kill criteria: demand < 0.4 after 14 days, overall < 0.3 after 21 days
- Signals: weak demand, low engagement, no WTP signals, no organic growth
- Expected outcome: scores low, DECLINING trajectory, KILL recommendation (criteria breach)

This pair covers every AC naturally:
- AC1: Both experiments created from pain points ✓
- AC2: 5+ signals each, mixed types/sources ✓
- AC3: Scoring produces expected composite scores; Exp A > Exp B ✓
- AC4: Exp B triggers kill alert; Exp A triggers advance alert ✓
- AC5: Review shows both; kill for B, double-down for A ✓
- AC6: Accept kill for B, override recommendation for A ✓

#### Signal Data Design

**Experiment A signals (Round 1 — early signals):**
1. demand/mve_analytics: `{"page_views": 150}` → count, normalized ~0.5 (cap 20 applies to avg)
   Wait — 150/20 = 7.5 → capped at 1.0. Too high for "early." Use lower counts.
   `{"signups": 8}` → 8/20 = 0.4
2. engagement/conversation: `{"interested": True}` → bool → 1.0
3. demand/outreach_response: `{"open_rate": 0.45}` → rate → 0.45

**Experiment A signals (Round 2 — strengthening):**
4. willingness_to_pay/conversation: `{"would_pay": True, "amount": 50}` →
   mixed bool+numeric. Booleans ignored when numerics present. 50/20=2.5→capped 1.0
   Wait — need to re-check normalization. `_normalize_signal_value`: extracts bools
   and numerics separately. "Pure boolean signal" only if booleans and NOT numerics.
   So `{"would_pay": True, "amount": 50}` → numerics=[50.0], avg=50.0, >1 → 50/20=2.5→1.0
5. organic_growth/partnership: `{"referrals": 3}` → 3/20=0.15
6. demand/operator_annotation: `{"rating": 0.8}` → rate → 0.8
7. engagement/prototype_usage: `{"sessions": 12, "avg_duration": 8}` → avg=(12+8)/2=10, 10/20=0.5

**Experiment B signals (Round 1):**
1. demand/mve_analytics: `{"signups": 2}` → 2/20=0.1
2. engagement/outreach_response: `{"open_rate": 0.15}` → 0.15

**Experiment B signals (Round 2 — still weak):**
3. demand/conversation: `{"interested": False}` → bool → 0.0
4. engagement/operator_annotation: `{"note": "nobody is engaging"}` → qualitative → 0.5
5. demand/mve_analytics: `{"signups": 1}` → 1/20=0.05

Expected scores after scoring:
- Exp A demand: avg(0.4, 0.45, 0.8) = 0.55
- Exp A engagement: avg(1.0, 0.5) = 0.75
- Exp A wtp: 1.0
- Exp A organic: 0.15
- Exp A overall: 0.25*(0.55+0.75+1.0+0.15) = 0.6125

- Exp B demand: avg(0.1, 0.0, 0.05) = 0.05
- Exp B engagement: avg(0.15, 0.5) = 0.325
- Exp B wtp: 0.0 (no signals)
- Exp B organic: 0.0 (no signals)
- Exp B overall: 0.25*(0.05+0.325+0+0) = 0.09375

#### Trajectory Testing

Score each experiment twice (once after round 1 signals, once after round 2).
- Exp A round 1 overall ≈ 0.25*(0.425+1.0+0+0) = 0.356
  Round 2 overall ≈ 0.613 → delta = +0.257 > 0.05 → RISING ✓
- Exp B round 1 overall ≈ 0.25*(0.1+0.15+0+0) = 0.0625
  Round 2 overall ≈ 0.094 → delta = +0.031 < 0.05 → FLAT
  Hmm, Exp B doesn't decline. Need negative trajectory for kill rule.

Fix: Set Exp B's scores directly before final scoring to force DECLINING trajectory.
Actually simpler: record round 1 signals, score, record round 2 signals that are
weaker, score again. The average includes all signals, so adding weak signals drags
the average down only if they're lower than the current average.

Better approach: Use `_make_experiment` pattern to set pre-existing scores on the
experiment, then score. But `score_experiment` recalculates from ALL signals — it
doesn't use the stored score. The stored score is just updated as output.

For trajectory: `_compute_trajectory` compares current overall to the *latest
snapshot's* overall. So if we score once with some signals (snapshot 1), then add
weaker signals and score again (snapshot 2), the new average (all signals) could be
different from snapshot 1's average.

For Exp B to decline: round 1 signals should give a higher average than round 2
(all signals). So round 1 should have relatively better signals, and round 2 adds
signals that pull the average down.

Revised Exp B signals:
Round 1: demand `{"signups": 5}` → 0.25, engagement `{"open_rate": 0.35}` → 0.35
Round 1 scores: demand=0.25, eng=0.35, wtp=0, og=0, overall=0.15

Round 2 (add weak signals): demand `{"interested": False}` → 0.0,
engagement `{"note": "nobody engaging"}` → 0.5, demand `{"signups": 1}` → 0.05
Round 2 scores: demand=avg(0.25,0.0,0.05)=0.1, eng=avg(0.35,0.5)=0.425, wtp=0, og=0
Overall = 0.25*(0.1+0.425)=0.131

Delta = 0.131 - 0.15 = -0.019 → less than -0.05? No. Need bigger decline.

Make round 1 stronger: demand `{"signups": 12}` → 0.6, engagement `{"sessions": 8}` → 0.4
Round 1: demand=0.6, eng=0.4, overall=0.25*(0.6+0.4)=0.25

Round 2 add: demand `{"interested": False}` → 0.0, demand `{"signups": 1}` → 0.05,
engagement `{"note": "dead"}` → 0.5
Round 2: demand=avg(0.6,0.0,0.05)=0.217, eng=avg(0.4,0.5)=0.45, overall=0.25*(0.217+0.45)=0.167

Delta = 0.167 - 0.25 = -0.083 → DECLINING ✓

Good. After that, with overall=0.167 < 0.3 and DECLINING trajectory, rule 2 fires → KILL.
And with kill criteria demand<0.4 after 14 days: demand=0.217 < 0.4 → also fires.

#### LLM Mocking Strategy

Mock two functions:
- `bte.modules.portfolio_manager.review.llm.complete` → return static briefing string
- `bte.modules.portfolio_manager.review.llm.extract` → return `PivotSuggestion`

These are already mocked in existing tests with the same patch paths.

#### Test Structure

```python
class TestIntegrationSetup:
    """AC1+AC2: Create experiments and record signals."""

class TestIntegrationScoring:
    """AC3: Score experiments and verify composites + trajectory."""

class TestIntegrationThresholds:
    """AC4: Threshold evaluation produces correct alerts."""

class TestIntegrationAssessments:
    """AC4 continued: Assessments identify working/not_working correctly."""

class TestIntegrationPortfolioReview:
    """AC5: Full portfolio review with recommendations."""

class TestIntegrationDecisions:
    """AC6: Accept and override decision flow."""
```

Module-scoped fixture builds the full scenario (experiments, signals, scores).
Each class reads from this shared state. Decision tests use separate connections.

#### Results Documentation

Write `docs/active/work/T-002-06/results.md` after running the integration test.
Document:
- Whether scoring weights need adjustment
- Whether kill criteria timeframes are reasonable
- Whether recommendation thresholds produce sensible classifications
- Any edge cases or quality issues → file follow-up tickets

### What Was Rejected

- **Using real LLM calls**: Too slow, non-deterministic, costs money. Mock is correct.
- **Separate test per signal**: Over-granular. The unit tests already cover individual
  signal recording. The integration test should exercise the aggregate behavior.
- **Conftest shared fixtures**: Overkill for a single test file. Module-scoped fixtures
  within the file are simpler and self-contained.
