#!/usr/bin/env python3
"""Manual validation script for the BTE Intelligence Layer (T-001-07).

Runs the full mine → discover pipeline with real LLM + real network.
Requires ANTHROPIC_API_KEY environment variable.

Usage:
    uv run python scripts/validate_intelligence_layer.py [--sources indeed,reddit]

Output is written to docs/active/work/T-001-07/validation-results.md
"""

from __future__ import annotations

import os
import sqlite3
import sys
import textwrap
from datetime import datetime
from pathlib import Path

# Add src to path for direct script execution
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from bte.cli.formatting import composite_score
from bte.core.config import Capability, OperatorProfile
from bte.core.db import init_db
from bte.core.models import DomainCandidate, PainPoint
from bte.core.scraper import Scraper
from bte.modules.customer_discovery.engine import DiscoveryEngine, DiscoveryError
from bte.core.source_config import build_rate_limits, load_sources_config
from bte.modules.workflow_miner.adapters import (
    DevToMinerAdapter,
    HackerNewsMinerAdapter,
    ONetMinerAdapter,
    StackExchangeMinerAdapter,
)
from bte.modules.workflow_miner.miner import MinerError, WorkflowMiner

RESULTS_PATH = Path(__file__).resolve().parent.parent / "docs/active/work/T-001-07/validation-results.md"

# Real operator profile — builder's actual capabilities
OPERATOR = OperatorProfile(
    name="Solo Dev (LLM-native builder)",
    capabilities=[
        Capability(
            category="software",
            subcategories=[
                "web applications", "CLI tools", "automation scripts",
                "API integrations", "data pipelines",
            ],
            proficiency="expert",
        ),
        Capability(
            category="data_analysis",
            subcategories=[
                "web scraping", "NLP", "text extraction",
                "data processing", "reporting dashboards",
            ],
            proficiency="advanced",
        ),
        Capability(
            category="content",
            subcategories=["technical writing", "documentation"],
            proficiency="intermediate",
        ),
    ],
    tools=[
        "Python", "Claude API", "LLM prompt engineering",
        "PostgreSQL", "SQLite", "React", "httpx", "BeautifulSoup",
    ],
    delivery_speed="days",
    cost_structure="Solo operator, low overhead, per-project or monthly retainer",
    quality_tier="professional",
    domain_experience=[
        "SaaS", "developer tools", "data processing",
        "document automation", "web scraping services",
    ],
    strengths=[
        "rapid prototyping with LLMs",
        "building extraction/parsing pipelines",
        "turning manual workflows into automated tools",
    ],
    constraints=[
        "solo operator — limited to one project at a time",
        "no mobile app development",
        "no enterprise sales motion — bottoms-up adoption only",
    ],
)


def _init_db() -> tuple[sqlite3.Connection, Path]:
    """Create a fresh validation DB."""
    db_dir = Path.home() / ".bte" / "validation"
    db_dir.mkdir(parents=True, exist_ok=True)
    db_path = db_dir / f"validation-{datetime.now():%Y%m%d-%H%M%S}.db"
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    init_db(conn)
    return conn, db_path


def _format_candidate(c: DomainCandidate) -> str:
    lines = [
        f"### {c.industry} / {c.workflow}",
        f"- **ID**: `{c.id}`",
        f"- **Role**: {c.role}",
        f"- **Composite Score**: {composite_score(c):.2f}",
        f"- **Pain Intensity**: {c.pain_intensity.value:.2f} — {c.pain_intensity.reasoning}",
        f"- **Market Size**: {c.market_size.low:,.0f} – {c.market_size.mid:,.0f} – {c.market_size.high:,.0f} {c.market_size.unit}",
        f"- **Willingness to Pay**: {c.willingness_to_pay.value:.2f} — {c.willingness_to_pay.reasoning}",
        f"- **Capability Match**: {c.capability_match.value:.2f} — {c.capability_match.reasoning}",
        f"- **Competition Density**: {c.competition_density.value:.2f} — {c.competition_density.reasoning}",
        "- **Evidence**:",
    ]
    for ev in c.evidence:
        quote_part = f' — "{ev.quote}"' if ev.quote else ""
        lines.append(f"  - [{ev.source}]({ev.url}){quote_part}")
    return "\n".join(lines)


def _format_pain_point(pp: PainPoint) -> str:
    lines = [
        f"### {pp.description[:80]}",
        f"- **ID**: `{pp.id}`",
        f"- **Frequency**: {pp.frequency.value:.2f} — {pp.frequency.reasoning}",
        f"- **Intensity**: {pp.intensity.value:.2f} — {pp.intensity.reasoning}",
        "- **User Language**:",
    ]
    for phrase in pp.user_language:
        lines.append(f'  - "{phrase}"')
    lines.append(f"- **Persona**: {pp.persona.role} ({pp.persona.industry})")
    lines.append(f"  - {pp.persona.description}")
    lines.append("- **Channels**:")
    for ch in pp.channels:
        url_part = f" ({ch.url})" if ch.url else ""
        lines.append(f"  - {ch.name} [{ch.type}]{url_part}")
    lines.append("- **Current Solutions**:")
    for sol in pp.current_solutions:
        price = f" — {sol.price}" if sol.price else ""
        lines.append(f"  - {sol.name}{price}: {', '.join(sol.shortcomings)}")
    lines.append(
        f"- **WTP**: ${pp.willingness_to_pay.low:.0f} – "
        f"${pp.willingness_to_pay.mid:.0f} – "
        f"${pp.willingness_to_pay.high:.0f} {pp.willingness_to_pay.unit}"
    )
    lines.append("- **Evidence**:")
    for ev in pp.evidence:
        lines.append(f"  - [{ev.source}]({ev.url})")
    return "\n".join(lines)


