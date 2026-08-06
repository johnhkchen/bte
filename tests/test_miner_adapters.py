"""Tests for workflow miner source adapters."""

from __future__ import annotations

import json
from unittest.mock import patch

import httpx

from bte.core.config import Capability, OperatorProfile
from bte.core.scraper import Scraper
from bte.modules.workflow_miner.adapters import (
    DevToMinerAdapter,
    HackerNewsMinerAdapter,
    ONetMinerAdapter,
    StackExchangeMinerAdapter,
)
from bte.modules.workflow_miner.models import SourceDocument

# --- Fixtures ---

SAMPLE_PROFILE = OperatorProfile(
    name="TestOp",
    capabilities=[
        Capability(category="software", subcategories=["web apps"], proficiency="expert"),
    ],
    tools=["Python"],
    delivery_speed="days",
)


def _make_scraper(handler, **kwargs):
    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport)
    return Scraper(db_path=":memory:", _client=client, **kwargs)


SAMPLE_HN_RESPONSE = json.dumps({
    "hits": [
        {
            "title": "Ask HN: What manual workflow do you wish was automated?",
            "objectID": "12345",
            "points": 150,
            "story_text": "I spend hours on invoice processing manually.",
        },
        {
            "title": "Tedious data entry problems",
            "objectID": "67890",
            "points": 85,
            "story_text": "We still do everything in spreadsheets.",
        },
    ],
    "nbHits": 2,
})

SAMPLE_SE_RESPONSE = json.dumps({
    "items": [
        {
            "title": "How to automate report generation?",
            "body": "<p>I generate 50 reports a week manually.</p>",
            "link": "https://stackoverflow.com/questions/11111",
            "score": 25,
            "tags": ["automation", "reporting"],
            "answers": [
                {"body": "<p>Use a template engine.</p>", "score": 10},
            ],
        }
    ],
    "has_more": False,
})

SAMPLE_DEVTO_RESPONSE = json.dumps({
    "result": [
        {
            "title": "Automating Tedious Data Entry",
            "path": "/user/automating-data-entry",
            "description": "How I eliminated 10 hours of weekly manual work",
            "tag_list": ["automation", "python"],
            "positive_reactions_count": 42,
        },
    ]
})

SAMPLE_ONET_SEARCH = json.dumps({
    "occupation": [
        {
            "code": "43-9021.00",
            "title": "Data Entry Keyers",
            "tags": {"short_description": "Type data into computers."},
        },
    ],
})

SAMPLE_ONET_TASKS = json.dumps({
    "task": [
        {
            "name": "Read source documents and enter data into computer",
            "score": {"value": 85},
            "relevance": 90,
        },
    ],
})


# --- Hacker News ---


class TestHackerNewsMinerAdapter:
    def test_make_queries_returns_hn_urls(self):
        mock_response = "manual data entry workflows\nautomation pain points\n"
        with patch("bte.modules.workflow_miner.adapters.llm.complete", return_value=mock_response):
            adapter = HackerNewsMinerAdapter()
            urls = adapter.make_queries(SAMPLE_PROFILE)
            assert len(urls) == 2
            assert all("hn.algolia.com" in u for u in urls)

    def test_fetch_parses_algolia_json(self):
        def handler(request):
            if "robots.txt" in str(request.url):
                return httpx.Response(404)
            return httpx.Response(200, text=SAMPLE_HN_RESPONSE)

        scraper = _make_scraper(handler)
        adapter = HackerNewsMinerAdapter()
        docs = adapter.fetch(scraper, [
            "https://hn.algolia.com/api/v1/search?query=manual+workflow&tags=story"
        ])
        assert len(docs) == 2
        assert docs[0].source == "hackernews"
        assert "invoice processing" in docs[0].content
        assert isinstance(docs[0], SourceDocument)
        scraper.close()

    def test_fetch_handles_failure(self):
        def handler(request):
            if "robots.txt" in str(request.url):
                return httpx.Response(404)
            return httpx.Response(404)

        scraper = _make_scraper(handler, max_retries=0)
        adapter = HackerNewsMinerAdapter()
        docs = adapter.fetch(scraper, ["https://hn.algolia.com/api/v1/search?query=test"])
        assert docs == []
        scraper.close()

    def test_fetch_handles_invalid_json(self):
        def handler(request):
            if "robots.txt" in str(request.url):
                return httpx.Response(404)
            return httpx.Response(200, text="not json")

        scraper = _make_scraper(handler)
        adapter = HackerNewsMinerAdapter()
        docs = adapter.fetch(scraper, ["https://hn.algolia.com/api/v1/search?query=test"])
        assert docs == []
        scraper.close()


# --- StackExchange ---


