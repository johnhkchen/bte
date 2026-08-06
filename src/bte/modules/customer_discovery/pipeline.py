"""LLM pipeline functions for customer discovery.

Two-phase map-reduce:
  Phase 1 (extract_complaints): Map over community post batches → ComplaintSnippets
  Phase 2 (build_pain_points): Reduce all snippets → clustered PainPointAnalysis objects
"""

from __future__ import annotations

from collections import defaultdict

from bte.core import llm
from bte.core.models import DomainCandidate
from bte.modules.customer_discovery.models import (
    CommunityPost,
    ComplaintExtractionResult,
    ComplaintSnippet,
    DiscoveryAnalysisResult,
    PainPointAnalysis,
)

MAX_SNIPPETS = 200

_EXTRACTION_SYSTEM = """\
You are a customer discovery researcher extracting complaints from community discussions.

Your job: identify every distinct pain point, frustration, or complaint expressed in the text.

Rules:
- Capture the user's exact language — their words, not yours.
- Each complaint should include:
  - A clear pain description (what hurts and why)
  - The exact phrases the user used (user_language field — verbatim quotes)
  - The current solution they mention, if any
  - The source and URL from the post metadata
- If a post contains no complaints, skip it.
- Do NOT invent complaints that aren't in the text.
- Do NOT paraphrase — preserve the user's voice.
"""

_ANALYSIS_SYSTEM = """\
You are a customer discovery analyst. You receive extracted complaint snippets from \
multiple community sources and must cluster, analyze, and score them.

For each pain point cluster, produce:
1. **theme**: A short descriptive name for this pain category.
2. **description**: What the pain is, in the users' language (not marketing speak).
3. **user_language**: The most representative exact phrases from the sources.
4. **frequency**: Score 0-1 based on how often this pain appears across the data. \
More mentions across more sources = higher score.
5. **intensity**: Score 0-1 based on the emotional intensity and impact. \
Words like "nightmare", "hours wasted", "losing clients" indicate high intensity.
6. **current_solutions**: What tools/workarounds people currently use, and their shortcomings.
7. **willingness_to_pay**: Estimate based on current spend, language intensity, \
failed DIY attempts, and explicit price mentions. Provide low/mid/high in USD/month.
8. **persona**: A specific person, not a category. Include role, industry, description, \
budget authority, and technical sophistication. \
Example: "Solo wedding photographer shooting 30+ events/year who spends 3+ hours per event \
on culling and editing, running a one-person business with $50-200/month tool budget."
9. **channels**: Where do these people congregate? How do they find tools? \
Include specific subreddits, forums, review sites, events, podcasts.
10. **evidence_urls**: Source URLs that support this pain point.
11. **source_names**: Which sources contributed (e.g., ["reddit", "g2"]).

CRITICAL: Complaints mentioned in multiple sources (cross-source validation) should score \
HIGHER on frequency than single-source complaints. Multi-source evidence is stronger signal.

Return 3-8 distinct pain point clusters, ordered by strength of evidence (frequency * intensity).
"""


def extract_complaints(
    posts: list[CommunityPost], batch_size: int = 5
) -> list[ComplaintSnippet]:
    """Phase 1: Extract complaint snippets from community posts.

    Batches posts to keep individual LLM calls within context limits.
    """
    if not posts:
        return []

    all_snippets: list[ComplaintSnippet] = []

    for i in range(0, len(posts), batch_size):
        batch = posts[i : i + batch_size]
        prompt = _format_extraction_prompt(batch)
        result = llm.extract(prompt, ComplaintExtractionResult, system=_EXTRACTION_SYSTEM)
        all_snippets.extend(result.snippets)

    return all_snippets


def build_pain_points(
    snippets: list[ComplaintSnippet], candidate: DomainCandidate
) -> list[PainPointAnalysis]:
    """Phase 2: Cluster snippets into pain points with scoring and personas.

    Caps input at MAX_SNIPPETS, prioritizing source diversity via round-robin.
    """
    if not snippets:
        return []

    capped = _cap_snippets(snippets, MAX_SNIPPETS)
    prompt = _format_analysis_prompt(capped, candidate)
    result = llm.extract(prompt, DiscoveryAnalysisResult, system=_ANALYSIS_SYSTEM)
    return result.pain_points


def _format_extraction_prompt(posts: list[CommunityPost]) -> str:
    """Format a batch of posts into an extraction prompt."""
    parts: list[str] = []
    for i, post in enumerate(posts, 1):
        parts.append(
            f"--- Post {i} ---\n"
            f"Source: {post.source}\n"
            f"URL: {post.url}\n"
            f"Title: {post.title}\n"
            f"Content:\n{post.content}\n"
        )
    return (
        "Extract all complaints and pain points from these community posts.\n\n"
        + "\n".join(parts)
    )


def _format_analysis_prompt(
    snippets: list[ComplaintSnippet], candidate: DomainCandidate
) -> str:
    """Format snippets and domain context into a clustering/analysis prompt."""
    snippet_parts: list[str] = []
    for i, s in enumerate(snippets, 1):
        snippet_parts.append(
            f"{i}. [{s.source}] {s.pain_description}\n"
            f"   User language: {', '.join(s.user_language)}\n"
            f"   Current solution: {s.current_solution or 'none mentioned'}\n"
            f"   URL: {s.url}"
        )

    return (
        f"Domain: {candidate.industry} — {candidate.role} — {candidate.workflow}\n\n"
        f"Extracted complaints ({len(snippets)} total):\n\n"
        + "\n".join(snippet_parts)
        + "\n\nCluster these into distinct pain points and analyze each one."
    )


def _cap_snippets(snippets: list[ComplaintSnippet], limit: int) -> list[ComplaintSnippet]:
    """Cap snippet count with source-diverse round-robin selection."""
    if len(snippets) <= limit:
        return snippets

    by_source: dict[str, list[ComplaintSnippet]] = defaultdict(list)
    for s in snippets:
        by_source[s.source].append(s)

    result: list[ComplaintSnippet] = []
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
