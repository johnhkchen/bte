# Design: T-002-03 Threshold System and Assessments

## Decision 1: KillCriteria Metric Mapping

**Problem**: `KillCriteria.metric` is a free-form string. How do we evaluate it against
the experiment's actual scores?

**Option A: Map metric strings to CompositeScore dimension names.**
If metric is "demand", "engagement", "willingness_to_pay", or "organic_growth", check
the corresponding CompositeScore field. If metric is "overall", check the overall score.
Unrecognized metrics produce no alert (operator misconfigured).

**Option B: Evaluate metric against raw signal values.**
Search signals for matching value keys. Fragile — depends on signal value dict shapes
being consistent, and there's no normalization.

**Option C: Dual mapping — try dimension first, fall back to overall.**
If metric matches a dimension name, use it. Otherwise, treat it as "overall".

**Decision: Option A.** The KillCriteria threshold is a 0.0–1.0 float, matching
CompositeScore's range. Raw signal values are heterogeneous (counts, rates, bools).
Mapping to dimensions is clean, predictable, and testable. Unrecognized metrics are
logged/skipped — the operator set them wrong. The metric field on KillCriteria also
accepts "overall" for checking the composite overall score.

Valid metric values: `demand`, `engagement`, `willingness_to_pay`, `organic_growth`, `overall`.

## Decision 2: Kill Threshold Semantics

**Problem**: `KillCriteria` has `threshold` and `timeframe_days`. What does "below
threshold after N days" mean?

**Semantics**: If `datetime.now() - experiment.created_at >= timeframe_days` AND the
dimension score < threshold, the kill criteria is triggered. Before the timeframe
elapses, the criteria is not evaluated (grace period). This matches "below minimum
signal after N days/weeks" from the spec.

A kill alert fires when ANY kill criteria is triggered. This is dispassionate
enforcement — any single kill line breach is enough.

## Decision 3: Advance Threshold Structure

**Problem**: The spec says advance thresholds involve multiple conditions
("signup rate above X% AND qualitative feedback mentions WTP"). How to model this?

**Option A: Per-dimension thresholds with AND logic.**
An advance threshold is a dict of dimension→minimum_score. ALL conditions must be met.
E.g., `{"demand": 0.4, "willingness_to_pay": 0.2}` means both must pass.

**Option B: Single overall threshold.**
Just check if overall score exceeds a value. Simple but loses the spec's nuance.

**Option C: Per-dimension thresholds with configurable combinator (AND/OR).**
Over-engineered for current needs.

**Decision: Option A.** Per-dimension minimums with AND logic. This directly models
the spec's examples. MVE→Prototype preset: demand + wtp minimums. Prototype→Product
preset: engagement + wtp + organic_growth minimums. Operator can override per-experiment
later; for now, module-level presets with sensible defaults.

An advance alert fires when ALL dimension conditions in the advance threshold for the
current stage are met.

## Decision 4: Advance Threshold Defaults

Based on the spec:

**MVE → Prototype** (signal that the experiment has legs):
- demand ≥ 0.3 (measurable interest)
- willingness_to_pay ≥ 0.2 (some WTP signal)

**Prototype → Product** (signal that this can be a real product):
- engagement ≥ 0.4 (people actually use it)
- willingness_to_pay ≥ 0.4 (serious WTP)
- organic_growth ≥ 0.2 (some referrals)

These are conservative defaults. The operator adjusts per domain/risk tolerance.

## Decision 5: Assessment Structure

**Problem**: The assessment needs to surface what's working, what's not, notable
signals, and comparison — all as structured data for the Portfolio Manager.

**Design**:

```
ExperimentAssessment:
    experiment_id: str
    generated_at: datetime
    working: list[DimensionAnalysis]      # Strong/rising dimensions
    not_working: list[DimensionAnalysis]  # Weak/declining dimensions
    notable_signals: list[Signal]         # High-value individual signals
    rank: int                             # Position among active experiments (1-based)
    total_active: int                     # Total active experiments
    overall_score: float                  # For quick reference
    trajectory: SignalTrajectory

DimensionAnalysis:
    dimension: str                        # "demand", "engagement", etc.
    score: float                          # Current dimension score
    trajectory: SignalTrajectory          # Per-dimension trajectory
    evidence: list[Signal]               # Supporting signals (top N)
```

Per-dimension trajectory: compare current dimension score to previous snapshot's
dimension score using the same sensitivity threshold from scoring.

## Decision 6: What Counts as "Working" vs "Not Working"

**Strong/working**: dimension score ≥ 0.4 OR trajectory is RISING (regardless of score).
A low-but-rising score is promising and belongs in "working".

**Weak/not working**: dimension score < 0.3 AND trajectory is not RISING.
A low-but-rising score is excluded — it goes to "working" instead.

**Middle ground** (0.3–0.4, flat): neither strong nor weak. Omitted from both lists,
keeping assessments focused on actionable extremes.

## Decision 7: Notable Signals

Filter for high-value individual signals:
- Any signal with `willingness_to_pay` type (WTP mentions are always notable)
- Any signal with `organic_growth` type (unprompted referrals are always notable)
- Any signal whose `raw_evidence` contains payment/pricing language (heuristic)

Cap at 10 most recent notable signals to keep assessments focused.

## Decision 8: Where New Code Lives

Per file boundary constraint:

- **`signal_evaluator/models.py`**: Add `ThresholdAlert`, `AdvanceThreshold`,
  `DimensionAnalysis`, `ExperimentAssessment`. Add default advance thresholds.
- **`signal_evaluator/thresholds.py`** (new): `evaluate_thresholds()` function.
  Checks kill criteria and advance thresholds, returns list of ThresholdAlert.
- **`signal_evaluator/assessments.py`** (new): `generate_assessment()` function.
  Computes structured assessment from signals, scores, snapshots.
- **`signal_evaluator/__init__.py`**: Re-export new public API.
- **`tests/test_thresholds.py`** (new): Threshold evaluation tests.
- **`tests/test_assessments.py`** (new): Assessment generation tests.

## Decision 9: ThresholdAlert Structure

```
ThresholdAlert:
    experiment_id: str
    alert_type: "kill" | "advance"        # Literal type
    reason: str                           # Human-readable explanation
    details: dict                         # Dimension scores that triggered it
    triggered_at: datetime
```

For kill: details includes which kill_criteria triggered and the current score.
For advance: details includes which stage transition is recommended and the scores
that met the threshold.

## Rejected Alternatives

- **Persisting assessments in DB**: Ticket explicitly forbids new tables. Assessments
  are cheap to compute on-the-fly from existing scored data.
- **LLM-generated assessments**: Tempting for the "what users are asking for" part,
  but the ticket scope is structured computation from signals. LLM enhancement can
  come later.
- **Per-experiment advance thresholds**: Over-engineering for now. Module-level presets
  with operator override via config is sufficient.
- **Effort dimension**: Spec mentions "effort signal" but it's not in the current
  `SignalType` enum or `CompositeScore`. Out of scope for this ticket.
