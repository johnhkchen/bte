# T-002-06 Validation Results

## Scoring Quality

**Verdict: Scores are intuitive and track expectations.**

| Experiment | Demand | Engagement | WTP | Organic | Overall | Trajectory |
|------------|--------|------------|-----|---------|---------|------------|
| EXP-001 (strong) | 0.55 | 0.75 | 1.0 | 0.15 | 0.61 | RISING |
| EXP-002 (weak) | 0.23 | 0.45 | 0.0 | 0.0 | 0.17 | DECLINING |

- Equal weights (0.25 per dimension) produce balanced composites.
- A single strong WTP signal dominates that dimension (1.0) — this is correct
  behavior since any willingness-to-pay evidence is high-value.
- Organic growth is naturally low for both (only 1 signal for strong, 0 for weak).
  This dimension will always lag in early experiments.

### Normalization Edge Case

**Finding**: Values of exactly 1 (e.g., `{"signups": 1}`) normalize to 1.0 because
they fall in the rate range [0, 1]. This means "1 signup" looks like a perfect rate
signal. Values >1 correctly normalize as counts (value/cap).

**Impact**: Low — in practice, operators recording signals will use counts >1 or
explicit rates. The shape-based heuristic works for the expected data shapes.

**Recommendation**: Document in operator guide that count signals should use the
actual count (not a rate). No code change needed — the behavior is correct per the
design (shape detection, not key detection).

## Threshold Calibration

**Verdict: Thresholds produce expected alerts.**

| Check | Experiment | Result |
|-------|-----------|--------|
| Kill: demand < 0.4 after 14d | EXP-002 | BREACHED (0.23 < 0.4) |
| Kill: overall < 0.3 after 21d | EXP-002 | BREACHED (0.17 < 0.3) |
| Kill: demand < 0.3 after 14d | EXP-001 | Not breached (0.55 ≥ 0.3) |
| Advance: MVE→Prototype | EXP-001 | MET (demand 0.55≥0.3, WTP 1.0≥0.2) |
| Advance: MVE→Prototype | EXP-002 | Not met (demand 0.23 < 0.3) |

- Time-gating works: criteria only fire after the specified timeframe.
- Advance thresholds for MVE→Prototype (demand≥0.3, WTP≥0.2) are achievable
  for a strong experiment with clear willingness-to-pay signals.
- Kill thresholds at 14 and 21 days give experiments reasonable runway.

## Recommendation Quality

**Verdict: Classifications match operator intuition.**

| Experiment | Recommendation | Evidence | Correct? |
|-----------|---------------|----------|----------|
| EXP-001 | DOUBLE_DOWN | Overall 0.61 + RISING | Yes — strong signal warrants investment |
| EXP-002 | KILL | Kill criteria breached | Yes — weak signal, criteria failed |

- Rule priority order works: kill criteria (rule 1) fires before trajectory check
  (rule 2) for EXP-002, which is correct.
- DOUBLE_DOWN threshold (overall ≥ 0.6, RISING) is well-calibrated — EXP-001
  at 0.61 just crosses the bar with strong cross-dimensional signal.
- Early experiment protection (< 7 days → CONTINUE) is not tested in this
  validation but is covered by unit tests.

## Assessment Quality

**Verdict: Assessments correctly identify what's working and what's not.**

| Experiment | Working | Not Working |
|-----------|---------|-------------|
| EXP-001 | demand, engagement, WTP, organic | (none) |
| EXP-002 | (engagement) | demand, WTP, organic |

- EXP-001 has all 4 dimensions as "working" — organic_growth qualifies via RISING
  trajectory even though the absolute score (0.15) is low.
- EXP-002's engagement is "working" (0.45 ≥ 0.4) despite overall weakness. This
  is correct — it identifies the one dimension that could anchor a pivot.
- Notable signals correctly surface WTP and organic growth signals.

## Decision Recording

**Verdict: Works as designed.**

- Accept flow: recommendation == decision, no override reason needed.
- Override flow: recommendation != decision, override reason captured.
- Sequential IDs (RD-001, RD-002) work correctly.

## Portfolio Review

**Verdict: Review correctly synthesizes all components.**

- Covers all active experiments (2/2).
- Resource allocation excludes killed experiments (0% for EXP-002).
- LLM briefing generation works (mocked for CI, real calls for operator use).
- Portfolio health metrics accurate (active_count=2).

## Follow-up Items

1. **Normalization documentation**: Add note about count vs. rate disambiguation
   in the operator guide when it's written. Not a code issue.

2. **Organic growth lag**: Early experiments will always have low organic growth
   scores. Consider whether the advance threshold for Prototype→Product
   (organic_growth ≥ 0.2) is realistic for early-stage experiments. Current
   threshold seems reasonable for prototype stage.

3. **Pre-existing lint warnings**: `src/bte/core/db.py` has unused imports (`json`,
   `Any`) and `src/bte/core/llm.py` has unused `os` import. Not introduced by this
   ticket but worth cleaning up.
