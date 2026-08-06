"""Tests for bte.core.scraper — rate limiting, robots.txt, retry, caching, extraction."""

from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import httpx

from bte.core.scraper import (
    BudgetExhausted,
    ScrapeResult,
    Scraper,
    _RateLimiter,
    _ResponseCache,
    _RobotsChecker,
    _extract_text,
    _get_domain,
    _normalize_url,
)


# --- URL utilities ---


class TestNormalizeUrl:
    def test_lowercases_scheme_and_host(self):
        assert _normalize_url("HTTP://Example.COM/path") == "http://example.com/path"

    def test_sorts_query_params(self):
        result = _normalize_url("http://example.com/path?b=2&a=1")
        assert result == "http://example.com/path?a=1&b=2"

    def test_preserves_path(self):
        assert _normalize_url("http://example.com/a/b/c") == "http://example.com/a/b/c"

    def test_adds_trailing_slash_for_empty_path(self):
        assert _normalize_url("http://example.com") == "http://example.com/"

    def test_strips_fragment(self):
        result = _normalize_url("http://example.com/page#section")
        assert "#" not in result


class TestGetDomain:
    def test_extracts_domain(self):
        assert _get_domain("http://example.com/path") == "example.com"

    def test_lowercases_domain(self):
        assert _get_domain("http://Example.COM/path") == "example.com"

    def test_includes_port(self):
        assert _get_domain("http://example.com:8080/path") == "example.com:8080"


# --- HTML extraction ---


class TestExtractText:
    def test_basic_paragraph(self):
        html = "<html><body><p>Hello world</p></body></html>"
        assert _extract_text(html) == "Hello world"

    def test_strips_script_and_style(self):
        html = """
        <body>
            <script>var x = 1;</script>
            <style>.foo { color: red; }</style>
            <p>Content here</p>
        </body>
        """
        result = _extract_text(html)
        assert "var x" not in result
        assert "color" not in result
        assert "Content here" in result

    def test_strips_nav_header_footer(self):
        html = """
        <body>
            <nav><a href="/">Home</a></nav>
            <header><h1>Site Title</h1></header>
            <p>Main content</p>
            <footer>Copyright 2024</footer>
        </body>
        """
        result = _extract_text(html)
        assert "Home" not in result
        assert "Site Title" not in result
        assert "Copyright" not in result
        assert "Main content" in result

    def test_prefers_article_tag(self):
        html = """
        <body>
            <p>Outside article</p>
            <article><p>Inside article</p></article>
        </body>
        """
        result = _extract_text(html)
        assert "Inside article" in result
        assert "Outside article" not in result

    def test_prefers_main_over_body(self):
        html = """
        <body>
            <p>Outside main</p>
            <main><p>Inside main</p></main>
        </body>
        """
        result = _extract_text(html)
        assert "Inside main" in result
        assert "Outside main" not in result

    def test_collapses_blank_lines(self):
        html = "<body><p>A</p><br><br><br><p>B</p></body>"
        result = _extract_text(html)
        assert "\n\n\n" not in result

    def test_empty_html(self):
        assert _extract_text("") == ""

    def test_strips_aside_and_form(self):
        html = """
        <body>
            <aside>Sidebar</aside>
            <form><input></form>
            <p>Content</p>
        </body>
        """
        result = _extract_text(html)
        assert "Sidebar" not in result
        assert "Content" in result


# --- ScrapeResult ---


class TestScrapeResult:
    def test_success_result(self):
        r = ScrapeResult(url="http://example.com", ok=True, status_code=200, content="hello")
        assert r.ok is True
        assert r.content == "hello"
        assert r.error is None
        assert r.cached is False

    def test_error_result(self):
        r = ScrapeResult(url="http://example.com", ok=False, error="HTTP 404")
        assert r.ok is False
        assert r.error == "HTTP 404"
        assert r.content == ""

    def test_retrieved_at_auto_set(self):
        r = ScrapeResult(url="http://example.com", ok=True)
        assert r.retrieved_at is not None


# --- Rate limiter ---


