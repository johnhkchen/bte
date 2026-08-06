"""Integration tests: full mine → discover pipeline with mocked LLM.

Exercises the end-to-end flow: WorkflowMiner produces DomainCandidates,
DiscoveryEngine consumes the top candidate and produces PainPoints.
All LLM calls are mocked; all HTTP is mocked. Suitable for CI.
"""

from __future__ import annotations

import sqlite3
from unittest.mock import MagicMock, patch
from urllib.parse import urlparse

import httpx

from bte.cli.formatting import composite_score
from bte.core.config import Capability, OperatorProfile
from bte.core.db import init_db, list_models
from bte.core.models import (
    Channel,
    DomainCandidate,
    DomainStatus,
    Estimate,
    PainPoint,
    Persona,
    Score,
    Solution,
)
from bte.core.scraper import Scraper
from bte.modules.customer_discovery.engine import DiscoveryEngine
from bte.modules.customer_discovery.models import (
    CommunityPost,
    ComplaintExtractionResult,
    ComplaintSnippet,
    DiscoveryAnalysisResult,
    PainPointAnalysis,
)
from bte.modules.workflow_miner.miner import WorkflowMiner
from bte.modules.workflow_miner.models import (
    MinerAnalysisResult,
    ScoredCandidate,
    SignalExtractionResult,
    SourceDocument,
    WorkflowSignal,
)


# --- Helpers ---

PROFILE = OperatorProfile(
    name="Solo Dev",
    capabilities=[
        Capability(
            category="software",
            subcategories=["web apps", "automation", "data pipelines"],
            proficiency="expert",
        ),
        Capability(
            category="data_analysis",
            subcategories=["scraping", "NLP", "reporting"],
            proficiency="advanced",
        ),
    ],
    tools=["Python", "Claude API", "PostgreSQL", "React"],
    delivery_speed="days",
    quality_tier="professional",
    domain_experience=["SaaS", "developer tools", "data processing"],
    strengths=["rapid prototyping", "LLM integration", "web scraping"],
    constraints=["solo operator", "no mobile dev"],
)


def _make_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    init_db(conn)
    return conn


def _make_scraper() -> Scraper:
    transport = httpx.MockTransport(
        lambda req: httpx.Response(200, text="<html><body>mock</body></html>")
    )
    client = httpx.Client(transport=transport)
    return Scraper(db_path=":memory:", _client=client)


class _FakeMinerAdapter:
    def __init__(self, source_name: str, docs: list[SourceDocument]):
        self.source_name = source_name
        self._docs = docs

    def make_queries(self, profile: OperatorProfile) -> list[str]:
        return [f"https://example.com/{self.source_name}/search"]

    def fetch(self, scraper: Scraper, queries: list[str]) -> list[SourceDocument]:
        return self._docs


def _miner_source_docs() -> tuple[list[SourceDocument], list[SourceDocument]]:
    hn_docs = [
        SourceDocument(
            source="hackernews",
            url="https://news.ycombinator.com/item?id=abc123",
            title="Data Entry Specialist - Legal Contracts",
            content=(
                "We need someone to manually review and extract key terms from "
                "200+ legal contracts per week. Current process takes 6-8 hours "
                "per batch. Must be detail-oriented and familiar with contract law."
            ),
        ),
        SourceDocument(
            source="hackernews",
            url="https://news.ycombinator.com/item?id=def456",
            title="Proposal Writer - Government RFPs",
            content=(
                "Seeking experienced proposal writer to respond to government RFPs. "
                "Each response requires 40+ hours of research and writing. "
                "Current team spends 70% of time on repetitive compliance sections."
            ),
        ),
    ]
    se_docs = [
        SourceDocument(
            source="stackexchange",
            url="https://api.stackexchange.com/questions/abc123",
            title="Anyone else drowning in contract review?",
            content=(
                "Our paralegal team spends 3 full days per week just extracting "
                "terms from vendor contracts. We tried a few tools but nothing "
                "handles our custom clause library. Would kill for automation."
            ),
        ),
    ]
    return hn_docs, se_docs