def main() -> None:
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("Error: ANTHROPIC_API_KEY environment variable not set.", file=sys.stderr)
        sys.exit(1)

    # Parse --sources flag
    sources = ["hackernews", "stackexchange", "devto"]
    for i, arg in enumerate(sys.argv[1:], 1):
        if arg == "--sources" and i < len(sys.argv) - 1:
            sources = [s.strip() for s in sys.argv[i + 1].split(",")]

    adapter_map = {
        "hackernews": HackerNewsMinerAdapter,
        "stackexchange": StackExchangeMinerAdapter,
        "onet": ONetMinerAdapter,
        "devto": DevToMinerAdapter,
    }
    adapters = []
    for s in sources:
        if s not in adapter_map:
            print(f"Unknown source: {s}. Available: {', '.join(adapter_map)}", file=sys.stderr)
            sys.exit(1)
        adapters.append(adapter_map[s]())

    print(f"Sources: {', '.join(sources)}")
    print(f"Operator: {OPERATOR.name}")
    print()

    conn, db_path = _init_db()
    print(f"DB: {db_path}")

    sources_config = load_sources_config()
    rate_limits, daily_budgets = build_rate_limits(sources_config)

    # --- Mine ---
    print("\n=== MINING ===")
    try:
        with Scraper(db_path, rate_limits=rate_limits, daily_budgets=daily_budgets) as scraper:
            miner = WorkflowMiner(scraper, conn, OPERATOR, adapters=adapters)
            candidates = miner.run()
    except MinerError as exc:
        print(f"Mining failed: {exc}", file=sys.stderr)
        sys.exit(1)

    candidates.sort(key=composite_score, reverse=True)
    print(f"Found {len(candidates)} candidate(s)\n")
    for c in candidates:
        print(f"  {c.id}  {composite_score(c):.2f}  {c.industry} / {c.workflow}")

    if not candidates:
        print("No candidates found. Cannot proceed to discovery.")
        sys.exit(1)

    # --- Discover ---
    top = candidates[0]
    print(f"\n=== DISCOVERY (top candidate: {top.id}) ===")
    print(f"Domain: {top.industry} / {top.workflow}\n")

    try:
        with Scraper(db_path, rate_limits=rate_limits, daily_budgets=daily_budgets) as scraper:
            engine = DiscoveryEngine(scraper, conn)
            pain_points = engine.run(top)
    except DiscoveryError as exc:
        print(f"Discovery failed: {exc}", file=sys.stderr)
        pain_points = []

    print(f"Found {len(pain_points)} pain point(s)\n")
    for pp in pain_points:
        print(f"  {pp.id}  freq={pp.frequency.value:.2f}  int={pp.intensity.value:.2f}  {pp.description[:60]}")

    # --- Write results ---
    print(f"\nWriting results to {RESULTS_PATH}")

    candidate_sections = "\n\n".join(_format_candidate(c) for c in candidates)
    pp_sections = "\n\n".join(_format_pain_point(pp) for pp in pain_points) if pain_points else "(no pain points)"

    results = textwrap.dedent(f"""\
    # T-001-07 Validation Results

    **Date**: {datetime.now():%Y-%m-%d %H:%M}
    **Sources**: {', '.join(sources)}
    **DB**: `{db_path}`

    ## Operator Profile

    - **Name**: {OPERATOR.name}
    - **Capabilities**: {', '.join(c.category + ' (' + c.proficiency + ')' for c in OPERATOR.capabilities)}
    - **Tools**: {', '.join(OPERATOR.tools)}
    - **Delivery Speed**: {OPERATOR.delivery_speed}
    - **Domain Experience**: {', '.join(OPERATOR.domain_experience)}
    - **Strengths**: {', '.join(OPERATOR.strengths)}
    - **Constraints**: {', '.join(OPERATOR.constraints)}

    ## Mining Results ({len(candidates)} candidates)

    {candidate_sections}

    ## Discovery Results ({len(pain_points)} pain points)

    Selected candidate: `{top.id}` — {top.industry} / {top.workflow}

    {pp_sections}

    ## Quality Assessment

    ### Candidate Viability
    - [ ] At least 5 candidates with non-trivial evidence
    - [ ] At least 1 candidate the operator recognizes as viable
    - [ ] Scoring dimensions discriminate (not all 0.8+)

    ### Pain Point Quality
    - [ ] User language is verbatim (not LLM-generated generic)
    - [ ] Personas are specific (role + situation + behavior)
    - [ ] Channels are concrete (specific subreddit names)
    - [ ] Evidence trails link to real sources

    ## Issues Found

    _(Fill in after evaluation)_

    ## Conclusions

    _(Fill in after evaluation)_
    """)

    RESULTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    RESULTS_PATH.write_text(results)
    print("Done.")

    conn.close()


if __name__ == "__main__":
    main()
