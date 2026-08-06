"""Integration test: full signal infrastructure pipeline.

Exercises the complete signal-to-decision pipeline with two contrasting
experiments — one strong performer and one underperformer — verifying scoring,
trajectory, thresholds, assessments, portfolio review, and decision recording.

T-002-06: Signal Infrastructure Validation
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta
from unittest.mock import patch

import pytest

from bte.core.db import init_db, store_model
from bte.core.models import (
    Channel,
    CompositeScore,
    Estimate,
    ExperimentStage,
    KillCriteria,
    PainPoint,
    Persona,
    Score,
    SignalSource,
    SignalTrajectory,
    SignalType,
)
from bte.modules.portfolio_manager import (
    classify_experiment,
    generate_review,
    list_decisions,
    record_decision,
)
from bte.modules.portfolio_manager.models import (
    PivotSuggestion,
    RecommendationType,
)
from bte.modules.signal_evaluator import (
    create_experiment,
    evaluate_thresholds,
    generate_assessment,
    get_experiment,
    list_signals,
    list_snapshots,
    record_signal,
    score_experiment,
)
from bte.modules.signal_evaluator.models import AlertType


# --- Fixed time references ---

NOW = datetime(2025, 6, 15, 12, 0, 0)
CREATED_AT = NOW - timedelta(days=30)


# --- Helpers ---


def _make_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    init_db(conn)
    return conn


def _store_pain_point(
    conn: sqlite3.Connection, pp_id: str, description: str
) -> None:
    pp = PainPoint(
        id=pp_id,
        domain_candidate_id="DC-001",
        description=description,
        user_language=["tedious", "time-consuming"],
        frequency=Score(value=0.9, reasoning="daily occurrence"),
        intensity=Score(value=0.8, reasoning="high frustration"),
        current_solutions=[],
        willingness_to_pay=Estimate(
            low=20, mid=50, high=100, unit="USD/month", reasoning="estimated"
        ),
        persona=Persona(
            role="operations manager",
            industry="professional services",
            description="mid-market firm",
        ),
        channels=[Channel(name="LinkedIn", type="social")],
        evidence=[],
    )
    store_model(conn, "pain_points", pp)


# --- Module-scoped fixture: builds the full pipeline state ---


@pytest.fixture(scope="module")
def pipeline_db() -> sqlite3.Connection:
    """Build a complete pipeline scenario with two experiments.

    EXP-001 (strong): rising trajectory, high scores, meets advance threshold.
    EXP-002 (weak): declining trajectory, low scores, breaches kill criteria.
    """
    conn = _make_conn()

    # --- Pain points (simulating S-001 output) ---
    _store_pain_point(conn, "PP-001", "Manual invoice processing takes 4 hours per week")
    _store_pain_point(conn, "PP-002", "Scheduling meetings across time zones is painful")

    # --- Create experiments ---
    exp1 = create_experiment(
        conn,
        "PP-001",
        kill_criteria=[
            KillCriteria(
                description="No demand signal after 14 days",
                metric="demand",
                threshold=0.3,
                timeframe_days=14,
            ),
        ],
    )
    exp2 = create_experiment(
        conn,
        "PP-002",
        kill_criteria=[
            KillCriteria(
                description="Demand below threshold",
                metric="demand",
                threshold=0.4,
                timeframe_days=14,
            ),
            KillCriteria(
                description="Overall score too low",
                metric="overall",
                threshold=0.3,
                timeframe_days=21,
            ),
        ],
    )

    # Backdate creation to 30 days ago
    exp1.created_at = CREATED_AT
    store_model(conn, "experiments", exp1)
    exp2.created_at = CREATED_AT
    store_model(conn, "experiments", exp2)

    # --- Round 1 signals ---

    # EXP-001 round 1: early positive signals
    record_signal(
        conn, "EXP-001", SignalSource.MVE_ANALYTICS, SignalType.DEMAND,
        {"signups": 8}, "Landing page got 8 signups in first week",
    )
    record_signal(
        conn, "EXP-001", SignalSource.CONVERSATION, SignalType.ENGAGEMENT,
        {"interested": True}, "Prospect said they'd try the tool immediately",
    )
    record_signal(
        conn, "EXP-001", SignalSource.OUTREACH_RESPONSE, SignalType.DEMAND,
        {"open_rate": 0.45}, "Cold email campaign: 45% open rate",
    )

    # EXP-002 round 1: modest initial signals
    record_signal(
        conn, "EXP-002", SignalSource.MVE_ANALYTICS, SignalType.DEMAND,
        {"signups": 12}, "12 signups but mostly bounced",
    )
    record_signal(
        conn, "EXP-002", SignalSource.PROTOTYPE_USAGE, SignalType.ENGAGEMENT,
        {"sessions": 8}, "8 sessions total, short durations",
    )

    # --- Score round 1 ---
    score_experiment(conn, "EXP-001")
    score_experiment(conn, "EXP-002")

    # --- Round 2 signals ---

    # EXP-001 round 2: strengthening signal
    record_signal(
        conn, "EXP-001", SignalSource.CONVERSATION, SignalType.WILLINGNESS_TO_PAY,
        {"would_pay": True, "monthly_budget": 50},
        "Prospect confirmed $50/mo budget for this workflow",
    )
    record_signal(
        conn, "EXP-001", SignalSource.PARTNERSHIP, SignalType.ORGANIC_GROWTH,
        {"referrals": 3}, "3 referrals from initial users",
    )
    record_signal(
        conn, "EXP-001", SignalSource.OPERATOR_ANNOTATION, SignalType.DEMAND,
        {"rating": 0.8}, "Strong demand signal from conversations this week",
    )
    record_signal(
        conn, "EXP-001", SignalSource.PROTOTYPE_USAGE, SignalType.ENGAGEMENT,
        {"sessions": 12, "avg_duration_min": 8},
        "Usage growing: 12 sessions, 8 min average",
    )

    # EXP-002 round 2: weakening signal
    record_signal(
        conn, "EXP-002", SignalSource.CONVERSATION, SignalType.DEMAND,
        {"interested": False}, "Prospect said existing tools are good enough",
    )
    record_signal(
        conn, "EXP-002", SignalSource.MVE_ANALYTICS, SignalType.DEMAND,
        {"signups": 2}, "Only 2 new signups this week, down from 12",
    )
    record_signal(
        conn, "EXP-002", SignalSource.OPERATOR_ANNOTATION, SignalType.ENGAGEMENT,
        {"note": "nobody engaging with the prototype"},
        "Operator assessment: engagement is dead",
    )

    # --- Score round 2 ---
    score_experiment(conn, "EXP-001")
    score_experiment(conn, "EXP-002")

    yield conn
    conn.close()


# --- AC1: Experiment creation ---


class TestExperimentCreation:
    def test_experiments_exist(self, pipeline_db):
        exp1 = get_experiment(pipeline_db, "EXP-001")
        exp2 = get_experiment(pipeline_db, "EXP-002")
        assert exp1.pain_point_id == "PP-001"
        assert exp2.pain_point_id == "PP-002"

    def test_kill_criteria_set(self, pipeline_db):
        exp1 = get_experiment(pipeline_db, "EXP-001")
        exp2 = get_experiment(pipeline_db, "EXP-002")
        assert len(exp1.kill_criteria) == 1
        assert exp1.kill_criteria[0].metric == "demand"
        assert len(exp2.kill_criteria) == 2
        assert exp2.kill_criteria[0].metric == "demand"
        assert exp2.kill_criteria[1].metric == "overall"

    def test_experiments_in_mve_stage(self, pipeline_db):
        exp1 = get_experiment(pipeline_db, "EXP-001")
        exp2 = get_experiment(pipeline_db, "EXP-002")
        assert exp1.stage == ExperimentStage.MVE
        assert exp2.stage == ExperimentStage.MVE


# --- AC2: Signal recording ---


class TestSignalRecording:
    def test_signal_count_per_experiment(self, pipeline_db):
        sigs1 = list_signals(pipeline_db, "EXP-001")
        sigs2 = list_signals(pipeline_db, "EXP-002")
        assert len(sigs1) == 7
        assert len(sigs2) == 5

    def test_at_least_five_signals_each(self, pipeline_db):
        sigs1 = list_signals(pipeline_db, "EXP-001")
        sigs2 = list_signals(pipeline_db, "EXP-002")
        assert len(sigs1) >= 5
        assert len(sigs2) >= 5

    def test_signal_sources_diverse(self, pipeline_db):
        sigs1 = list_signals(pipeline_db, "EXP-001")
        sources1 = {s.source for s in sigs1}
        assert len(sources1) >= 4  # mve_analytics, conversation, outreach, partnership, ...

    def test_signal_types_diverse(self, pipeline_db):
        sigs1 = list_signals(pipeline_db, "EXP-001")
        types1 = {s.type for s in sigs1}
        assert len(types1) == 4  # all four dimensions represented

    def test_operator_annotations_present(self, pipeline_db):
        sigs1 = list_signals(pipeline_db, "EXP-001")
        sigs2 = list_signals(pipeline_db, "EXP-002")
        annotations1 = [s for s in sigs1 if s.source == SignalSource.OPERATOR_ANNOTATION]
        annotations2 = [s for s in sigs2 if s.source == SignalSource.OPERATOR_ANNOTATION]
        assert len(annotations1) >= 1
        assert len(annotations2) >= 1

    def test_positive_and_negative_signals(self, pipeline_db):
        sigs2 = list_signals(pipeline_db, "EXP-002")
        # EXP-002 has both positive (signups: 12) and negative (interested: False)
        values = [s.value for s in sigs2]
        has_positive = any(v.get("signups", 0) > 5 for v in values)
        has_negative = any(v.get("interested") is False for v in values)
        assert has_positive
        assert has_negative


# --- AC3: Scoring ---


class TestScoring:
    def test_strong_experiment_overall_score(self, pipeline_db):
        exp = get_experiment(pipeline_db, "EXP-001")
        # Expected: 0.25 * (0.55 + 0.75 + 1.0 + 0.15) = 0.6125
        assert exp.signal_score.overall == pytest.approx(0.6125, abs=0.01)

    def test_weak_experiment_overall_score(self, pipeline_db):
        exp = get_experiment(pipeline_db, "EXP-002")
        # demand: avg(0.6, 0.0, 0.1) = 0.233, engagement: avg(0.4, 0.5) = 0.45
        # overall: 0.25 * (0.233 + 0.45) = 0.171
        assert exp.signal_score.overall == pytest.approx(0.171, abs=0.01)

    def test_strong_scores_higher(self, pipeline_db):
        exp1 = get_experiment(pipeline_db, "EXP-001")
        exp2 = get_experiment(pipeline_db, "EXP-002")
        assert exp1.signal_score.overall > exp2.signal_score.overall

    def test_dimension_scores_reasonable(self, pipeline_db):
        exp1 = get_experiment(pipeline_db, "EXP-001")
        # Strong experiment: high engagement, high WTP
        assert exp1.signal_score.engagement == pytest.approx(0.75, abs=0.01)
        assert exp1.signal_score.willingness_to_pay == pytest.approx(1.0, abs=0.01)

    def test_trajectory_rising_for_strong(self, pipeline_db):
        exp = get_experiment(pipeline_db, "EXP-001")
        assert exp.signal_trajectory == SignalTrajectory.RISING

    def test_trajectory_declining_for_weak(self, pipeline_db):
        exp = get_experiment(pipeline_db, "EXP-002")
        assert exp.signal_trajectory == SignalTrajectory.DECLINING

    def test_two_snapshots_per_experiment(self, pipeline_db):
        snaps1 = list_snapshots(pipeline_db, "EXP-001")
        snaps2 = list_snapshots(pipeline_db, "EXP-002")
        assert len(snaps1) == 2
        assert len(snaps2) == 2

    def test_snapshots_record_signal_count(self, pipeline_db):
        snaps1 = list_snapshots(pipeline_db, "EXP-001")
        # Newest first — round 2 had 7 signals, round 1 had 3
        assert snaps1[0].signal_count == 7
        assert snaps1[1].signal_count == 3


# --- AC4: Threshold evaluation ---


class TestThresholdEvaluation:
    def test_kill_alert_for_weak_experiment(self, pipeline_db):
        alerts = evaluate_thresholds(pipeline_db, "EXP-002", now=NOW)
        kill_alerts = [a for a in alerts if a.alert_type == AlertType.KILL]
        assert len(kill_alerts) == 2  # demand + overall criteria both breached
        metrics = {a.details["metric"] for a in kill_alerts}
        assert "demand" in metrics
        assert "overall" in metrics

    def test_advance_alert_for_strong_experiment(self, pipeline_db):
        alerts = evaluate_thresholds(pipeline_db, "EXP-001", now=NOW)
        advance_alerts = [a for a in alerts if a.alert_type == AlertType.ADVANCE]
        assert len(advance_alerts) == 1
        assert advance_alerts[0].details["to_stage"] == "prototype"

    def test_no_kill_alert_for_strong(self, pipeline_db):
        alerts = evaluate_thresholds(pipeline_db, "EXP-001", now=NOW)
        kill_alerts = [a for a in alerts if a.alert_type == AlertType.KILL]
        assert len(kill_alerts) == 0

    def test_no_advance_alert_for_weak(self, pipeline_db):
        alerts = evaluate_thresholds(pipeline_db, "EXP-002", now=NOW)
        advance_alerts = [a for a in alerts if a.alert_type == AlertType.ADVANCE]
        assert len(advance_alerts) == 0


# --- AC4 continued: Assessments ---


class TestAssessments:
    def test_strong_has_working_dimensions(self, pipeline_db):
        assessment = generate_assessment(pipeline_db, "EXP-001")
        working_dims = {da.dimension for da in assessment.working}
        # All dimensions should be working (scores ≥ 0.4 or trajectory RISING)
        assert "demand" in working_dims
        assert "engagement" in working_dims
        assert "willingness_to_pay" in working_dims

    def test_weak_has_not_working_dimensions(self, pipeline_db):
        assessment = generate_assessment(pipeline_db, "EXP-002")
        not_working_dims = {da.dimension for da in assessment.not_working}
        assert "demand" in not_working_dims

    def test_notable_signals_found(self, pipeline_db):
        assessment = generate_assessment(pipeline_db, "EXP-001")
        # Notable signals include WTP and organic_growth types
        notable_types = {s.type for s in assessment.notable_signals}
        assert SignalType.WILLINGNESS_TO_PAY in notable_types
        assert SignalType.ORGANIC_GROWTH in notable_types

    def test_strong_ranks_higher(self, pipeline_db):
        a1 = generate_assessment(pipeline_db, "EXP-001")
        a2 = generate_assessment(pipeline_db, "EXP-002")
        assert a1.rank < a2.rank  # lower rank number = higher position

    def test_overall_score_matches_experiment(self, pipeline_db):
        exp = get_experiment(pipeline_db, "EXP-001")
        assessment = generate_assessment(pipeline_db, "EXP-001")
        assert assessment.overall_score == pytest.approx(exp.signal_score.overall)


# --- AC5: Portfolio review ---


class TestPortfolioReview:
    @patch("bte.modules.portfolio_manager.review.llm.complete")
    def test_review_covers_all_active(self, mock_complete, pipeline_db):
        mock_complete.return_value = "# Weekly Briefing\n\nTwo experiments reviewed."
        review = generate_review(pipeline_db, now=NOW)
        assert len(review.recommendations) == 2
        exp_ids = {r.experiment_id for r in review.recommendations}
        assert exp_ids == {"EXP-001", "EXP-002"}

    @patch("bte.modules.portfolio_manager.review.llm.complete")
    def test_kill_recommendation_for_weak(self, mock_complete, pipeline_db):
        mock_complete.return_value = "Briefing"
        review = generate_review(pipeline_db, now=NOW)
        exp2_rec = next(r for r in review.recommendations if r.experiment_id == "EXP-002")
        assert exp2_rec.recommendation == RecommendationType.KILL

    @patch("bte.modules.portfolio_manager.review.llm.complete")
    def test_double_down_for_strong(self, mock_complete, pipeline_db):
        mock_complete.return_value = "Briefing"
        review = generate_review(pipeline_db, now=NOW)
        exp1_rec = next(r for r in review.recommendations if r.experiment_id == "EXP-001")
        assert exp1_rec.recommendation == RecommendationType.DOUBLE_DOWN

    @patch("bte.modules.portfolio_manager.review.llm.complete")
    def test_portfolio_health(self, mock_complete, pipeline_db):
        mock_complete.return_value = "Briefing"
        review = generate_review(pipeline_db, now=NOW)
        assert review.portfolio_health.active_count == 2

    @patch("bte.modules.portfolio_manager.review.llm.complete")
    def test_resource_allocation_excludes_kill(self, mock_complete, pipeline_db):
        mock_complete.return_value = "Briefing"
        review = generate_review(pipeline_db, now=NOW)
        # Kill experiments get 0% allocation
        alloc_ids = {a.experiment_id for a in review.resource_allocation}
        assert "EXP-002" not in alloc_ids
        assert "EXP-001" in alloc_ids

    @patch("bte.modules.portfolio_manager.review.llm.complete")
    def test_briefing_generated(self, mock_complete, pipeline_db):
        mock_complete.return_value = "# Weekly Briefing\n\nTwo experiments reviewed."
        review = generate_review(pipeline_db, now=NOW)
        assert len(review.briefing) > 0
        mock_complete.assert_called_once()


# --- AC5 continued: direct recommendation classification ---


class TestRecommendationClassification:
    def test_strong_experiment_double_down(self, pipeline_db):
        rec = classify_experiment(pipeline_db, "EXP-001", now=NOW)
        assert rec.recommendation == RecommendationType.DOUBLE_DOWN
        assert rec.trajectory == SignalTrajectory.RISING

    def test_weak_experiment_kill(self, pipeline_db):
        rec = classify_experiment(pipeline_db, "EXP-002", now=NOW)
        assert rec.recommendation == RecommendationType.KILL
        assert "Kill criteria breached" in rec.evidence

    def test_kill_criteria_status_populated(self, pipeline_db):
        rec = classify_experiment(pipeline_db, "EXP-002", now=NOW)
        breached = [ks for ks in rec.kill_criteria_status if ks.breached]
        assert len(breached) >= 1

    def test_days_active_correct(self, pipeline_db):
        rec = classify_experiment(pipeline_db, "EXP-001", now=NOW)
        assert rec.days_active == 30


# --- AC6: Decision recording ---


class TestDecisionRecording:
    def test_accept_recommendation(self):
        conn = _make_conn()
        rd = record_decision(
            conn,
            experiment_id="EXP-001",
            review_date=NOW,
            recommendation=RecommendationType.DOUBLE_DOWN,
            decision=RecommendationType.DOUBLE_DOWN,
            notes="Agree — strong signal warrants more investment.",
        )
        assert rd.recommendation == RecommendationType.DOUBLE_DOWN
        assert rd.decision == RecommendationType.DOUBLE_DOWN
        assert rd.override_reason == ""

        decisions = list_decisions(conn)
        assert len(decisions) == 1
        assert decisions[0].id == "RD-001"
        conn.close()

    def test_override_recommendation(self):
        conn = _make_conn()
        rd = record_decision(
            conn,
            experiment_id="EXP-002",
            review_date=NOW,
            recommendation=RecommendationType.KILL,
            decision=RecommendationType.CONTINUE,
            override_reason="New partnership lead may change trajectory. Giving 1 more week.",
            notes="Follow up with partner by Friday.",
        )
        assert rd.recommendation == RecommendationType.KILL
        assert rd.decision == RecommendationType.CONTINUE
        assert "partnership" in rd.override_reason.lower()

        decisions = list_decisions(conn)
        assert len(decisions) == 1
        assert decisions[0].override_reason != ""
        conn.close()

    def test_multiple_decisions_sequential_ids(self):
        conn = _make_conn()
        rd1 = record_decision(
            conn,
            experiment_id="EXP-001",
            review_date=NOW,
            recommendation=RecommendationType.DOUBLE_DOWN,
            decision=RecommendationType.DOUBLE_DOWN,
        )
        rd2 = record_decision(
            conn,
            experiment_id="EXP-002",
            review_date=NOW,
            recommendation=RecommendationType.KILL,
            decision=RecommendationType.KILL,
        )
        assert rd1.id == "RD-001"
        assert rd2.id == "RD-002"
        conn.close()