def _miner_llm_responses() -> list:
    """Returns [SignalExtractionResult, MinerAnalysisResult] for miner pipeline."""
    signals = SignalExtractionResult(signals=[
        WorkflowSignal(
            industry="Legal",
            role="Paralegal",
            workflow="Contract term extraction and review",
            pain_indicators=["6-8 hours per batch", "200+ contracts/week", "3 full days"],
            automation_potential="LLM can parse contract clauses and extract structured terms",
            source="hackernews",
            url="https://news.ycombinator.com/item?id=abc123",
        ),
        WorkflowSignal(
            industry="Government Contracting",
            role="Proposal Writer",
            workflow="RFP compliance section drafting",
            pain_indicators=["40+ hours per response", "70% time on repetitive sections"],
            automation_potential="LLM can generate compliance boilerplate from templates",
            source="hackernews",
            url="https://news.ycombinator.com/item?id=def456",
        ),
        WorkflowSignal(
            industry="Legal",
            role="Paralegal",
            workflow="Vendor contract term extraction",
            pain_indicators=["3 full days per week", "would kill for automation"],
            automation_potential="LLM-based clause parsing with custom library support",
            source="stackexchange",
            url="https://api.stackexchange.com/questions/abc123",
        ),
    ])

    candidates = MinerAnalysisResult(candidates=[
        ScoredCandidate(
            industry="Legal",
            role="Paralegal / Legal Ops",
            workflow="Contract term extraction and review",
            pain_intensity=Score(value=0.85, reasoning="Multiple sources confirm 3+ days/week on manual extraction"),
            market_size=Estimate(
                low=50000, mid=150000, high=300000,
                unit="law firms and legal departments",
                reasoning="Every mid-to-large firm has this workflow",
            ),
            willingness_to_pay=Score(value=0.75, reasoning="Already paying for paralegal time; tried other tools"),
            capability_match=Score(value=0.90, reasoning="Strong NLP + LLM skills, doc processing experience"),
            competition_density=Score(value=0.40, reasoning="Existing tools don't handle custom clause libraries well"),
            evidence_quotes=[
                "6-8 hours per batch of 200+ contracts",
                "3 full days per week just extracting terms",
                "would kill for automation",
            ],
            evidence_urls=[
                "https://news.ycombinator.com/item?id=abc123",
                "https://api.stackexchange.com/questions/abc123",
            ],
            reasoning="Cross-source validation: HN discussion + StackExchange Q&A confirm high pain. "
            "Operator's NLP/LLM stack is ideal for contract parsing.",
        ),
        ScoredCandidate(
            industry="Government Contracting",
            role="Proposal Writer",
            workflow="RFP compliance section drafting",
            pain_intensity=Score(value=0.70, reasoning="40+ hours per response is significant"),
            market_size=Estimate(
                low=10000, mid=30000, high=60000,
                unit="contracting firms",
                reasoning="Niche but substantial market",
            ),
            willingness_to_pay=Score(value=0.60, reasoning="High labor cost implies budget exists"),
            capability_match=Score(value=0.75, reasoning="LLM template generation fits well"),
            competition_density=Score(value=0.55, reasoning="Several incumbents in GovTech space"),
            evidence_quotes=["40+ hours of research and writing", "70% time on repetitive compliance"],
            evidence_urls=["https://news.ycombinator.com/item?id=def456"],
            reasoning="Single source. Strong pain signal but more competitive market.",
        ),
    ])

    return [signals, candidates]


