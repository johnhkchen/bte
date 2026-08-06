"""Tests for bte.core.sources — one test class per source, inline JSON fixtures."""

from __future__ import annotations

from bte.core.sources import devto, discourse, hackernews, onet, stackexchange


# --- Hacker News ---


SAMPLE_ALGOLIA_RESPONSE = {
    "hits": [
        {
            "title": "Ask HN: What manual workflow do you wish was automated?",
            "objectID": "12345",
            "points": 150,
            "story_text": "I spend hours every week on invoice processing manually.",
        },
        {
            "title": "Show HN: I automated my report generation",
            "objectID": "67890",
            "points": 85,
            "story_text": "",
        },
        {
            "title": "",  # should be skipped — no title
            "objectID": "99999",
            "points": 0,
            "story_text": "orphan",
        },
    ],
    "nbHits": 3,
}


class TestHackerNews:
    def test_build_search_url(self):
        url = hackernews.build_search_url("manual workflow", tags="ask_hn")
        assert "hn.algolia.com/api/v1/search" in url
        assert "manual+workflow" in url
        assert "tags=ask_hn" in url

    def test_build_search_url_defaults(self):
        url = hackernews.build_search_url("test")
        assert "tags=story" in url
        assert "hitsPerPage=20" in url

    def test_parse_algolia_response(self):
        results = hackernews.parse_algolia_response(SAMPLE_ALGOLIA_RESPONSE)
        assert len(results) == 2  # empty-title hit skipped
        assert results[0]["title"] == "Ask HN: What manual workflow do you wish was automated?"
        assert results[0]["points"] == 150
        assert "invoice processing" in results[0]["story_text"]
        assert "12345" in results[0]["url"]

    def test_parse_empty_response(self):
        assert hackernews.parse_algolia_response({}) == []
        assert hackernews.parse_algolia_response({"hits": []}) == []


# --- StackExchange ---


SAMPLE_SE_RESPONSE = {
    "items": [
        {
            "title": "How to automate report &amp; generation?",
            "body": "<p>I generate 50 reports a week manually.</p>",
            "link": "https://stackoverflow.com/questions/11111",
            "score": 25,
            "tags": ["automation", "reporting"],
            "answers": [
                {"body": "<p>Use a template engine.</p>", "score": 10},
                {"body": "<p>Try pandas + jinja2.</p>", "score": 5},
            ],
        }
    ],
    "has_more": False,
}


class TestStackExchange:
    def test_build_search_url_basic(self):
        url = stackexchange.build_search_url("manual report", "stackoverflow")
        assert "api.stackexchange.com" in url
        assert "q=manual+report" in url
        assert "site=stackoverflow" in url

    def test_build_search_url_with_key(self):
        url = stackexchange.build_search_url("test", "photo", api_key="abc123")
        assert "key=abc123" in url

    def test_parse_response(self):
        results = stackexchange.parse_response(SAMPLE_SE_RESPONSE)
        assert len(results) == 1
        # HTML entity should be unescaped
        assert "&" in results[0]["title"]
        assert "&amp;" not in results[0]["title"]
        assert results[0]["score"] == 25
        # Body + 2 answers merged
        assert "50 reports" in results[0]["content"]
        assert "template engine" in results[0]["content"]
        assert "pandas" in results[0]["content"]

    def test_parse_empty_response(self):
        assert stackexchange.parse_response({}) == []
        assert stackexchange.parse_response({"items": []}) == []


# --- DEV.to ---


SAMPLE_DEVTO_ARTICLES = [
    {
        "title": "Automating Tedious Data Entry",
        "url": "https://dev.to/user/automating-data-entry",
        "description": "How I eliminated 10 hours of weekly manual work",
        "tag_list": ["automation", "python", "productivity"],
        "public_reactions_count": 42,
    },
    {
        "title": "Why Manual Testing Still Sucks",
        "url": "https://dev.to/user/manual-testing",
        "description": "The pain of manual QA in 2024",
        "tag_list": "testing, qa, automation",  # string format
        "public_reactions_count": 18,
    },
    {
        "title": "",  # should be skipped
        "url": "https://dev.to/user/empty",
        "description": "no title",
    },
]

SAMPLE_DEVTO_SEARCH = {
    "result": [
        {
            "title": "Search Result Article",
            "path": "/user/search-result",
            "description": "Found via search",
            "tag_list": ["search"],
            "positive_reactions_count": 5,
        }
    ]
}


