"""LLM pipeline functions for the Workflow Miner.

Two-phase map-reduce:
  Phase 1 (extract_signals): Map over source document batches -> WorkflowSignals
  Phase 2 (score_candidates): Reduce all signals + operator profile -> ScoredCandidates
"""

from __future__ import annotations

from collections import defaultdict

from bte.core import llm
from bte.core.config import OperatorProfile
from bte.modules.workflow_miner.models import (
    MinerAnalysisResult,
    ScoredCandidate,
    SignalExtractionResult,
    SourceDocument,
    WorkflowSignal,
)

MAX_SIGNALS = 200

_EXTRACTION_SYSTEM = """\
You are a market researcher identifying manual, expensive, or repetitive production \
workflows from job postings, freelancer listings, and community discussions.

Your job: find every distinct workflow that involves significant manual labor, high cost, \
or repetitive effort in a production/delivery context.

Rules:
- Each signal should describe a specific workflow (not a job title or product).
- Include the industry and role context.
- Capture exact pain indicators — quotes or phrases showing expense, time, frustration.
- Explain WHY this workflow could be automated with LLM-native tools.
- Include the source and URL from the document metadata.
- Skip generic/vague mentions. Only flag concrete workflows with clear pain signals.
- Do NOT invent signals that aren't in the text.
"""

_SCORING_SYSTEM = """\
You are a business opportunity analyst. You receive workflow signals from multiple \
data sources and an operator's capability profile. Your job: score, deduplicate, \
and rank these workflows as business opportunities.

For each distinct workflow opportunity, produce:
1. **industry**: The target industry.
2. **role**: The specific role or persona affected.
3. **workflow**: A clear description of the manual process.
4. **pain_intensity**: Score 0-1 — how painful/expensive is this workflow? \
Higher = more complaints, more cost, more time wasted.
5. **market_size**: Estimate low/mid/high with unit and reasoning — how many \
people/businesses have this problem?
6. **willingness_to_pay**: Score 0-1 — are they already paying for bad solutions? \
Higher = current spend on tools/freelancers, explicit price mentions.
7. **capability_match**: Score 0-1 — how well does the operator's stack serve this? \
Consider their capabilities, tools, delivery speed, and domain experience.
8. **competition_density**: Score 0-1 — how crowded is the solution space? \
Higher = MORE competition (worse for the operator). Lower = blue ocean.
9. **evidence_quotes**: Key quotes from the source data.
10. **evidence_urls**: Source URLs.
11. **reasoning**: Why this is or isn't a good opportunity.

CRITICAL: Merge duplicate workflows that appear across different sources. \
"Photo culling" from Hacker News and "image selection" from StackExchange are the same workflow. \
Merged candidates should have evidence from ALL contributing sources.

Rank candidates by overall opportunity strength: \
(pain_intensity * willingness_to_pay * capability_match) / competition_density.

Return 5-20 distinct candidates, ordered by strength.
"""


def extract_signals(
    docs: list[SourceDocument], batch_size: int = 5
) -> list[WorkflowSignal]:
    """Phase 1: Extract workflow signals from source documents.

    Batches documents to stay within LLM context limits.
    """
    if not docs:
        return []

    all_signals: list[WorkflowSignal] = []

    for i in range(0, len(docs), batch_size):
        batch = docs[i : i + batch_size]
        prompt = _format_extraction_prompt(batch)
        result = llm.extract(prompt, SignalExtractionResult, system=_EXTRACTION_SYSTEM)
        all_signals.extend(result.signals)

    return all_signals


def score_candidates(
    signals: list[WorkflowSignal],
    profile: OperatorProfile,
) -> list[ScoredCandidate]:
    """Phase 2: Score, deduplicate, and rank workflow signals.

    Caps input at MAX_SIGNALS with source-diverse round-robin.
    """
    if not signals:
        return []

    capped = _cap_signals(signals, MAX_SIGNALS)
    prompt = _format_scoring_prompt(capped, profile)
    result = llm.extract(prompt, MinerAnalysisResult, system=_SCORING_SYSTEM)
    return result.candidates


def _cap_signals(signals: list[WorkflowSignal], limit: int) -> list[WorkflowSignal]:
    """Cap signal count with source-diverse round-robin selection."""
    if len(signals) <= limit:
        return signals

    by_source: dict[str, list[WorkflowSignal]] = defaultdict(list)
    for s in signals:
        by_source[s.source].append(s)

    result: list[WorkflowSignal] = []
    iterators = {src: iter(items) for src, items in by_source.items()}

    while len(result) < limit and iterators:
        exhausted: list[str] = []
        for src, it in iterators.items():
            if len(result) >= limit:
                break
            item = next(it, None)
            if item is None:
                exhausted.append(src)
            else:
                result.append(item)
        for src in exhausted:
            del iterators[src]

    return result


def _format_extraction_prompt(docs: list[SourceDocument]) -> str:
    """Format a batch of source documents into a signal extraction prompt."""
    parts: list[str] = []
    for i, doc in enumerate(docs, 1):
        parts.append(
            f"--- Document {i} ---\n"
            f"Source: {doc.source}\n"
            f"URL: {doc.url}\n"
            f"Title: {doc.title}\n"
            f"Content:\n{doc.content}\n"
        )
    return (
        "Identify all manual, expensive, or repetitive production workflows "
        "in these documents.\n\n" + "\n".join(parts)
    )


def _format_scoring_prompt(
    signals: list[WorkflowSignal], profile: OperatorProfile
) -> str:
    """Format signals and operator profile into a scoring prompt."""
    signal_parts: list[str] = []
    for i, s in enumerate(signals, 1):
        signal_parts.append(
            f"{i}. [{s.source}] {s.industry} / {s.role} — {s.workflow}\n"
            f"   Pain indicators: {', '.join(s.pain_indicators)}\n"
            f"   Automation potential: {s.automation_potential}\n"
            f"   URL: {s.url}"
        )

    cap_parts: list[str] = []
    for cap in profile.capabilities:
        subs = ", ".join(cap.subcategories) if cap.subcategories else "general"
        cap_parts.append(f"  - {cap.category} ({cap.proficiency}): {subs}")

    profile_text = (
        f"Operator: {profile.name}\n"
        f"Capabilities:\n" + "\n".join(cap_parts) + "\n"
        f"Tools: {', '.join(profile.tools)}\n"
        f"Delivery speed: {profile.delivery_speed}\n"
        f"Quality tier: {profile.quality_tier}\n"
        f"Domain experience: {', '.join(profile.domain_experience)}\n"
        f"Strengths: {', '.join(profile.strengths)}\n"
        f"Constraints: {', '.join(profile.constraints)}"
    )

    return (
        f"## Operator Profile\n{profile_text}\n\n"
        f"## Workflow Signals ({len(signals)} total)\n\n"
        + "\n".join(signal_parts)
        + "\n\nScore, deduplicate, and rank these workflow opportunities "
        "against the operator's capabilities."
    )