def _discovery_adapters() -> tuple[MagicMock, MagicMock]:
    hn = MagicMock()
    hn.source_name = "hackernews"
    hn.make_queries.return_value = ["https://hn.algolia.com/api/v1/search?query=legaltech"]
    hn.fetch.return_value = [
        CommunityPost(
            source="hackernews",
            url="https://news.ycombinator.com/item?id=xyz789",
            title="Contract review tools that actually work?",
            content=(
                "I'm a paralegal at a 50-person firm. We review 100+ vendor contracts "
                "a month and I spend literally half my week on it. Tried Kira and "
                "LawGeex but neither handles our custom indemnification clauses. "
                "I'm losing my mind doing this manually. Anyone found something that works?"
            ),
        ),
        CommunityPost(
            source="hackernews",
            url="https://news.ycombinator.com/item?id=qrs456",
            title="Our contract review process is broken",
            content=(
                "Senior associate here. We bill clients $400/hr but our juniors spend "
                "20+ hours per deal just extracting key terms from contracts. It's "
                "embarrassing how much time we waste. The partners won't invest in tech "
                "because 'we've always done it this way.'"
            ),
        ),
    ]

    g2 = MagicMock()
    g2.source_name = "g2"
    g2.make_queries.return_value = ["https://www.g2.com/categories/contract-management"]
    g2.fetch.return_value = [
        CommunityPost(
            source="g2",
            url="https://www.g2.com/products/kira-systems/reviews",
            title="Kira Systems Reviews",
            content=(
                "Review 1: 'Good for standard clauses but completely fails on our "
                "custom terms. We ended up going back to manual review.' "
                "Review 2: 'Setup took 3 months and we still can't get accuracy "
                "above 70% on non-standard clauses. Expensive for what you get.' "
                "Review 3: 'Love it for due diligence but the learning curve is steep "
                "and it doesn't integrate with our DMS.'"
            ),
        ),
    ]

    return hn, g2


