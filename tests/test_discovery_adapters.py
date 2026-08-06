"""Tests for customer discovery source adapters."""

from __future__ import annotations

import json
from unittest.mock import patch

import httpx

from bte.core.scraper import Scraper
from bte.core.sources import stackexchange
from bte.modules.customer_discovery.adapters import (
    DevToAdapter,
    DiscourseAdapter,
    HackerNewsAdapter,
    ReviewSiteAdapter,
    StackExchangeAdapter,
)
from bte.modules.customer_discovery.models import CommunityPost

# --- Fixtures ---

SAMPLE_DOMAIN_CANDIDATE_KWARGS = {
    "id": "dc-001",
    "industry": "photography",
    "role": "wedding photographer",
    "workflow": "photo culling and editing",
    "pain_intensity": {"value": 0.8, "reasoning": "high"},
    "market_size": {"low": 1000, "mid": 5000, "high": 10000, "unit": "USD", "reasoning": "est"},
    "capability_match": {"value": 0.7, "reasoning": "good"},
    "competition_density": {"value": 0.5, "reasoning": "moderate"},
    "evidence": [],
}


def _make_scraper(handler, **kwargs):
    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport)
    return Scraper(db_path=":memory:", _client=client, **kwargs)


SAMPLE_HN_RESPONSE = json.dumps({
    "hits": [
        {
            "title": "Ask HN: Best tools for photo culling?",
            "objectID": "33333",
            "points": 42,
            "story_text": "I spend 3 hours culling after every wedding shoot.",
        },
        {
            "title": "Photo editing workflow improvements",
            "objectID": "44444",
            "points": 28,
            "story_text": "",
        },
    ],
})

SAMPLE_SE_RESPONSE = json.dumps({
    "items": [
        {
            "title": "How to speed up photo culling?",
            "body": "<p>I shoot 2000+ photos per wedding and culling takes forever.</p>",
            "link": "https://photo.stackexchange.com/questions/12345",
            "score": 15,
            "tags": ["workflow", "culling", "lightroom"],
            "answers": [
                {"body": "<p>Try using star ratings for a first pass.</p>", "score": 8},
                {"body": "<p>Aftershoot AI can help automate this.</p>", "score": 5},
            ],
        }
    ],
    "has_more": False,
})

SAMPLE_DISCOURSE_RESPONSE = json.dumps({
    "topics": [
        {
            "id": 100,
            "title": "How to automate photo culling in Make?",
            "slug": "how-to-automate-photo-culling",
            "blurb": "Looking for a scenario to automatically cull wedding photos...",
            "category_id": 5,
        },
    ],
})

SAMPLE_DEVTO_RESPONSE = json.dumps({
    "result": [
        {
            "title": "Automating Photo Editing Workflows",
            "path": "/user/photo-editing-automation",
            "description": "How I cut my photo editing time by 80%",
            "tag_list": ["photography", "automation"],
            "positive_reactions_count": 35,
        },
    ]
})


# --- Review Sites ---


class TestReviewSiteAdapter:
    def test_make_queries_returns_review_urls(self):
        from bte.core.models import DomainCandidate

        candidate = DomainCandidate(**SAMPLE_DOMAIN_CANDIDATE_KWARGS)
        mock_response = (
            "https://www.g2.com/products/lightroom/reviews\n"
            "https://www.capterra.com/p/12345/lightroom/reviews/\n"
        )
        with patch("bte.modules.customer_discovery.adapters.llm.complete", return_value=mock_response):
            adapter = ReviewSiteAdapter()
            urls = adapter.make_queries(candidate)
            assert len(urls) == 2
            assert any("g2.com" in u for u in urls)
            assert any("capterra.com" in u for u in urls)

    def test_fetch_parses_html_reviews(self):
        review_html = "<html><body><p>This tool is terrible for batch editing.</p></body></html>"

        def handler(request):
            if "robots.txt" in str(request.url):
                return httpx.Response(404)
            return httpx.Response(200, text=review_html)

        scraper = _make_scraper(handler)
        adapter = ReviewSiteAdapter()
        posts = adapter.fetch(scraper, ["https://www.g2.com/products/lightroom/reviews"])
        assert len(posts) == 1
        assert "batch editing" in posts[0].content
        assert posts[0].source == "g2"
        scraper.close()

    def test_capterra_url_gets_capterra_source(self):
        def handler(request):
            if "robots.txt" in str(request.url):
                return httpx.Response(404)
            return httpx.Response(200, text="<html><body>Review text</body></html>")

        scraper = _make_scraper(handler)
        adapter = ReviewSiteAdapter()
        posts = adapter.fetch(scraper, ["https://www.capterra.com/p/12345/product/reviews/"])
        assert len(posts) == 1
        assert posts[0].source == "capterra"
        scraper.close()


# --- StackExchange ---


