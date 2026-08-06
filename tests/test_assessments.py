"""Tests for experiment assessment generation."""

from __future__ import annotations

import sqlite3
from datetime import datetime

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
from bte.modules.signal_evaluator.experiments import create_experiment
from bte.modules.signal_evaluator.models import (
    MAX_EVIDENCE_PER_DIMENSION,
    MAX_NOTABLE_SIGNALS,
    ScoreSnapshot,
)
from bte.modules.signal_evaluator.assessments import (
    _analyze_dimension,
    _classify_dimension,
    _find_notable_signals,
    _rank_experiment,
    generate_all_assessments,
    generate_assessment,
)
from bte.modules.signal_evaluator.scoring import score_experiment
from bte.modules.signal_evaluator.signals import record_signal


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


def _make_experiment(
    conn: sqlite3.Connection,
    pp_id: str = "PP-001",
    stage: ExperimentStage = ExperimentStage.MVE,
    score: CompositeScore | None = None,
) -> str:
    """Create pain point + experiment, return experiment ID."""
    # Only create the pain point if it doesn't exist yet
    from bte.core.db import load_model

    if load_model(conn, "pain_points", pp_id, PainPoint) is None:
        _make_pain_point(conn, pp_id)
    exp = create_experiment(
        conn,
        pp_id,
        [KillCriteria(description="test", metric="demand", threshold=0.1, timeframe_days=14)],
    )
    if stage != ExperimentStage.MVE:
        exp.stage = stage
    if score is not None:
        exp.signal_score = score
    store_model(conn, "experiments", exp)
    return exp.id


# --- _classify_dimension tests ---


class TestClassifyDimension:
    def test_strong_score(self):
        assert _classify_dimension(0.5, SignalTrajectory.FLAT) == "working"

    def test_at_strong_threshold(self):
        assert _classify_dimension(0.4, SignalTrajectory.FLAT) == "working"

    def test_weak_score_declining(self):
        assert _classify_dimension(0.2, SignalTrajectory.DECLINING) == "not_working"

    def test_weak_score_flat(self):
        assert _classify_dimension(0.1, SignalTrajectory.FLAT) == "not_working"

    def test_rising_low_score_is_working(self):
        """Low score but rising trajectory → classified as working."""
        assert _classify_dimension(0.1, SignalTrajectory.RISING) == "working"

    def test_middle_ground_omitted(self):
        """Score between WEAK and STRONG with FLAT trajectory → None."""
        assert _classify_dimension(0.35, SignalTrajectory.FLAT) is None


# --- _analyze_dimension tests ---


class TestAnalyzeDimension:
    def test_rising_trajectory(self):
        analysis = _analyze_dimension("demand", 0.5, 0.3, [], sensitivity=0.05)
        assert analysis.trajectory == SignalTrajectory.RISING

    def test_declining_trajectory(self):
        analysis = _analyze_dimension("demand", 0.3, 0.5, [], sensitivity=0.05)
        assert analysis.trajectory == SignalTrajectory.DECLINING

    def test_flat_trajectory(self):
        analysis = _analyze_dimension("demand", 0.5, 0.48, [], sensitivity=0.05)
        assert analysis.trajectory == SignalTrajectory.FLAT

    def test_no_previous_is_flat(self):
        analysis = _analyze_dimension("demand", 0.5, None, [], sensitivity=0.05)
        assert analysis.trajectory == SignalTrajectory.FLAT

    def test_evidence_capped(self):
        """Only top N signals included as evidence."""
        from bte.core.models import Signal, SignalSource

        signals = [
            Signal(
                id=f"SIG-{i:03d}",
                experiment_id="EXP-001",
                source=SignalSource.MVE_ANALYTICS,
                type=SignalType.DEMAND,
                value={"count": i},
                raw_evidence=f"evidence {i}",
                timestamp=datetime(2024, 1, i + 1),
            )
            for i in range(10)
        ]
        analysis = _analyze_dimension("demand", 0.5, None, signals, sensitivity=0.05)
        assert len(analysis.evidence) == MAX_EVIDENCE_PER_DIMENSION
        # Most recent first
        assert analysis.evidence[0].id == "SIG-009"


# --- _find_notable_signals tests ---


class TestNotableSignals:
    def _make_signal(self, sig_id: str, sig_type: SignalType) -> "Signal":
        from bte.core.models import Signal, SignalSource

        return Signal(
            id=sig_id,
            experiment_id="EXP-001",
            source=SignalSource.CONVERSATION,
            type=sig_type,
            value={"note": "test"},
            raw_evidence="test evidence",
        )

    def test_wtp_signals_notable(self):
        signals = [self._make_signal("SIG-001", SignalType.WILLINGNESS_TO_PAY)]
        notable = _find_notable_signals(signals)
        assert len(notable) == 1

    def test_organic_growth_notable(self):
        signals = [self._make_signal("SIG-001", SignalType.ORGANIC_GROWTH)]
        notable = _find_notable_signals(signals)
        assert len(notable) == 1

    def test_demand_not_notable(self):
        signals = [self._make_signal("SIG-001", SignalType.DEMAND)]
        notable = _find_notable_signals(signals)
        assert len(notable) == 0

    def test_engagement_not_notable(self):
        signals = [self._make_signal("SIG-001", SignalType.ENGAGEMENT)]
        notable = _find_notable_signals(signals)
        assert len(notable) == 0

    def test_capped_at_max(self):
        from bte.core.models import Signal, SignalSource

        signals = [
            Signal(
                id=f"SIG-{i:03d}",
                experiment_id="EXP-001",
                source=SignalSource.CONVERSATION,
                type=SignalType.WILLINGNESS_TO_PAY,
                value={"offered": True},
                raw_evidence=f"user {i} offered to pay",
                timestamp=datetime(2024, 1, i + 1),
            )
            for i in range(15)
        ]
        notable = _find_notable_signals(signals)
        assert len(notable) == MAX_NOTABLE_SIGNALS