def _discovery_llm_responses() -> list:
    """Returns [ComplaintExtractionResult, DiscoveryAnalysisResult]."""
    snippets = ComplaintExtractionResult(snippets=[
        ComplaintSnippet(
            pain_description="Manual contract term extraction takes half the work week",
            user_language=[
                "spend literally half my week on it",
                "losing my mind doing this manually",
            ],
            current_solution="Tried Kira and LawGeex",
            source="stackexchange",
            url="https://news.ycombinator.com/item?id=xyz789",
        ),
        ComplaintSnippet(
            pain_description="Custom clause handling fails in existing tools",
            user_language=[
                "neither handles our custom indemnification clauses",
                "completely fails on our custom terms",
            ],
            current_solution="Kira Systems",
            source="stackexchange",
            url="https://news.ycombinator.com/item?id=xyz789",
        ),
        ComplaintSnippet(
            pain_description="Junior associates wasting billable hours on extraction",
            user_language=[
                "20+ hours per deal just extracting key terms",
                "embarrassing how much time we waste",
            ],
            current_solution="Manual review by junior associates",
            source="stackexchange",
            url="https://news.ycombinator.com/item?id=qrs456",
        ),
        ComplaintSnippet(
            pain_description="Existing tools have poor accuracy on non-standard clauses",
            user_language=[
                "can't get accuracy above 70% on non-standard clauses",
                "went back to manual review",
                "expensive for what you get",
            ],
            current_solution="Kira Systems",
            source="g2",
            url="https://www.g2.com/products/kira-systems/reviews",
        ),
    ])

    analysis = DiscoveryAnalysisResult(pain_points=[
        PainPointAnalysis(
            theme="Manual contract term extraction",
            description=(
                "Paralegals and junior associates spend 50-70% of their work week "
                "manually extracting key terms from vendor contracts. The work is "
                "tedious, error-prone, and drains time from higher-value tasks."
            ),
            user_language=[
                "spend literally half my week on it",
                "20+ hours per deal just extracting key terms",
                "losing my mind doing this manually",
                "embarrassing how much time we waste",
            ],
            frequency=Score(value=0.90, reasoning="Mentioned in 3/3 sources — universal pain"),
            intensity=Score(value=0.85, reasoning="Strong emotional language: 'losing my mind', 'embarrassing'"),
            current_solutions=[
                Solution(
                    name="Manual review by paralegals/juniors",
                    description="Star rating and term extraction in Word/Excel",
                    shortcomings=["extremely slow", "error-prone", "doesn't scale"],
                ),
                Solution(
                    name="Kira Systems",
                    description="AI-powered contract analysis platform",
                    shortcomings=["fails on custom clauses", "3-month setup", "expensive"],
                    price="$50,000+/year",
                ),
            ],
            willingness_to_pay=Estimate(
                low=200, mid=500, high=1500,
                unit="USD/month per user",
                reasoning="Firms already paying $400/hr associate time; saving 20hrs/deal is worth thousands",
            ),
            persona=Persona(
                role="Senior paralegal",
                industry="Legal / Law firms",
                description=(
                    "Works at a 30-100 person firm handling 100+ vendor contracts per month. "
                    "Spends 2-3 days/week on extraction. Has tried existing tools but they fail "
                    "on the firm's custom clause library. No budget authority but influences partners."
                ),
                budget_authority=False,
                technical_sophistication="low",
            ),
            channels=[
                Channel(name="Hacker News", type="community", url="https://news.ycombinator.com"),
                Channel(name="LawFirm SE", type="community", url="https://law.stackexchange.com"),
                Channel(name="G2 Contract Management", type="review_site", url="https://www.g2.com/categories/contract-management"),
                Channel(name="ILTA (Intl Legal Tech Association)", type="event"),
            ],
            evidence_urls=[
                "https://news.ycombinator.com/item?id=xyz789",
                "https://news.ycombinator.com/item?id=qrs456",
                "https://www.g2.com/products/kira-systems/reviews",
            ],
            source_names=["hackernews", "g2"],
        ),
        PainPointAnalysis(
            theme="Custom clause handling gap",
            description=(
                "Existing contract analysis tools work for standard clauses but fail on "
                "firm-specific or industry-specific custom terms, forcing teams back to "
                "manual review — negating the tool's value."
            ),
            user_language=[
                "neither handles our custom indemnification clauses",
                "completely fails on our custom terms",
                "can't get accuracy above 70% on non-standard clauses",
                "went back to manual review",
            ],
            frequency=Score(value=0.75, reasoning="Mentioned in 2/3 sources"),
            intensity=Score(value=0.80, reasoning="Causes tool abandonment — high frustration"),
            current_solutions=[
                Solution(
                    name="Kira Systems",
                    description="AI contract analysis",
                    shortcomings=["poor custom clause accuracy", "expensive", "slow setup"],
                    price="$50,000+/year",
                ),
                Solution(
                    name="LawGeex",
                    description="AI contract review",
                    shortcomings=["doesn't handle custom indemnification clauses"],
                ),
            ],
            willingness_to_pay=Estimate(
                low=100, mid=300, high=800,
                unit="USD/month per user",
                reasoning="Already paying for tools that don't work; switching cost is low",
            ),
            persona=Persona(
                role="Legal operations manager",
                industry="Legal / Mid-size law firms",
                description=(
                    "Responsible for legal tech stack at a firm with 50-200 attorneys. "
                    "Has evaluated and deployed contract tools but frustrated by poor "
                    "custom clause performance. Has budget authority for tools under $1000/month."
                ),
                budget_authority=True,
                technical_sophistication="medium",
            ),
            channels=[
                Channel(name="Hacker News", type="community", url="https://news.ycombinator.com"),
                Channel(name="G2 Contract Management", type="review_site"),
                Channel(name="Capterra Legal Software", type="review_site"),
                Channel(name="ABA TECHSHOW", type="event"),
            ],
            evidence_urls=[
                "https://news.ycombinator.com/item?id=xyz789",
                "https://www.g2.com/products/kira-systems/reviews",
            ],
            source_names=["hackernews", "g2"],
        ),
    ])

    return [snippets, analysis]


# --- Tests ---