class TestStackExchangeAdapter:
    def test_make_queries_returns_api_urls(self):
        from bte.core.models import DomainCandidate

        candidate = DomainCandidate(**SAMPLE_DOMAIN_CANDIDATE_KWARGS)
        mock_response = "photo:photo culling workflow\nstackoverflow:image processing automation\n"
        with patch("bte.modules.customer_discovery.adapters.llm.complete", return_value=mock_response):
            adapter = StackExchangeAdapter()
            urls = adapter.make_queries(candidate)
            assert len(urls) == 2
            assert all("api.stackexchange.com" in u for u in urls)

    def test_fetch_parses_api_response(self):
        def handler(request):
            if "robots.txt" in str(request.url):
                return httpx.Response(404)
            return httpx.Response(200, text=SAMPLE_SE_RESPONSE)

        scraper = _make_scraper(handler)
        adapter = StackExchangeAdapter()
        posts = adapter.fetch(scraper, [
            "https://api.stackexchange.com/2.3/search/advanced?q=culling&site=photo"
        ])
        assert len(posts) == 1
        assert posts[0].source == "stackexchange"
        assert "culling" in posts[0].title.lower()
        scraper.close()

    def test_answers_included_in_content(self):
        def handler(request):
            if "robots.txt" in str(request.url):
                return httpx.Response(404)
            return httpx.Response(200, text=SAMPLE_SE_RESPONSE)

        scraper = _make_scraper(handler)
        adapter = StackExchangeAdapter()
        posts = adapter.fetch(scraper, [
            "https://api.stackexchange.com/2.3/search/advanced?q=culling&site=photo"
        ])
        assert "star ratings" in posts[0].content
        assert "Aftershoot" in posts[0].content
        scraper.close()


# --- Hacker News ---


class TestHackerNewsAdapter:
    def test_make_queries_returns_hn_urls(self):
        from bte.core.models import DomainCandidate

        candidate = DomainCandidate(**SAMPLE_DOMAIN_CANDIDATE_KWARGS)
        mock_response = "photo culling automation\nediting workflow pain\n"
        with patch("bte.modules.customer_discovery.adapters.llm.complete", return_value=mock_response):
            adapter = HackerNewsAdapter()
            urls = adapter.make_queries(candidate)
            assert len(urls) == 2
            assert all("hn.algolia.com" in u for u in urls)

    def test_fetch_parses_algolia_response(self):
        def handler(request):
            if "robots.txt" in str(request.url):
                return httpx.Response(404)
            return httpx.Response(200, text=SAMPLE_HN_RESPONSE)

        scraper = _make_scraper(handler)
        adapter = HackerNewsAdapter()
        posts = adapter.fetch(scraper, [
            "https://hn.algolia.com/api/v1/search?query=photo+culling"
        ])
        assert len(posts) == 2
        assert posts[0].source == "hackernews"
        assert "3 hours" in posts[0].content
        assert isinstance(posts[0], CommunityPost)
        scraper.close()

    def test_fetch_handles_failure(self):
        def handler(request):
            if "robots.txt" in str(request.url):
                return httpx.Response(404)
            return httpx.Response(404)

        scraper = _make_scraper(handler, max_retries=0)
        adapter = HackerNewsAdapter()
        posts = adapter.fetch(scraper, ["https://hn.algolia.com/api/v1/search?query=test"])
        assert posts == []
        scraper.close()


# --- Discourse ---


class TestDiscourseAdapter:
    def test_make_queries_returns_discourse_urls(self):
        from bte.core.models import DomainCandidate

        candidate = DomainCandidate(**SAMPLE_DOMAIN_CANDIDATE_KWARGS)
        mock_response = "photo culling automation\n"
        with patch("bte.modules.customer_discovery.adapters.llm.complete", return_value=mock_response):
            adapter = DiscourseAdapter()
            urls = adapter.make_queries(candidate)
            # 1 query * 2 default instances = 2 URLs
            assert len(urls) == 2
            assert any("community.make.com" in u for u in urls)
            assert any("community.n8n.io" in u for u in urls)

    def test_fetch_parses_discourse_response(self):
        def handler(request):
            if "robots.txt" in str(request.url):
                return httpx.Response(404)
            return httpx.Response(200, text=SAMPLE_DISCOURSE_RESPONSE)

        scraper = _make_scraper(handler)
        adapter = DiscourseAdapter()
        posts = adapter.fetch(scraper, [
            "https://community.make.com/search.json?q=photo+culling"
        ])
        assert len(posts) == 1
        assert posts[0].source == "discourse"
        assert "photo culling" in posts[0].title.lower()
        assert "community.make.com" in posts[0].url
        scraper.close()


# --- DEV.to ---


class TestDevToAdapter:
    def test_make_queries_returns_devto_urls(self):
        from bte.core.models import DomainCandidate

        candidate = DomainCandidate(**SAMPLE_DOMAIN_CANDIDATE_KWARGS)
        mock_response = "photo editing automation\n"
        with patch("bte.modules.customer_discovery.adapters.llm.complete", return_value=mock_response):
            adapter = DevToAdapter()
            urls = adapter.make_queries(candidate)
            assert len(urls) == 1
            assert "dev.to" in urls[0]

    def test_fetch_parses_devto_response(self):
        def handler(request):
            if "robots.txt" in str(request.url):
                return httpx.Response(404)
            return httpx.Response(200, text=SAMPLE_DEVTO_RESPONSE)

        scraper = _make_scraper(handler)
        adapter = DevToAdapter()
        posts = adapter.fetch(scraper, [
            "https://dev.to/search/feed_content?search_fields=photo+editing"
        ])
        assert len(posts) == 1
        assert posts[0].source == "devto"
        assert "Photo Editing" in posts[0].title
        assert isinstance(posts[0], CommunityPost)
        scraper.close()

    def test_fetch_handles_failure(self):
        def handler(request):
            if "robots.txt" in str(request.url):
                return httpx.Response(404)
            return httpx.Response(404)

        scraper = _make_scraper(handler, max_retries=0)
        adapter = DevToAdapter()
        posts = adapter.fetch(scraper, ["https://dev.to/search/feed_content?search_fields=test"])
        assert posts == []
        scraper.close()