class TestStackExchangeMinerAdapter:
    def test_make_queries_returns_se_urls(self):
        mock_response = "stackoverflow:manual report generation\nsuperuser:automate data entry\n"
        with patch("bte.modules.workflow_miner.adapters.llm.complete", return_value=mock_response):
            adapter = StackExchangeMinerAdapter()
            urls = adapter.make_queries(SAMPLE_PROFILE)
            assert len(urls) == 2
            assert all("api.stackexchange.com" in u for u in urls)

    def test_fetch_parses_api_response(self):
        def handler(request):
            if "robots.txt" in str(request.url):
                return httpx.Response(404)
            return httpx.Response(200, text=SAMPLE_SE_RESPONSE)

        scraper = _make_scraper(handler)
        adapter = StackExchangeMinerAdapter()
        docs = adapter.fetch(scraper, [
            "https://api.stackexchange.com/2.3/search/advanced?q=test&site=stackoverflow"
        ])
        assert len(docs) == 1
        assert docs[0].source == "stackexchange"
        assert "50 reports" in docs[0].content
        scraper.close()

    def test_fetch_handles_failure(self):
        def handler(request):
            if "robots.txt" in str(request.url):
                return httpx.Response(404)
            return httpx.Response(404)

        scraper = _make_scraper(handler, max_retries=0)
        adapter = StackExchangeMinerAdapter()
        docs = adapter.fetch(scraper, [
            "https://api.stackexchange.com/2.3/search/advanced?q=test&site=stackoverflow"
        ])
        assert docs == []
        scraper.close()


# --- O*NET ---


class TestONetMinerAdapter:
    def test_make_queries_skips_without_api_key(self):
        with patch("bte.modules.workflow_miner.adapters.get_api_key", return_value=None):
            adapter = ONetMinerAdapter()
            urls = adapter.make_queries(SAMPLE_PROFILE)
            assert urls == []

    def test_make_queries_with_api_key(self):
        mock_response = "data entry\ndocument review\n"
        with patch("bte.modules.workflow_miner.adapters.get_api_key", return_value="test_key"):
            with patch("bte.modules.workflow_miner.adapters.llm.complete", return_value=mock_response):
                adapter = ONetMinerAdapter()
                urls = adapter.make_queries(SAMPLE_PROFILE)
                assert len(urls) == 2
                assert all("services.onetcenter.org" in u for u in urls)

    def test_fetch_returns_empty_without_api_key(self):
        with patch("bte.modules.workflow_miner.adapters.get_api_key", return_value=None):
            adapter = ONetMinerAdapter()
            docs = adapter.fetch(None, ["https://services.onetcenter.org/ws/online/search?keyword=test"])
            assert docs == []

    def test_fetch_parses_occupation_and_tasks(self):
        call_count = 0

        def handler(request):
            nonlocal call_count
            if "robots.txt" in str(request.url):
                return httpx.Response(404)
            call_count += 1
            url = str(request.url)
            if "search" in url:
                return httpx.Response(200, text=SAMPLE_ONET_SEARCH)
            if "tasks" in url:
                return httpx.Response(200, text=SAMPLE_ONET_TASKS)
            return httpx.Response(404)

        scraper = _make_scraper(handler)
        with patch("bte.modules.workflow_miner.adapters.get_api_key", return_value="test_key"):
            adapter = ONetMinerAdapter()
            docs = adapter.fetch(scraper, [
                "https://services.onetcenter.org/ws/online/search?keyword=data+entry"
            ])
        assert len(docs) == 1
        assert docs[0].source == "onet"
        assert "Data Entry Keyers" in docs[0].title
        assert "Read source documents" in docs[0].content
        scraper.close()


# --- DEV.to ---


class TestDevToMinerAdapter:
    def test_make_queries_returns_devto_urls(self):
        mock_response = "manual workflow automation\ndata entry bottleneck\n"
        with patch("bte.modules.workflow_miner.adapters.llm.complete", return_value=mock_response):
            adapter = DevToMinerAdapter()
            urls = adapter.make_queries(SAMPLE_PROFILE)
            assert len(urls) == 2
            assert all("dev.to" in u for u in urls)

    def test_fetch_parses_search_response(self):
        def handler(request):
            if "robots.txt" in str(request.url):
                return httpx.Response(404)
            return httpx.Response(200, text=SAMPLE_DEVTO_RESPONSE)

        scraper = _make_scraper(handler)
        adapter = DevToMinerAdapter()
        docs = adapter.fetch(scraper, [
            "https://dev.to/search/feed_content?per_page=25&search_fields=test&class_name=Article"
        ])
        assert len(docs) == 1
        assert docs[0].source == "devto"
        assert "Automating" in docs[0].title
        assert isinstance(docs[0], SourceDocument)
        scraper.close()

    def test_fetch_handles_failure(self):
        def handler(request):
            if "robots.txt" in str(request.url):
                return httpx.Response(404)
            return httpx.Response(404)

        scraper = _make_scraper(handler, max_retries=0)
        adapter = DevToMinerAdapter()
        docs = adapter.fetch(scraper, ["https://dev.to/search/feed_content?search_fields=test"])
        assert docs == []
        scraper.close()
