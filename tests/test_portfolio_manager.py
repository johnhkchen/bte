"""Tests for Portfolio Manager core: recommendations, analysis, and review."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta
from unittest.mock import patch

import pytest

from bte.core.db import init_db, list_models, store_model
from bte.core.models import (
    Channel,
    CompositeScore,
    DomainCandidate,
    DomainStatus,
    Estimate,
    Experiment,
    ExperimentStage,
    KillCriteria,
    PainPoint,
    Persona,
    Score,
    SignalTrajectory,
    StageTransition,
)
from bte.modules.portfolio_manager.analysis import (
    _count_pipeline_candidates,
    _detect_over_investment,
    compute_portfolio_health,
    compute_resource_allocation,
)
from bte.modules.portfolio_manager.models import (
    PivotSuggestion,
    Recommendation,
    RecommendationType,
    ReviewDecision,
)
from bte.modules.portfolio_manager.recommendations import (
    _check_kill_criteria,
    _find_strong_dimension,
    _resolve_metric,
    classify_all_active,
    classify_experiment,
)
from bte.modules.portfolio_manager.review import (
    generate_review,
    list_decisions,
    record_decision,
)


# --- Helpers ---


def _make_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    init_db(conn)
    return conn


def _make_pain_point(conn: sqlite3.Connection, pp_id: str = "PP-001") -> None:
    pp = PainPoint(
        id=pp_id,
        domain_candidate_id="cand-001",
        description="Test pain point",
        user_language=["tedious"],
        frequency=Score(value=0.9, reasoning="daily"),
        intensity=Score(value=0.8, reasoning="high"),
        current_solutions=[],
        willingness_to_pay=Estimate(
            low=20, mid=50, high=100, unit="USD/month", reasoning="est"
        ),
        persona=Persona(
            role="developer", industry="tech", description="freelance"
        ),
        channels=[Channel(name="Reddit", type="community")],
        evidence=[],
    )
    store_model(conn, "pain_points", pp)


def _make_experiment(
    conn: sqlite3.Connection,
    *,
    pp_id: str = "PP-001",
    exp_id: str = "EXP-001",
    scores: CompositeScore | None = None,
    trajectory: SignalTrajectory = SignalTrajectory.FLAT,
    kill_criteria: list[KillCriteria] | None = None,
    created_at: datetime | None = None,
    stage: ExperimentStage = ExperimentStage.MVE,
    stage_transitions: list[StageTransition] | None = None,
) -> Experiment:
    """Create and store an experiment with specified attributes."""
    # Ensure pain point exists
    existing = list_models(conn, "pain_points", PainPoint)
    if not any(p.id == pp_id for p in existing):
        _make_pain_point(conn, pp_id)

    exp = Experiment(
        id=exp_id,
        pain_point_id=pp_id,
        stage=stage,
        kill_criteria=kill_criteria or [],
        signal_score=scores or CompositeScore(),
        signal_trajectory=trajectory,
        created_at=created_at or datetime.now(),
        stage_transitions=stage_transitions or [],
    )
    store_model(conn, "experiments", exp)
    return exp


def _make_domain_candidate(
    conn: sqlite3.Connection,
    cand_id: str,
    status: DomainStatus = DomainStatus.NEW,
) -> None:
    dc = DomainCandidate(
        id=cand_id,
        industry="tech",
        role="developer",
        workflow="manual testing",
        pain_intensity=Score(value=0.8, reasoning="high"),
        market_size=Estimate(low=1000, mid=5000, high=10000, unit="businesses", reasoning="est"),
        capability_match=Score(value=0.7, reasoning="good fit"),
        competition_density=Score(value=0.3, reasoning="low"),
        evidence=[],
        status=status,
    )
    store_model(conn, "domain_candidates", dc)


# --- Kill criteria tests ---


class TestKillCriteriaChecking:
    def test_resolve_known_metric(self):
        scores = CompositeScore(demand=0.7, engagement=0.5, overall=0.6)
        assert _resolve_metric("demand", scores) == pytest.approx(0.7)
        assert _resolve_metric("engagement", scores) == pytest.approx(0.5)
        assert _resolve_metric("overall", scores) == pytest.approx(0.6)

    def test_resolve_unknown_metric(self):
        scores = CompositeScore()
        assert _resolve_metric("custom_metric", scores) is None

    def test_breached_past_timeframe_below_threshold(self):
        now = datetime.now()
        exp = Experiment(
            id="EXP-001",
            pain_point_id="PP-001",
            kill_criteria=[
                KillCriteria(
                    description="Low demand",
                    metric="demand",
                    threshold=0.5,
                    timeframe_days=14,
                )
            ],
            signal_score=CompositeScore(demand=0.3),
            created_at=now - timedelta(days=20),
        )
        statuses = _check_kill_criteria(exp, now)
        assert len(statuses) == 1
        assert statuses[0].breached is True
        assert statuses[0].resolvable is True
        assert statuses[0].metric_value == pytest.approx(0.3)

    def test_not_breached_above_threshold(self):
        now = datetime.now()
        exp = Experiment(
            id="EXP-001",
            pain_point_id="PP-001",
            kill_criteria=[
                KillCriteria(
                    description="Low demand",
                    metric="demand",
                    threshold=0.5,
                    timeframe_days=14,
                )
            ],
            signal_score=CompositeScore(demand=0.7),
            created_at=now - timedelta(days=20),
        )
        statuses = _check_kill_criteria(exp, now)
        assert statuses[0].breached is False

    def test_not_breached_within_timeframe(self):
        now = datetime.now()
        exp = Experiment(
            id="EXP-001",
            pain_point_id="PP-001",
            kill_criteria=[
                KillCriteria(
                    description="Low demand",
                    metric="demand",
                    threshold=0.5,
                    timeframe_days=14,
                )
            ],
            signal_score=CompositeScore(demand=0.2),
            created_at=now - timedelta(days=10),
        )
        statuses = _check_kill_criteria(exp, now)
        assert statuses[0].breached is False
        assert statuses[0].days_elapsed == 10

    def test_unresolvable_metric(self):
        now = datetime.now()
        exp = Experiment(
            id="EXP-001",
            pain_point_id="PP-001",
            kill_criteria=[
                KillCriteria(
                    description="Custom check",
                    metric="custom_metric",
                    threshold=0.5,
                    timeframe_days=14,
                )
            ],
            signal_score=CompositeScore(),
            created_at=now - timedelta(days=20),
        )
        statuses = _check_kill_criteria(exp, now)
        assert statuses[0].breached is False
        assert statuses[0].resolvable is False
        assert statuses[0].metric_value is None


# --- Classification tests ---


class TestClassifyExperiment:
    def test_kill_criteria_breached(self):
        conn = _make_conn()
        now = datetime.now()
        _make_experiment(
            conn,
            scores=CompositeScore(demand=0.2, overall=0.2),
            kill_criteria=[
                KillCriteria(
                    description="Low demand",
                    metric="demand",
                    threshold=0.5,
                    timeframe_days=14,
                )
            ],
            created_at=now - timedelta(days=20),
        )
        rec = classify_experiment(conn, "EXP-001", now=now)
        assert rec.recommendation == RecommendationType.KILL
        assert "Kill criteria breached" in rec.evidence

    def test_kill_declining_low_score(self):
        conn = _make_conn()
        now = datetime.now()
        _make_experiment(
            conn,
            scores=CompositeScore(overall=0.2),
            trajectory=SignalTrajectory.DECLINING,
            created_at=now - timedelta(days=20),
        )
        rec = classify_experiment(conn, "EXP-001", now=now)
        assert rec.recommendation == RecommendationType.KILL
        assert "Declining trajectory" in rec.evidence

    def test_double_down_high_score_rising(self):
        conn = _make_conn()
        now = datetime.now()
        _make_experiment(
            conn,
            scores=CompositeScore(demand=0.7, engagement=0.6, overall=0.65),
            trajectory=SignalTrajectory.RISING,
            created_at=now - timedelta(days=20),
        )
        rec = classify_experiment(conn, "EXP-001", now=now)
        assert rec.recommendation == RecommendationType.DOUBLE_DOWN
        assert "Strong signal" in rec.evidence

    def test_pivot_low_overall_strong_dimension(self):
        conn = _make_conn()
        now = datetime.now()
        _make_experiment(
            conn,
            scores=CompositeScore(demand=0.8, engagement=0.2, overall=0.4),
            created_at=now - timedelta(days=20),
        )
        rec = classify_experiment(conn, "EXP-001", now=now)
        assert rec.recommendation == RecommendationType.PIVOT
        assert "demand" in rec.evidence

    def test_continue_moderate_scores(self):
        conn = _make_conn()
        now = datetime.now()
        _make_experiment(
            conn,
            scores=CompositeScore(demand=0.4, engagement=0.4, overall=0.4),
            created_at=now - timedelta(days=20),
        )
        rec = classify_experiment(conn, "EXP-001", now=now)
        assert rec.recommendation == RecommendationType.CONTINUE
        assert "not decisive" in rec.evidence

    def test_early_experiment_defaults_to_continue(self):
        conn = _make_conn()
        now = datetime.now()
        _make_experiment(
            conn,
            scores=CompositeScore(overall=0.1),
            trajectory=SignalTrajectory.DECLINING,
            created_at=now - timedelta(days=3),
        )
        rec = classify_experiment(conn, "EXP-001", now=now)
        assert rec.recommendation == RecommendationType.CONTINUE
        assert "Early experiment" in rec.evidence

    def test_early_experiment_kill_criteria_still_triggers(self):
        conn = _make_conn()
        now = datetime.now()
        # Timeframe of 2 days, experiment is 3 days old
        _make_experiment(
            conn,
            scores=CompositeScore(demand=0.1, overall=0.1),
            kill_criteria=[
                KillCriteria(
                    description="Fast kill",
                    metric="demand",
                    threshold=0.5,
                    timeframe_days=2,
                )
            ],
            created_at=now - timedelta(days=3),
        )
        rec = classify_experiment(conn, "EXP-001", now=now)
        assert rec.recommendation == RecommendationType.KILL


class TestClassifyAllActive:
    def test_skips_killed_experiments(self):
        conn = _make_conn()
        now = datetime.now()
        _make_experiment(
            conn,
            exp_id="EXP-001",
            scores=CompositeScore(overall=0.5),
            created_at=now - timedelta(days=20),
        )
        _make_experiment(
            conn,
            exp_id="EXP-002",
            pp_id="PP-002",
            scores=CompositeScore(overall=0.5),
            stage=ExperimentStage.KILLED,
            created_at=now - timedelta(days=20),
        )
        recs = classify_all_active(conn, now=now)
        assert len(recs) == 1
        assert recs[0].experiment_id == "EXP-001"

    def test_returns_one_per_active(self):
        conn = _make_conn()
        now = datetime.now()
        _make_experiment(
            conn,
            exp_id="EXP-001",
            scores=CompositeScore(overall=0.5),
            created_at=now - timedelta(days=20),
        )
        _make_experiment(
            conn,
            exp_id="EXP-002",
            pp_id="PP-002",
            scores=CompositeScore(overall=0.7),
            trajectory=SignalTrajectory.RISING,
            created_at=now - timedelta(days=20),
        )
        recs = classify_all_active(conn, now=now)
        assert len(recs) == 2


class TestFindStrongDimension:
    def test_finds_strong_demand(self):
        scores = CompositeScore(demand=0.8, engagement=0.3, overall=0.4)
        result = _find_strong_dimension(scores)
        assert result is not None
        assert result[0] == "demand"
        assert result[1] == pytest.approx(0.8)

    def test_no_strong_dimension(self):
        scores = CompositeScore(demand=0.3, engagement=0.4, overall=0.3)
        assert _find_strong_dimension(scores) is None

    def test_returns_first_strong(self):
        scores = CompositeScore(demand=0.8, engagement=0.9, overall=0.5)
        result = _find_strong_dimension(scores)
        assert result is not None
        assert result[0] == "demand"  # first in iteration order


# --- Portfolio analysis tests ---


class TestPortfolioHealth:
    def test_active_count(self):
        conn = _make_conn()
        now = datetime.now()
        _make_experiment(
            conn, exp_id="EXP-001", created_at=now - timedelta(days=10)
        )
        _make_experiment(
            conn,
            exp_id="EXP-002",
            pp_id="PP-002",
            stage=ExperimentStage.KILLED,
            created_at=now - timedelta(days=10),
        )
        health = compute_portfolio_health(conn, max_concurrent=5, now=now)
        assert health.active_count == 1

    def test_pipeline_candidates(self):
        conn = _make_conn()
        _make_domain_candidate(conn, "DC-001", DomainStatus.NEW)
        _make_domain_candidate(conn, "DC-002", DomainStatus.INVESTIGATING)
        _make_domain_candidate(conn, "DC-003", DomainStatus.KILLED)
        health = compute_portfolio_health(conn)
        assert health.pipeline_candidates == 2

    def test_over_investment_detection(self):
        now = datetime.now()
        conn = _make_conn()
        # One experiment is 60 days old, two are 10 days old
        _make_experiment(
            conn, exp_id="EXP-001", created_at=now - timedelta(days=60)
        )
        _make_experiment(
            conn,
            exp_id="EXP-002",
            pp_id="PP-002",
            created_at=now - timedelta(days=10),
        )
        _make_experiment(
            conn,
            exp_id="EXP-003",
            pp_id="PP-003",
            created_at=now - timedelta(days=10),
        )
        health = compute_portfolio_health(conn, now=now)
        assert "EXP-001" in health.over_invested_experiments

    def test_velocity_healthy(self):
        conn = _make_conn()
        now = datetime.now()
        # 2 created in last 30 days, 1 killed
        _make_experiment(
            conn, exp_id="EXP-001", created_at=now - timedelta(days=5)
        )
        _make_experiment(
            conn, exp_id="EXP-002", pp_id="PP-002", created_at=now - timedelta(days=10)
        )
        _make_experiment(
            conn,
            exp_id="EXP-003",
            pp_id="PP-003",
            stage=ExperimentStage.KILLED,
            stage_transitions=[
                StageTransition(
                    from_stage=ExperimentStage.MVE,
                    to_stage=ExperimentStage.KILLED,
                    reason="failed",
                    timestamp=now - timedelta(days=3),
                )
            ],
            created_at=now - timedelta(days=15),
        )
        health = compute_portfolio_health(conn, now=now)
        assert health.velocity_healthy is True
        assert health.experiments_created_30d == 3
        assert health.experiments_killed_30d == 1

    def test_velocity_unhealthy(self):
        conn = _make_conn()
        now = datetime.now()
        # 0 created recently, 1 killed recently
        _make_experiment(
            conn,
            exp_id="EXP-001",
            stage=ExperimentStage.KILLED,
            stage_transitions=[
                StageTransition(
                    from_stage=ExperimentStage.MVE,
                    to_stage=ExperimentStage.KILLED,
                    reason="failed",
                    timestamp=now - timedelta(days=3),
                )
            ],
            created_at=now - timedelta(days=60),
        )
        health = compute_portfolio_health(conn, now=now)
        # created_30d=0, killed_30d=1 → 0 >= 1 is False
        assert health.velocity_healthy is False


class TestResourceAllocation:
    def test_proportional_allocation(self):
        recs = [
            Recommendation(
                experiment_id="EXP-001",
                recommendation=RecommendationType.DOUBLE_DOWN,
                evidence="",
                scores=CompositeScore(),
                trajectory=SignalTrajectory.RISING,
                kill_criteria_status=[],
                days_active=30,
            ),
            Recommendation(
                experiment_id="EXP-002",
                recommendation=RecommendationType.CONTINUE,
                evidence="",
                scores=CompositeScore(),
                trajectory=SignalTrajectory.FLAT,
                kill_criteria_status=[],
                days_active=20,
            ),
        ]
        allocs = compute_resource_allocation(recs)
        # double_down=2, continue=1, total=3
        assert len(allocs) == 2
        dd = next(a for a in allocs if a.experiment_id == "EXP-001")
        cont = next(a for a in allocs if a.experiment_id == "EXP-002")
        assert dd.percentage == pytest.approx(66.7, abs=0.1)
        assert cont.percentage == pytest.approx(33.3, abs=0.1)

    def test_kill_gets_zero_allocation(self):
        recs = [
            Recommendation(
                experiment_id="EXP-001",
                recommendation=RecommendationType.KILL,
                evidence="",
                scores=CompositeScore(),
                trajectory=SignalTrajectory.DECLINING,
                kill_criteria_status=[],
                days_active=30,
            ),
            Recommendation(
                experiment_id="EXP-002",
                recommendation=RecommendationType.CONTINUE,
                evidence="",
                scores=CompositeScore(),
                trajectory=SignalTrajectory.FLAT,
                kill_criteria_status=[],
                days_active=20,
            ),
        ]
        allocs = compute_resource_allocation(recs)
        assert len(allocs) == 1
        assert allocs[0].experiment_id == "EXP-002"
        assert allocs[0].percentage == pytest.approx(100.0)

    def test_all_kills_empty_allocation(self):
        recs = [
            Recommendation(
                experiment_id="EXP-001",
                recommendation=RecommendationType.KILL,
                evidence="",
                scores=CompositeScore(),
                trajectory=SignalTrajectory.DECLINING,
                kill_criteria_status=[],
                days_active=30,
            ),
        ]
        allocs = compute_resource_allocation(recs)
        assert allocs == []

    def test_single_experiment_full_allocation(self):
        recs = [
            Recommendation(
                experiment_id="EXP-001",
                recommendation=RecommendationType.CONTINUE,
                evidence="",
                scores=CompositeScore(),
                trajectory=SignalTrajectory.FLAT,
                kill_criteria_status=[],
                days_active=20,
            ),
        ]
        allocs = compute_resource_allocation(recs)
        assert len(allocs) == 1
        assert allocs[0].percentage == pytest.approx(100.0)


class TestPipelineCandidates:
    def test_counts_new_and_investigating(self):
        conn = _make_conn()
        _make_domain_candidate(conn, "DC-001", DomainStatus.NEW)
        _make_domain_candidate(conn, "DC-002", DomainStatus.INVESTIGATING)
        _make_domain_candidate(conn, "DC-003", DomainStatus.ACTIVE)
        _make_domain_candidate(conn, "DC-004", DomainStatus.KILLED)
        assert _count_pipeline_candidates(conn) == 2

    def test_empty_pipeline(self):
        conn = _make_conn()
        assert _count_pipeline_candidates(conn) == 0


class TestOverInvestment:
    def test_flags_old_experiment(self):
        now = datetime.now()
        exps = [
            Experiment(
                id="EXP-001",
                pain_point_id="PP-001",
                kill_criteria=[],
                created_at=now - timedelta(days=100),
            ),
            Experiment(
                id="EXP-002",
                pain_point_id="PP-002",
                kill_criteria=[],
                created_at=now - timedelta(days=10),
            ),
            Experiment(
                id="EXP-003",
                pain_point_id="PP-003",
                kill_criteria=[],
                created_at=now - timedelta(days=10),
            ),
        ]
        result = _detect_over_investment(exps, now)
        assert "EXP-001" in result
        assert "EXP-002" not in result

    def test_single_experiment_no_flag(self):
        now = datetime.now()
        exps = [
            Experiment(
                id="EXP-001",
                pain_point_id="PP-001",
                kill_criteria=[],
                created_at=now - timedelta(days=100),
            ),
        ]
        assert _detect_over_investment(exps, now) == []


# --- Review and decision tests ---


class TestGenerateReview:
    @patch("bte.modules.portfolio_manager.review.llm.complete")
    @patch("bte.modules.portfolio_manager.review.llm.extract")
    def test_generates_complete_review(self, mock_extract, mock_complete):
        mock_complete.return_value = "# Weekly Review\n\nAll experiments on track."
        mock_extract.return_value = PivotSuggestion(
            strong_dimension="demand",
            score=0.8,
            suggestion="Focus on demand generation.",
        )

        conn = _make_conn()
        now = datetime.now()
        # One continuing, one pivot-worthy
        _make_experiment(
            conn,
            exp_id="EXP-001",
            scores=CompositeScore(demand=0.4, engagement=0.4, overall=0.4),
            created_at=now - timedelta(days=20),
        )
        _make_experiment(
            conn,
            exp_id="EXP-002",
            pp_id="PP-002",
            scores=CompositeScore(demand=0.8, engagement=0.2, overall=0.4),
            created_at=now - timedelta(days=20),
        )

        review = generate_review(conn, now=now)
        assert len(review.recommendations) == 2
        assert review.portfolio_health.active_count == 2
        assert review.briefing == "# Weekly Review\n\nAll experiments on track."
        assert len(review.resource_allocation) > 0

        # LLM was called for briefing
        mock_complete.assert_called_once()
        # LLM was called for pivot suggestion (EXP-002 should be PIVOT)
        mock_extract.assert_called_once()

    @patch("bte.modules.portfolio_manager.review.llm.complete")
    def test_no_pivot_no_extract_call(self, mock_complete):
        mock_complete.return_value = "# Review\n\nNothing to pivot."

        conn = _make_conn()
        now = datetime.now()
        # Only continuing experiments (no pivot candidates)
        _make_experiment(
            conn,
            exp_id="EXP-001",
            scores=CompositeScore(demand=0.4, engagement=0.4, overall=0.4),
            created_at=now - timedelta(days=20),
        )

        review = generate_review(conn, now=now)
        assert len(review.recommendations) == 1
        assert review.recommendations[0].pivot_suggestion is None


class TestRecordDecision:
    def test_record_and_retrieve(self):
        conn = _make_conn()
        now = datetime.now()

        rd = record_decision(
            conn,
            experiment_id="EXP-001",
            review_date=now,
            recommendation=RecommendationType.CONTINUE,
            decision=RecommendationType.CONTINUE,
        )
        assert rd.id == "RD-001"
        assert rd.experiment_id == "EXP-001"

        decisions = list_decisions(conn)
        assert len(decisions) == 1
        assert decisions[0].id == "RD-001"

    def test_override_recorded(self):
        conn = _make_conn()
        now = datetime.now()

        rd = record_decision(
            conn,
            experiment_id="EXP-001",
            review_date=now,
            recommendation=RecommendationType.KILL,
            decision=RecommendationType.CONTINUE,
            override_reason="I believe the experiment needs more time.",
        )
        assert rd.recommendation == RecommendationType.KILL
        assert rd.decision == RecommendationType.CONTINUE
        assert rd.override_reason == "I believe the experiment needs more time."

    def test_filter_by_experiment(self):
        conn = _make_conn()
        now = datetime.now()

        record_decision(
            conn,
            experiment_id="EXP-001",
            review_date=now,
            recommendation=RecommendationType.CONTINUE,
            decision=RecommendationType.CONTINUE,
        )
        record_decision(
            conn,
            experiment_id="EXP-002",
            review_date=now,
            recommendation=RecommendationType.KILL,
            decision=RecommendationType.KILL,
        )

        exp1_decisions = list_decisions(conn, experiment_id="EXP-001")
        assert len(exp1_decisions) == 1
        assert exp1_decisions[0].experiment_id == "EXP-001"

    def test_sequential_ids(self):
        conn = _make_conn()
        now = datetime.now()

        rd1 = record_decision(
            conn,
            experiment_id="EXP-001",
            review_date=now,
            recommendation=RecommendationType.CONTINUE,
            decision=RecommendationType.CONTINUE,
        )
        rd2 = record_decision(
            conn,
            experiment_id="EXP-002",
            review_date=now,
            recommendation=RecommendationType.KILL,
            decision=RecommendationType.KILL,
        )
        assert rd1.id == "RD-001"
        assert rd2.id == "RD-002"

    def test_decision_persists_across_reload(self):
        conn = _make_conn()
        now = datetime.now()

        record_decision(
            conn,
            experiment_id="EXP-001",
            review_date=now,
            recommendation=RecommendationType.CONTINUE,
            decision=RecommendationType.DOUBLE_DOWN,
            override_reason="Strong gut feeling",
            notes="Talked to 3 potential customers this week",
        )

        # Reload from DB
        decisions = list_models(conn, "review_decisions", ReviewDecision)
        assert len(decisions) == 1
        d = decisions[0]
        assert d.decision == RecommendationType.DOUBLE_DOWN
        assert d.override_reason == "Strong gut feeling"
        assert d.notes == "Talked to 3 potential customers this week"