class TestMineToDiscover:
    """End-to-end: WorkflowMiner → select top candidate → DiscoveryEngine."""

    def _run_pipeline(self):
        """Run the full mine → discover pipeline, returning all artifacts."""
        conn = _make_conn()
        scraper = _make_scraper()

        # --- Mine ---
        hn_docs, se_docs = _miner_source_docs()
        miner_adapters = [
            _FakeMinerAdapter("hackernews", hn_docs),
            _FakeMinerAdapter("stackexchange", se_docs),
        ]

        with patch(
            "bte.modules.workflow_miner.pipeline.llm.extract",
            side_effect=_miner_llm_responses(),
        ):
            miner = WorkflowMiner(scraper, conn, PROFILE, adapters=miner_adapters)
            candidates = miner.run()

        # Select top candidate by composite score
        top = max(candidates, key=composite_score)

        # --- Discover ---
        hn_adapter, g2_adapter = _discovery_adapters()

        with patch(
            "bte.modules.customer_discovery.pipeline.llm.extract",
            side_effect=_discovery_llm_responses(),
        ):
            engine = DiscoveryEngine(scraper, conn, adapters=[hn_adapter, g2_adapter])
            pain_points = engine.run(top)

        scraper.close()
        return conn, candidates, top, pain_points

    def test_full_pipeline_mine_then_discover(self):
        conn, candidates, top, pain_points = self._run_pipeline()

        # Miner produced 2 candidates in DB
        stored_candidates = list_models(conn, "domain_candidates", DomainCandidate)
        # 2 original + status update overwrites the top one (still 2 unique IDs)
        candidate_ids = {c.id for c in stored_candidates}
        assert len(candidate_ids) == 2

        # Non-selected candidates still NEW
        others = [c for c in candidates if c.id != top.id]
        for c in others:
            assert c.status == DomainStatus.NEW

        # Discovery produced 2 pain points in DB
        stored_pps = list_models(conn, "pain_points", PainPoint)
        assert len(stored_pps) == 2

        # Pain points link back to the top candidate
        for pp in pain_points:
            assert pp.domain_candidate_id == top.id

        # Top candidate status updated to INVESTIGATING
        updated_top = next(c for c in stored_candidates if c.id == top.id)
        assert updated_top.status == DomainStatus.INVESTIGATING

        conn.close()

    def test_pain_point_quality_properties(self):
        conn, _, _, pain_points = self._run_pipeline()

        for pp in pain_points:
            # User language is non-empty and contains real phrases
            assert len(pp.user_language) >= 1
            for phrase in pp.user_language:
                assert len(phrase) > 5, f"User language too short: {phrase!r}"

            # Persona has role, industry, and description
            assert pp.persona.role
            assert pp.persona.industry
            assert len(pp.persona.description) > 20

            # At least one channel with a specific name
            assert len(pp.channels) >= 1
            for ch in pp.channels:
                assert ch.name
                assert ch.type

            # Evidence URLs present
            assert len(pp.evidence) >= 1
            for ev in pp.evidence:
                assert ev.url

            # Frequency and intensity are scored
            assert 0.0 < pp.frequency.value <= 1.0
            assert 0.0 < pp.intensity.value <= 1.0

        conn.close()

    def test_evidence_chain_integrity(self):
        conn, candidates, top, pain_points = self._run_pipeline()

        # Candidate evidence URLs are valid
        for c in candidates:
            assert len(c.evidence) >= 1
            for ev in c.evidence:
                parsed = urlparse(ev.url)
                assert parsed.scheme in ("http", "https"), f"Bad URL scheme: {ev.url}"
                assert parsed.netloc, f"No host in URL: {ev.url}"

            # At least some evidence quotes are non-empty
            non_empty_quotes = [ev.quote for ev in c.evidence if ev.quote]
            assert len(non_empty_quotes) >= 1

        # Pain point evidence URLs are valid
        for pp in pain_points:
            for ev in pp.evidence:
                parsed = urlparse(ev.url)
                assert parsed.scheme in ("http", "https"), f"Bad URL scheme: {ev.url}"
                assert parsed.netloc, f"No host in URL: {ev.url}"

        # domain_candidate_id linkage
        candidate_ids = {c.id for c in candidates}
        for pp in pain_points:
            assert pp.domain_candidate_id in candidate_ids

        conn.close()