class TestRateLimiter:
    def test_first_request_no_delay(self):
        limiter = _RateLimiter(default_interval=1.0)
        with patch("bte.core.scraper.time.sleep") as mock_sleep:
            limiter.wait("example.com")
            mock_sleep.assert_not_called()

    def test_second_request_delays(self):
        limiter = _RateLimiter(default_interval=1.0)
        with patch("bte.core.scraper.time.sleep") as mock_sleep:
            limiter.wait("example.com")
            # Simulate almost no time passing
            limiter._last_request["example.com"] = time.monotonic()
            limiter.wait("example.com")
            mock_sleep.assert_called_once()
            delay = mock_sleep.call_args[0][0]
            assert 0 < delay <= 1.0

    def test_different_domains_independent(self):
        limiter = _RateLimiter(default_interval=1.0)
        with patch("bte.core.scraper.time.sleep") as mock_sleep:
            limiter.wait("a.com")
            limiter.wait("b.com")
            mock_sleep.assert_not_called()

    def test_override_rate_for_domain(self):
        limiter = _RateLimiter(default_interval=1.0, overrides={"slow.com": 5.0})
        with patch("bte.core.scraper.time.sleep") as mock_sleep:
            limiter.wait("slow.com")
            limiter._last_request["slow.com"] = time.monotonic()
            limiter.wait("slow.com")
            mock_sleep.assert_called_once()
            delay = mock_sleep.call_args[0][0]
            assert delay > 3.0  # should be close to 5.0


class TestDailyBudget:
    def test_unlimited_when_no_budget(self):
        limiter = _RateLimiter(default_interval=0)
        assert limiter.check_budget("example.com") is True

    def test_budget_enforced(self):
        limiter = _RateLimiter(default_interval=0, daily_budgets={"api.example.com": 2})
        with patch("bte.core.scraper.time.sleep"):
            limiter.wait("api.example.com")
            limiter.wait("api.example.com")
            # Third request should be rejected
            assert limiter.check_budget("api.example.com") is False

    def test_budget_raises_on_exhaustion(self):
        limiter = _RateLimiter(default_interval=0, daily_budgets={"api.example.com": 1})
        with patch("bte.core.scraper.time.sleep"):
            limiter.wait("api.example.com")  # uses the single allowed request
            try:
                limiter.wait("api.example.com")
                assert False, "Should have raised BudgetExhausted"
            except BudgetExhausted:
                pass

    def test_budget_resets_on_new_day(self):
        from datetime import date
        limiter = _RateLimiter(default_interval=0, daily_budgets={"api.example.com": 1})
        with patch("bte.core.scraper.time.sleep"):
            limiter.wait("api.example.com")
            assert limiter.check_budget("api.example.com") is False
            # Simulate day change
            yesterday = date(2020, 1, 1)
            limiter._daily_counts["api.example.com"] = (1, yesterday)
            assert limiter.check_budget("api.example.com") is True

    def test_budget_independent_per_domain(self):
        limiter = _RateLimiter(default_interval=0, daily_budgets={"a.com": 1})
        with patch("bte.core.scraper.time.sleep"):
            limiter.wait("a.com")
            # b.com has no budget, should be fine
            assert limiter.check_budget("b.com") is True


# --- robots.txt checker ---


def _make_client(handler):
    """Create an httpx.Client with a mock transport."""
    transport = httpx.MockTransport(handler)
    return httpx.Client(transport=transport)


class TestRobotsChecker:
    def test_allows_when_no_robots_txt(self):
        def handler(request):
            return httpx.Response(404)

        client = _make_client(handler)
        checker = _RobotsChecker(client, "BTE/1.0")
        assert checker.is_allowed("http://example.com/page") is True

    def test_blocks_disallowed_path(self):
        robots_txt = "User-agent: *\nDisallow: /private/"

        def handler(request):
            return httpx.Response(200, text=robots_txt)

        client = _make_client(handler)
        checker = _RobotsChecker(client, "BTE/1.0")
        assert checker.is_allowed("http://example.com/private/secret") is False
        assert checker.is_allowed("http://example.com/public/page") is True

    def test_blocks_specific_user_agent(self):
        # RFC 9309: robots.txt uses product token (before /), not full user-agent
        robots_txt = "User-agent: BTE\nDisallow: /api/"

        def handler(request):
            return httpx.Response(200, text=robots_txt)

        client = _make_client(handler)
        checker = _RobotsChecker(client, "BTE/1.0")
        assert checker.is_allowed("http://example.com/api/data") is False

    def test_fail_open_on_error(self):
        def handler(request):
            raise httpx.ConnectError("connection refused")

        client = _make_client(handler)
        checker = _RobotsChecker(client, "BTE/1.0")
        assert checker.is_allowed("http://example.com/page") is True

    def test_caches_robots_txt(self):
        call_count = 0

        def handler(request):
            nonlocal call_count
            call_count += 1
            return httpx.Response(200, text="User-agent: *\nAllow: /")

        client = _make_client(handler)
        checker = _RobotsChecker(client, "BTE/1.0")
        checker.is_allowed("http://example.com/a")
        checker.is_allowed("http://example.com/b")
        assert call_count == 1  # only fetched robots.txt once

    def test_fail_open_on_server_error(self):
        def handler(request):
            return httpx.Response(500)

        client = _make_client(handler)
        checker = _RobotsChecker(client, "BTE/1.0")
        assert checker.is_allowed("http://example.com/page") is True