class TestDevTo:
    def test_build_search_url_with_tag(self):
        url = devto.build_search_url(tag="python")
        assert "dev.to/api/articles" in url
        assert "tag=python" in url

    def test_build_search_url_with_query(self):
        url = devto.build_search_url(query="manual workflow")
        assert "dev.to/search/feed_content" in url
        assert "manual+workflow" in url

    def test_parse_articles_list(self):
        results = devto.parse_articles_response(SAMPLE_DEVTO_ARTICLES)
        assert len(results) == 2  # empty-title skipped
        assert results[0]["title"] == "Automating Tedious Data Entry"
        assert results[0]["reactions"] == 42
        assert "automation" in results[0]["tags"]

    def test_parse_string_tags(self):
        results = devto.parse_articles_response(SAMPLE_DEVTO_ARTICLES)
        assert "testing" in results[1]["tags"]
        assert "qa" in results[1]["tags"]

    def test_parse_search_response(self):
        results = devto.parse_articles_response(SAMPLE_DEVTO_SEARCH)
        assert len(results) == 1
        assert results[0]["url"] == "https://dev.to/user/search-result"
        assert results[0]["reactions"] == 5

    def test_parse_empty_response(self):
        assert devto.parse_articles_response([]) == []
        assert devto.parse_articles_response({"result": []}) == []


# --- Discourse ---


SAMPLE_DISCOURSE_SEARCH = {
    "topics": [
        {
            "id": 100,
            "title": "How to automate invoice processing in Make?",
            "slug": "how-to-automate-invoice-processing",
            "blurb": "I'm trying to set up a scenario that processes invoices...",
            "category_id": 5,
        },
        {
            "id": 200,
            "title": "n8n workflow for data extraction",
            "slug": "n8n-workflow-for-data-extraction",
            "excerpt": "Looking for help extracting data from PDFs...",
            "category_id": 3,
        },
        {
            "title": "",  # should be skipped
            "id": 999,
            "slug": "empty",
        },
    ],
}


class TestDiscourse:
    def test_build_search_url(self):
        url = discourse.build_search_url("https://community.make.com", "invoice automation")
        assert url == "https://community.make.com/search.json?q=invoice+automation"

    def test_build_search_url_strips_trailing_slash(self):
        url = discourse.build_search_url("https://community.n8n.io/", "test")
        assert url.startswith("https://community.n8n.io/search.json")

    def test_build_topic_url(self):
        url = discourse.build_topic_url("https://community.make.com", 42)
        assert url == "https://community.make.com/t/42.json"

    def test_parse_search_response(self):
        results = discourse.parse_search_response(
            SAMPLE_DISCOURSE_SEARCH, "https://community.make.com"
        )
        assert len(results) == 2  # empty-title skipped
        assert results[0]["title"] == "How to automate invoice processing in Make?"
        assert "community.make.com/t/how-to-automate-invoice-processing/100" in results[0]["url"]
        # Second result uses excerpt as blurb fallback
        assert "extracting data" in results[1]["blurb"]

    def test_parse_empty_response(self):
        assert discourse.parse_search_response({}, "https://example.com") == []
        assert discourse.parse_search_response({"topics": []}, "https://example.com") == []


# --- O*NET ---


SAMPLE_ONET_SEARCH = {
    "occupation": [
        {
            "code": "43-9021.00",
            "title": "Data Entry Keyers",
            "tags": {"short_description": "Type data into computers from source documents."},
        },
        {
            "code": "23-2011.00",
            "title": "Paralegals and Legal Assistants",
            "tags": {"short_description": "Assist lawyers by investigating facts."},
        },
        {
            "code": "",  # should be skipped
            "title": "Empty Code",
        },
    ],
}

SAMPLE_ONET_TASKS = {
    "task": [
        {
            "name": "Read source documents and enter data into computer",
            "score": {"value": 85},
            "relevance": 90,
        },
        {
            "name": "Verify accuracy of data entered",
            "score": {"value": 75},
            "relevance": 80,
        },
    ],
}


class TestONet:
    def test_build_keyword_search_url(self):
        url = onet.build_keyword_search_url("data entry")
        assert "services.onetcenter.org" in url
        assert "data+entry" in url

    def test_build_tasks_url(self):
        url = onet.build_tasks_url("43-9021.00")
        assert "43-9021.00" in url
        assert "tasks" in url

    def test_auth_header(self):
        header = onet.auth_header("my_key")
        assert "Authorization" in header
        assert header["Authorization"].startswith("Basic ")

    def test_parse_keyword_search(self):
        results = onet.parse_keyword_search(SAMPLE_ONET_SEARCH)
        assert len(results) == 2  # empty-code skipped
        assert results[0]["soc_code"] == "43-9021.00"
        assert results[0]["title"] == "Data Entry Keyers"
        assert "Type data" in results[0]["description"]

    def test_parse_tasks(self):
        tasks = onet.parse_tasks(SAMPLE_ONET_TASKS)
        assert len(tasks) == 2
        assert "Read source documents" in tasks[0]["description"]
        assert tasks[0]["importance"] == 85
        assert tasks[0]["relevance"] == 90

    def test_parse_empty_responses(self):
        assert onet.parse_keyword_search({}) == []
        assert onet.parse_tasks({}) == []