# --- _rank_experiment tests ---


class TestRanking:
    def test_single_experiment(self):
        conn = _make_conn()
        exp_id = _make_experiment(
            conn, score=CompositeScore(overall=0.5),
        )
        rank, total = _rank_experiment(conn, exp_id)
        assert rank == 1
        assert total == 1

    def test_multiple_experiments(self):
        conn = _make_conn()
        # Create three experiments with different scores
        exp1 = _make_experiment(
            conn, pp_id="PP-001",
            score=CompositeScore(overall=0.3),
        )
        exp2 = _make_experiment(
            conn, pp_id="PP-002",
            score=CompositeScore(overall=0.7),
        )
        exp3 = _make_experiment(
            conn, pp_id="PP-003",
            score=CompositeScore(overall=0.5),
        )
        rank1, total1 = _rank_experiment(conn, exp1)
        rank2, total2 = _rank_experiment(conn, exp2)
        rank3, total3 = _rank_experiment(conn, exp3)

        assert total1 == total2 == total3 == 3
        assert rank2 == 1  # Highest score
        assert rank3 == 2
        assert rank1 == 3  # Lowest score

    def test_killed_excluded(self):
        conn = _make_conn()
        exp1 = _make_experiment(
            conn, pp_id="PP-001",
            score=CompositeScore(overall=0.5),
        )
        exp2 = _make_experiment(
            conn, pp_id="PP-002",
            stage=ExperimentStage.KILLED,
            score=CompositeScore(overall=0.9),
        )
        rank1, total1 = _rank_experiment(conn, exp1)
        assert rank1 == 1
        assert total1 == 1  # Killed not counted


# --- End-to-end assessment tests ---


class TestGenerateAssessment:
    def test_full_assessment(self):
        """End-to-end: record signals, score, then generate assessment."""
        conn = _make_conn()
        exp_id = _make_experiment(conn)

        # Record signals across dimensions
        record_signal(
            conn, exp_id, SignalSource.MVE_ANALYTICS, SignalType.DEMAND,
            {"signup_count": 15}, "15 signups this week",
        )
        record_signal(
            conn, exp_id, SignalSource.MVE_ANALYTICS, SignalType.ENGAGEMENT,
            {"rate": 0.6}, "60% return rate",
        )
        record_signal(
            conn, exp_id, SignalSource.CONVERSATION, SignalType.WILLINGNESS_TO_PAY,
            {"offered_to_pay": True}, "User offered to pay $50/mo",
        )
        record_signal(
            conn, exp_id, SignalSource.CONVERSATION, SignalType.ORGANIC_GROWTH,
            {"referrals": 2}, "Two unprompted referrals",
        )

        # Score the experiment (creates snapshot)
        score_experiment(conn, exp_id)

        # Generate assessment
        assessment = generate_assessment(conn, exp_id)
        assert assessment.experiment_id == exp_id
        assert assessment.rank == 1
        assert assessment.total_active == 1
        assert assessment.overall_score > 0.0

        # Check dimensions are classified
        all_dims = [d.dimension for d in assessment.working + assessment.not_working]
        # At least some dimensions should be classified
        assert len(assessment.working) + len(assessment.not_working) > 0

        # WTP and organic growth signals should be notable
        notable_types = {s.type for s in assessment.notable_signals}
        assert SignalType.WILLINGNESS_TO_PAY in notable_types
        assert SignalType.ORGANIC_GROWTH in notable_types

    def test_assessment_with_no_signals(self):
        """Experiment with no signals → empty working/not_working, zero score."""
        conn = _make_conn()
        exp_id = _make_experiment(conn)

        assessment = generate_assessment(conn, exp_id)
        assert assessment.experiment_id == exp_id
        assert assessment.overall_score == 0.0
        assert len(assessment.notable_signals) == 0
        # All dimensions at 0.0 → should be in not_working (below WEAK_THRESHOLD)
        not_working_dims = {d.dimension for d in assessment.not_working}
        assert "demand" in not_working_dims
        assert "engagement" in not_working_dims

    def test_generate_all_assessments(self):
        """Batch assessment generation skips killed experiments."""
        conn = _make_conn()
        exp1 = _make_experiment(conn, pp_id="PP-001")
        exp2 = _make_experiment(
            conn, pp_id="PP-002", stage=ExperimentStage.KILLED,
        )

        assessments = generate_all_assessments(conn)
        assert len(assessments) == 1
        assert assessments[0].experiment_id == exp1