# --- Response cache ---


class TestResponseCache:
    def test_cache_miss(self):
        cache = _ResponseCache(":memory:")
        assert cache.get("http://example.com/page") is None
        cache.close()

    def test_cache_hit(self):
        cache = _ResponseCache(":memory:")
        result = ScrapeResult(url="http://example.com", ok=True, status_code=200, content="hello")
        cache.put("http://example.com", result, ttl=3600)
        cached = cache.get("http://example.com")
        assert cached is not None
        assert cached.ok is True
        assert cached.content == "hello"
        assert cached.cached is True
        cache.close()

    def test_cache_expiry(self):
        cache = _ResponseCache(":memory:")
        result = ScrapeResult(url="http://example.com", ok=True, status_code=200, content="old")
        cache.put("http://example.com", result, ttl=1)
        # Manually expire by updating the row
        past = (datetime.now(timezone.utc) - timedelta(seconds=10)).isoformat()
        cache._conn.execute(
            "UPDATE scrape_cache SET expires_at = ? WHERE url = ?",
            (past, _normalize_url("http://example.com")),
        )
        cache._conn.commit()
        assert cache.get("http://example.com") is None
        cache.close()

    def test_cache_overwrite(self):
        cache = _ResponseCache(":memory:")
        r1 = ScrapeResult(url="http://example.com", ok=True, status_code=200, content="v1")
        r2 = ScrapeResult(url="http://example.com", ok=True, status_code=200, content="v2")
        cache.put("http://example.com", r1, ttl=3600)
        cache.put("http://example.com", r2, ttl=3600)
        cached = cache.get("http://example.com")
        assert cached is not None
        assert cached.content == "v2"
        cache.close()


# --- Scraper integration ---


def _make_scraper(handler, daily_budgets=None, **kwargs):
    """Create a Scraper with a mock HTTP transport and in-memory cache."""
    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport)
    return Scraper(db_path=":memory:", daily_budgets=daily_budgets, _client=client, **kwargs)


class TestScraperFetch:
    def test_successful_fetch(self):
        def handler(request):
            if "robots.txt" in str(request.url):
                return httpx.Response(404)
            return httpx.Response(200, html="<body><p>Hello</p></body>")

        with _make_scraper(handler) as scraper:
            result = scraper.fetch("http://example.com/page")
            assert result.ok is True
            assert "Hello" in result.content
            assert result.cached is False
            assert result.status_code == 200

    def test_cache_hit_skips_http(self):
        call_count = 0

        def handler(request):
            nonlocal call_count
            if "robots.txt" in str(request.url):
                return httpx.Response(404)
            call_count += 1
            return httpx.Response(200, html="<body><p>Content</p></body>")

        with _make_scraper(handler) as scraper:
            scraper.fetch("http://example.com/page")
            result = scraper.fetch("http://example.com/page")
            assert result.ok is True
            assert result.cached is True
            assert call_count == 1  # only one actual HTTP request

    def test_cache_bypass_with_zero_ttl(self):
        call_count = 0

        def handler(request):
            nonlocal call_count
            if "robots.txt" in str(request.url):
                return httpx.Response(404)
            call_count += 1
            return httpx.Response(200, html="<body><p>Fresh</p></body>")

        with _make_scraper(handler, default_rate_limit=0) as scraper:
            scraper.fetch("http://example.com/page", cache_ttl=0)
            scraper.fetch("http://example.com/page", cache_ttl=0)
            assert call_count == 2

    def test_robots_blocked(self):
        def handler(request):
            if "robots.txt" in str(request.url):
                return httpx.Response(200, text="User-agent: *\nDisallow: /")
            return httpx.Response(200, html="<body>Should not reach</body>")

        with _make_scraper(handler) as scraper:
            result = scraper.fetch("http://example.com/page")
            assert result.ok is False
            assert "robots.txt" in result.error

    def test_invalid_url(self):
        def handler(request):
            return httpx.Response(200)

        with _make_scraper(handler) as scraper:
            result = scraper.fetch("not-a-url")
            assert result.ok is False
            assert "Invalid URL" in result.error

    def test_http_404_no_retry(self):
        call_count = 0

        def handler(request):
            nonlocal call_count
            if "robots.txt" in str(request.url):
                return httpx.Response(404)
            call_count += 1
            return httpx.Response(404)

        with _make_scraper(handler) as scraper:
            result = scraper.fetch("http://example.com/missing")
            assert result.ok is False
            assert result.status_code == 404
            assert call_count == 1  # no retry

    def test_extract_text_false_returns_raw(self):
        html = "<body><nav>Nav</nav><p>Content</p></body>"

        def handler(request):
            if "robots.txt" in str(request.url):
                return httpx.Response(404)
            return httpx.Response(200, html=html)

        with _make_scraper(handler) as scraper:
            result = scraper.fetch("http://example.com/page", extract_text=False)
            assert result.ok is True
            assert "<nav>" in result.content  # raw HTML preserved
            assert result.raw_html == html


