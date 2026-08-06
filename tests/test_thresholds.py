"""Tests for threshold evaluation (kill criteria and advance thresholds)."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta

from bte.core.db import init_db, store_model
from bte.core.models import (
    Channel,
    CompositeScore,
    Estimate,
    Experiment,
    ExperimentStage,
    KillCriteria,
    PainPoint,
    Persona,
    Score,
    SignalTrajectory,
)
from bte.modules.signal_evaluator.experiments import create_experiment
from bte.modules.signal_evaluator.models import (
    AlertType,
    AdvanceThreshold,
    DEFAULT_ADVANCE_THRESHOLDS,
)
from bte.modules.signal_evaluator.thresholds import (
    _check_advance_threshold,
    _check_kill_criteria,
    _get_dimension_score,
    evaluate_thresholds,
)


def _make_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    init_db(conn)
    return conn


def _make_pain_point(conn: sqlite3.Connection, pp_id: str = "PP-001") -> None:
    pp = PainPoint(
        id=pp_id,
        domain_candidate_id="cand-001",
        description="Manual photo culling takes hours",
        user_language=["tedious"],
        frequency=Score(value=0.9, reasoning="daily"),
        intensity=Score(value=0.8, reasoning="high"),
        current_solutions=[],
        willingness_to_pay=Estimate(
            low=20, mid=50, high=100, unit="USD/month", reasoning="est"
        ),
        persona=Persona(
            role="photographer", industry="photography", description="freelance"
        ),
        channels=[Channel(name="Reddit", type="community")],
        evidence=[],
    )
    store_model(conn, "pain_points", pp)


def _make_experiment_with_score(
    conn: sqlite3.Connection,
    kill_criteria: list[KillCriteria],
    score: CompositeScore,
    stage: ExperimentStage = ExperimentStage.MVE,
    created_at: datetime | None = None,
) -> str:
    """Create a pain point + experiment with a preset score, return experiment ID."""
    _make_pain_point(conn)
    exp = create_experiment(conn, "PP-001", kill_criteria)
    # Overwrite score and stage directly
    exp.signal_score = score
    exp.stage = stage
    if created_at is not None:
        exp.created_at = created_at
    store_model(conn, "experiments", exp)
    return exp.id


# --- _get_dimension_score tests ---


class TestGetDimensionScore:
    def test_known_dimensions(self):
        exp = Experiment(
            id="EXP-001",
            pain_point_id="PP-001",
            kill_criteria=[],
            signal_score=CompositeScore(
                demand=0.5, engagement=0.6, willingness_to_pay=0.7,
                organic_growth=0.8, overall=0.65,
            ),
        )
        assert _get_dimension_score(exp, "demand") == 0.5
        assert _get_dimension_score(exp, "engagement") == 0.6
        assert _get_dimension_score(exp, "willingness_to_pay") == 0.7
        assert _get_dimension_score(exp, "organic_growth") == 0.8
        assert _get_dimension_score(exp, "overall") == 0.65

    def test_unrecognized_dimension(self):
        exp = Experiment(
            id="EXP-001", pain_point_id="PP-001", kill_criteria=[],
        )
        assert _get_dimension_score(exp, "nonexistent") is None


# --- Kill criteria tests ---


class TestCheckKillCriteria:
    def test_kill_triggered(self):
        """Score below threshold after timeframe → kill alert."""
        conn = _make_conn()
        created = datetime(2024, 1, 1)
        now = datetime(2024, 1, 20)  # 19 days past, beyond 14-day timeframe
        exp_id = _make_experiment_with_score(
            conn,
            kill_criteria=[
                KillCriteria(
                    description="No demand after 2 weeks",
                    metric="demand",
                    threshold=0.2,
                    timeframe_days=14,
                ),
            ],
            score=CompositeScore(demand=0.1),  # Below 0.2
            created_at=created,
        )
        from bte.modules.signal_evaluator.experiments import get_experiment

        exp = get_experiment(conn, exp_id)
        alerts = _check_kill_criteria(exp, now)
        assert len(alerts) == 1
        assert alerts[0].alert_type == AlertType.KILL
        assert "demand" in alerts[0].reason
        assert alerts[0].details["metric"] == "demand"
        assert alerts[0].details["score"] == 0.1
        assert alerts[0].details["threshold"] == 0.2

    def test_no_kill_within_grace_period(self):
        """Score below threshold but still within timeframe → no alert."""
        conn = _make_conn()
        created = datetime(2024, 1, 1)
        now = datetime(2024, 1, 10)  # Only 9 days, within 14-day grace
        exp_id = _make_experiment_with_score(
            conn,
            kill_criteria=[
                KillCriteria(
                    description="No demand after 2 weeks",
                    metric="demand",
                    threshold=0.2,
                    timeframe_days=14,
                ),
            ],
            score=CompositeScore(demand=0.1),
            created_at=created,
        )
        from bte.modules.signal_evaluator.experiments import get_experiment

        exp = get_experiment(conn, exp_id)
        alerts = _check_kill_criteria(exp, now)
        assert len(alerts) == 0

    def test_no_kill_above_threshold(self):
        """Score above threshold after timeframe → no alert."""
        conn = _make_conn()
        created = datetime(2024, 1, 1)
        now = datetime(2024, 1, 20)
        exp_id = _make_experiment_with_score(
            conn,
            kill_criteria=[
                KillCriteria(
                    description="No demand after 2 weeks",
                    metric="demand",
                    threshold=0.2,
                    timeframe_days=14,
                ),
            ],
            score=CompositeScore(demand=0.5),  # Above 0.2
            created_at=created,
        )
        from bte.modules.signal_evaluator.experiments import get_experiment

        exp = get_experiment(conn, exp_id)
        alerts = _check_kill_criteria(exp, now)
        assert len(alerts) == 0

    def test_multiple_kill_criteria_one_triggers(self):
        """Only the breached criteria triggers an alert."""
        conn = _make_conn()
        created = datetime(2024, 1, 1)
        now = datetime(2024, 2, 1)  # Past both timeframes
        exp_id = _make_experiment_with_score(
            conn,
            kill_criteria=[
                KillCriteria(
                    description="No demand", metric="demand",
                    threshold=0.2, timeframe_days=14,
                ),
                KillCriteria(
                    description="No engagement", metric="engagement",
                    threshold=0.1, timeframe_days=7,
                ),
            ],
            score=CompositeScore(demand=0.5, engagement=0.05),
            created_at=created,
        )
        from bte.modules.signal_evaluator.experiments import get_experiment

        exp = get_experiment(conn, exp_id)
        alerts = _check_kill_criteria(exp, now)
        assert len(alerts) == 1
        assert alerts[0].details["metric"] == "engagement"

    def test_unrecognized_metric_skipped(self):
        """Unknown metric name → no alert (not a crash)."""
        conn = _make_conn()
        created = datetime(2024, 1, 1)
        now = datetime(2024, 2, 1)
        exp_id = _make_experiment_with_score(
            conn,
            kill_criteria=[
                KillCriteria(
                    description="Custom", metric="nonexistent",
                    threshold=0.5, timeframe_days=7,
                ),
            ],
            score=CompositeScore(),
            created_at=created,
        )
        from bte.modules.signal_evaluator.experiments import get_experiment

        exp = get_experiment(conn, exp_id)
        alerts = _check_kill_criteria(exp, now)
        assert len(alerts) == 0

    def test_overall_metric(self):
        """metric='overall' checks the overall composite score."""
        conn = _make_conn()
        created = datetime(2024, 1, 1)
        now = datetime(2024, 1, 20)
        exp_id = _make_experiment_with_score(
            conn,
            kill_criteria=[
                KillCriteria(
                    description="Low overall", metric="overall",
                    threshold=0.3, timeframe_days=14,
                ),
            ],
            score=CompositeScore(overall=0.1),
            created_at=created,
        )
        from bte.modules.signal_evaluator.experiments import get_experiment

        exp = get_experiment(conn, exp_id)
        alerts = _check_kill_criteria(exp, now)
        assert len(alerts) == 1
        assert alerts[0].details["metric"] == "overall"

    def test_killed_experiment_no_alerts(self):
        """Already killed experiments produce no kill alerts."""
        conn = _make_conn()
        created = datetime(2024, 1, 1)
        now = datetime(2024, 2, 1)
        exp_id = _make_experiment_with_score(
            conn,
            kill_criteria=[
                KillCriteria(
                    description="No demand", metric="demand",
                    threshold=0.5, timeframe_days=7,
                ),
            ],
            score=CompositeScore(demand=0.0),
            stage=ExperimentStage.KILLED,
            created_at=created,
        )
        from bte.modules.signal_evaluator.experiments import get_experiment

        exp = get_experiment(conn, exp_id)
        alerts = _check_kill_criteria(exp, now)
        assert len(alerts) == 0


# --- Advance threshold tests ---


class TestCheckAdvanceThreshold:
    def test_advance_triggered_mve(self):
        """All dimension minimums met → advance alert."""
        exp = Experiment(
            id="EXP-001",
            pain_point_id="PP-001",
            stage=ExperimentStage.MVE,
            kill_criteria=[],
            signal_score=CompositeScore(demand=0.5, willingness_to_pay=0.3),
        )
        alert = _check_advance_threshold(exp, DEFAULT_ADVANCE_THRESHOLDS)
        assert alert is not None
        assert alert.alert_type == AlertType.ADVANCE
        assert alert.details["to_stage"] == "prototype"

    def test_advance_not_triggered(self):
        """One dimension below minimum → no advance."""
        exp = Experiment(
            id="EXP-001",
            pain_point_id="PP-001",
            stage=ExperimentStage.MVE,
            kill_criteria=[],
            signal_score=CompositeScore(demand=0.5, willingness_to_pay=0.1),
        )
        alert = _check_advance_threshold(exp, DEFAULT_ADVANCE_THRESHOLDS)
        assert alert is None

    def test_advance_triggered_prototype(self):
        """Prototype→Product advance when all conditions met."""
        exp = Experiment(
            id="EXP-001",
            pain_point_id="PP-001",
            stage=ExperimentStage.PROTOTYPE,
            kill_criteria=[],
            signal_score=CompositeScore(
                engagement=0.5, willingness_to_pay=0.5, organic_growth=0.3,
            ),
        )
        alert = _check_advance_threshold(exp, DEFAULT_ADVANCE_THRESHOLDS)
        assert alert is not None
        assert alert.details["to_stage"] == "product"

    def test_no_advance_for_killed(self):
        """KILLED stage has no advance threshold."""
        exp = Experiment(
            id="EXP-001",
            pain_point_id="PP-001",
            stage=ExperimentStage.KILLED,
            kill_criteria=[],
            signal_score=CompositeScore(
                demand=1.0, engagement=1.0, willingness_to_pay=1.0, organic_growth=1.0,
            ),
        )
        alert = _check_advance_threshold(exp, DEFAULT_ADVANCE_THRESHOLDS)
        assert alert is None

    def test_no_advance_for_product(self):
        """PRODUCT stage has no advance threshold (terminal)."""
        exp = Experiment(
            id="EXP-001",
            pain_point_id="PP-001",
            stage=ExperimentStage.PRODUCT,
            kill_criteria=[],
            signal_score=CompositeScore(
                demand=1.0, engagement=1.0, willingness_to_pay=1.0, organic_growth=1.0,
            ),
        )
        alert = _check_advance_threshold(exp, DEFAULT_ADVANCE_THRESHOLDS)
        assert alert is None

    def test_custom_advance_thresholds(self):
        """Operator-supplied thresholds override defaults."""
        custom = {
            ExperimentStage.MVE: AdvanceThreshold(
                dimension_minimums={"demand": 0.8},
            ),
        }
        exp = Experiment(
            id="EXP-001",
            pain_point_id="PP-001",
            stage=ExperimentStage.MVE,
            kill_criteria=[],
            signal_score=CompositeScore(demand=0.9),
        )
        alert = _check_advance_threshold(exp, custom)
        assert alert is not None

        # Same experiment doesn't pass with lower score
        exp.signal_score = CompositeScore(demand=0.5)
        alert = _check_advance_threshold(exp, custom)
        assert alert is None


# --- Integration tests (evaluate_thresholds) ---


class TestEvaluateThresholds:
    def test_both_kill_and_advance(self):
        """Can produce both kill and advance alerts simultaneously."""
        conn = _make_conn()
        created = datetime(2024, 1, 1)
        now = datetime(2024, 2, 1)
        # Demand is high (advance met), but engagement is low (kill triggered)
        exp_id = _make_experiment_with_score(
            conn,
            kill_criteria=[
                KillCriteria(
                    description="Low engagement", metric="engagement",
                    threshold=0.3, timeframe_days=14,
                ),
            ],
            score=CompositeScore(
                demand=0.5, willingness_to_pay=0.3, engagement=0.1,
            ),
            created_at=created,
        )
        alerts = evaluate_thresholds(conn, exp_id, now=now)
        types = {a.alert_type for a in alerts}
        assert AlertType.KILL in types
        assert AlertType.ADVANCE in types

    def test_no_alerts(self):
        """Healthy experiment with no threshold crossings."""
        conn = _make_conn()
        created = datetime(2024, 1, 1)
        now = datetime(2024, 2, 1)
        exp_id = _make_experiment_with_score(
            conn,
            kill_criteria=[
                KillCriteria(
                    description="Low demand", metric="demand",
                    threshold=0.2, timeframe_days=14,
                ),
            ],
            score=CompositeScore(demand=0.25, willingness_to_pay=0.1),
            created_at=created,
        )
        alerts = evaluate_thresholds(conn, exp_id, now=now)
        # Demand above kill threshold, but advance not met (wtp < 0.2)
        assert all(a.alert_type != AlertType.KILL for a in alerts)

    def test_injectable_now(self):
        """Injected time controls grace period evaluation."""
        conn = _make_conn()
        created = datetime(2024, 1, 1)
        exp_id = _make_experiment_with_score(
            conn,
            kill_criteria=[
                KillCriteria(
                    description="Low demand", metric="demand",
                    threshold=0.5, timeframe_days=14,
                ),
            ],
            score=CompositeScore(demand=0.1),
            created_at=created,
        )
        # Before grace period
        alerts_before = evaluate_thresholds(
            conn, exp_id, now=datetime(2024, 1, 10),
        )
        kill_before = [a for a in alerts_before if a.alert_type == AlertType.KILL]
        assert len(kill_before) == 0

        # After grace period
        alerts_after = evaluate_thresholds(
            conn, exp_id, now=datetime(2024, 1, 20),
        )
        kill_after = [a for a in alerts_after if a.alert_type == AlertType.KILL]
        assert len(kill_after) == 1
