"""Review orchestrator: briefing generation and decision recording.

Combines recommendation classification, portfolio analysis, and LLM-generated
narrative into a complete weekly portfolio review.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime

from bte.core import llm
from bte.core.db import list_models, store_model
from bte.modules.portfolio_manager.analysis import (
    compute_portfolio_health,
    compute_resource_allocation,
)
from bte.modules.portfolio_manager.models import (
    PivotSuggestion,
    PortfolioReview,
    RecommendationType,
    ResourceAllocation,
    Recommendation,
    ReviewDecision,
    PortfolioHealth,
)
from bte.modules.portfolio_manager.recommendations import classify_all_active


BRIEFING_SYSTEM_PROMPT = """\
You are the Portfolio Manager for a business turnaround engine. You produce
weekly portfolio review briefings. Your tone is direct, evidence-based, and
dispassionate. You are an advisor, not a cheerleader.

Write a structured markdown briefing covering:
1. Executive summary (2-3 sentences on overall portfolio health)
2. Per-experiment section: one paragraph + key metrics + recommendation
3. Resource allocation: where operator time should go this week
4. Pipeline: new candidates worth considering

Use the structured data provided. Do not invent data. Be concise."""

PIVOT_SYSTEM_PROMPT = """\
You are analyzing an experiment that shows mixed signal. One dimension is strong
while the overall score is moderate. Suggest a specific pivot direction that
leverages the strong dimension. Be concrete and actionable."""


def generate_review(
    conn: sqlite3.Connection,
    max_concurrent: int = 5,
    *,
    now: datetime | None = None,
) -> PortfolioReview:
    """Generate a complete weekly portfolio review.

    Orchestrates: classify all active → generate pivot suggestions →
    analyze portfolio → compute allocation → generate briefing.

    Args:
        conn: Database connection.
        max_concurrent: Maximum recommended concurrent experiments.
        now: Current time (injectable for testing).

    Returns:
        PortfolioReview with recommendations, health, allocation, and briefing.
    """
    now = now or datetime.now()

    recommendations = classify_all_active(conn, now=now)

    # Generate pivot suggestions for pivot recommendations
    for rec in recommendations:
        if rec.recommendation == RecommendationType.PIVOT:
            rec.pivot_suggestion = _generate_pivot_suggestion(rec)

    health = compute_portfolio_health(conn, max_concurrent, now=now)
    allocations = compute_resource_allocation(recommendations)
    briefing = _generate_briefing(recommendations, health, allocations)

    return PortfolioReview(
        review_date=now,
        recommendations=recommendations,
        portfolio_health=health,
        resource_allocation=allocations,
        briefing=briefing,
    )


def record_decision(
    conn: sqlite3.Connection,
    experiment_id: str,
    review_date: datetime,
    recommendation: RecommendationType,
    decision: RecommendationType,
    override_reason: str = "",
    notes: str = "",
) -> ReviewDecision:
    """Record an operator's decision for an experiment review.

    Args:
        conn: Database connection.
        experiment_id: Which experiment.
        review_date: When the review occurred.
        recommendation: What the PM recommended.
        decision: What the operator decided.
        override_reason: Why the operator disagreed (if different).
        notes: Optional operator notes.

    Returns:
        The persisted ReviewDecision.
    """
    rd = ReviewDecision(
        id=_next_decision_id(conn),
        experiment_id=experiment_id,
        review_date=review_date,
        recommendation=recommendation,
        decision=decision,
        override_reason=override_reason,
        notes=notes,
    )
    store_model(conn, "review_decisions", rd)
    return rd


def list_decisions(
    conn: sqlite3.Connection,
    experiment_id: str | None = None,
) -> list[ReviewDecision]:
    """List review decisions, optionally filtered by experiment.

    Returns decisions ordered by review_date descending.
    """
    decisions = list_models(conn, "review_decisions", ReviewDecision)
    if experiment_id is not None:
        decisions = [d for d in decisions if d.experiment_id == experiment_id]
    decisions.sort(key=lambda d: d.review_date, reverse=True)
    return decisions


def _generate_briefing(
    recommendations: list[Recommendation],
    health: PortfolioHealth,
    allocations: list[ResourceAllocation],
) -> str:
    """Generate markdown briefing narrative via LLM."""
    data_summary = _format_review_data(recommendations, health, allocations)
    return llm.complete(data_summary, system=BRIEFING_SYSTEM_PROMPT)


def _generate_pivot_suggestion(rec: Recommendation) -> PivotSuggestion:
    """Generate a structured pivot suggestion via LLM."""
    prompt = (
        f"Experiment {rec.experiment_id} has an overall score of "
        f"{rec.scores.overall:.2f} but shows strength in specific dimensions:\n"
        f"- demand: {rec.scores.demand:.2f}\n"
        f"- engagement: {rec.scores.engagement:.2f}\n"
        f"- willingness_to_pay: {rec.scores.willingness_to_pay:.2f}\n"
        f"- organic_growth: {rec.scores.organic_growth:.2f}\n\n"
        f"The experiment has been active for {rec.days_active} days with "
        f"trajectory: {rec.trajectory.value}.\n\n"
        f"Identify the strongest dimension and suggest a pivot direction."
    )
    return llm.extract(prompt, PivotSuggestion, system=PIVOT_SYSTEM_PROMPT)


def _format_review_data(
    recommendations: list[Recommendation],
    health: PortfolioHealth,
    allocations: list[ResourceAllocation],
) -> str:
    """Format structured review data as a prompt for the LLM."""
    lines = ["# Portfolio Review Data\n"]

    lines.append("## Portfolio Health")
    lines.append(f"- Active experiments: {health.active_count}/{health.max_concurrent}")
    lines.append(f"- Pipeline candidates: {health.pipeline_candidates}")
    lines.append(f"- Created (30d): {health.experiments_created_30d}")
    lines.append(f"- Killed (30d): {health.experiments_killed_30d}")
    lines.append(f"- Velocity healthy: {health.velocity_healthy}")
    if health.over_invested_experiments:
        lines.append(
            f"- Over-invested: {', '.join(health.over_invested_experiments)}"
        )
    lines.append("")

    lines.append("## Experiment Recommendations\n")
    for rec in recommendations:
        lines.append(f"### {rec.experiment_id}")
        lines.append(f"- Recommendation: **{rec.recommendation.value}**")
        lines.append(f"- Overall score: {rec.scores.overall:.2f}")
        lines.append(
            f"- Dimensions: demand={rec.scores.demand:.2f}, "
            f"engagement={rec.scores.engagement:.2f}, "
            f"wtp={rec.scores.willingness_to_pay:.2f}, "
            f"growth={rec.scores.organic_growth:.2f}"
        )
        lines.append(f"- Trajectory: {rec.trajectory.value}")
        lines.append(f"- Days active: {rec.days_active}")
        lines.append(f"- Evidence: {rec.evidence}")
        if rec.pivot_suggestion:
            lines.append(
                f"- Pivot suggestion: focus on {rec.pivot_suggestion.strong_dimension} "
                f"({rec.pivot_suggestion.score:.2f}) — {rec.pivot_suggestion.suggestion}"
            )
        lines.append("")

    lines.append("## Suggested Resource Allocation\n")
    for alloc in allocations:
        lines.append(
            f"- {alloc.experiment_id}: {alloc.percentage:.1f}% "
            f"({alloc.recommendation.value})"
        )

    return "\n".join(lines)


def _next_decision_id(conn: sqlite3.Connection) -> str:
    """Generate the next sequential decision ID (RD-001, RD-002, ...)."""
    decisions = list_models(conn, "review_decisions", ReviewDecision)
    if not decisions:
        return "RD-001"

    max_num = 0
    for d in decisions:
        if d.id.startswith("RD-"):
            try:
                num = int(d.id[3:])
                max_num = max(max_num, num)
            except ValueError:
                continue
    return f"RD-{max_num + 1:03d}"