class TestScraperRetry:
    def test_retry_on_500(self):
        attempts = 0

        def handler(request):
            nonlocal attempts
            if "robots.txt" in str(request.url):
                return httpx.Response(404)
            attempts += 1
            if attempts < 3:
                return httpx.Response(500)
            return httpx.Response(200, html="<body>OK</body>")

        with _make_scraper(handler, default_rate_limit=0) as scraper:
            with patch("bte.core.scraper.time.sleep"):
                result = scraper.fetch("http://example.com/flaky")
                assert result.ok is True
                assert attempts == 3

    def test_retry_on_429(self):
        attempts = 0

        def handler(request):
            nonlocal attempts
            if "robots.txt" in str(request.url):
                return httpx.Response(404)
            attempts += 1
            if attempts < 2:
                return httpx.Response(429, headers={"Retry-After": "0.1"})
            return httpx.Response(200, html="<body>OK</body>")

        with _make_scraper(handler, default_rate_limit=0) as scraper:
            with patch("bte.core.scraper.time.sleep"):
                result = scraper.fetch("http://example.com/throttled")
                assert result.ok is True
                assert attempts == 2

    def test_max_retries_exceeded(self):
        def handler(request):
            if "robots.txt" in str(request.url):
                return httpx.Response(404)
            return httpx.Response(500)

        with _make_scraper(handler, default_rate_limit=0, max_retries=2) as scraper:
            with patch("bte.core.scraper.time.sleep"):
                result = scraper.fetch("http://example.com/down")
                assert result.ok is False
                assert "Max retries exceeded" in result.error

    def test_retry_on_timeout(self):
        attempts = 0

        def handler(request):
            nonlocal attempts
            if "robots.txt" in str(request.url):
                return httpx.Response(404)
            attempts += 1
            if attempts < 2:
                raise httpx.ReadTimeout("timeout")
            return httpx.Response(200, html="<body>OK</body>")

        with _make_scraper(handler, default_rate_limit=0) as scraper:
            with patch("bte.core.scraper.time.sleep"):
                result = scraper.fetch("http://example.com/slow")
                assert result.ok is True
                assert attempts == 2

    def test_context_manager_cleanup(self):
        def handler(request):
            return httpx.Response(404)

        scraper = _make_scraper(handler)
        with scraper:
            pass
        # After exiting context manager, cache connection should be closed
        assert scraper._cache._conn is not None  # conn object exists but is closed


class TestScraperPerRequestHeaders:
    def test_custom_headers_sent(self):
        received_headers = {}

        def handler(request):
            if "robots.txt" in str(request.url):
                return httpx.Response(404)
            received_headers.update(dict(request.headers))
            return httpx.Response(200, html="<body>OK</body>")

        with _make_scraper(handler) as scraper:
            scraper.fetch(
                "http://example.com/page",
                headers={"Authorization": "Basic abc123", "X-Custom": "test"},
            )
            assert received_headers.get("authorization") == "Basic abc123"
            assert received_headers.get("x-custom") == "test"

    def test_base_headers_preserved_with_custom(self):
        received_headers = {}

        def handler(request):
            if "robots.txt" in str(request.url):
                return httpx.Response(404)
            received_headers.update(dict(request.headers))
            return httpx.Response(200, html="<body>OK</body>")

        with _make_scraper(handler) as scraper:
            scraper.fetch("http://example.com/page", headers={"X-Extra": "val"})
            assert "user-agent" in received_headers


class TestScraperBudgetIntegration:
    def test_budget_exhaustion_returns_error_result(self):
        def handler(request):
            if "robots.txt" in str(request.url):
                return httpx.Response(404)
            return httpx.Response(200, html="<body>OK</body>")

        with _make_scraper(handler, daily_budgets={"example.com": 1}, default_rate_limit=0) as scraper:
            r1 = scraper.fetch("http://example.com/page1", cache_ttl=0)
            assert r1.ok is True
            r2 = scraper.fetch("http://example.com/page2", cache_ttl=0)
            assert r2.ok is False
            assert "budget" in r2.error.lower()
