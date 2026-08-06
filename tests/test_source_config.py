"""Tests for bte.core.source_config — YAML loading, defaults, rate-limit builder."""

from __future__ import annotations

import os
from pathlib import Path
from textwrap import dedent
from unittest.mock import patch

from bte.core.source_config import (
    DiscourseInstance,
    RatePolicy,
    SourcesConfig,
    build_rate_limits,
    get_api_key,
    load_sources_config,
)


class TestSourcesConfigDefaults:
    def test_default_hackernews_policy(self):
        config = SourcesConfig()
        assert config.hackernews.requests_per_second == 0.5
        assert config.hackernews.daily_budget == 0

    def test_default_stackexchange_policy(self):
        config = SourcesConfig()
        assert config.stackexchange.requests_per_second == 5.0
        assert config.stackexchange.daily_budget == 300
        assert config.stackexchange.api_key_env == "STACKEXCHANGE_API_KEY"

    def test_default_onet_policy(self):
        config = SourcesConfig()
        assert config.onet.api_key_env == "ONET_API_KEY"

    def test_default_discourse_instances(self):
        config = SourcesConfig()
        assert len(config.discourse_instances) == 2
        names = {i.name for i in config.discourse_instances}
        assert "make" in names
        assert "n8n" in names


class TestLoadSourcesConfig:
    def test_returns_defaults_when_no_file(self, tmp_path: Path):
        config = load_sources_config(tmp_path / "nonexistent.yaml")
        assert config == SourcesConfig()

    def test_loads_yaml_overrides(self, tmp_path: Path):
        yaml_content = dedent("""\
            hackernews:
              requests_per_second: 1.0
              daily_budget: 100
            stackexchange:
              daily_budget: 500
        """)
        config_path = tmp_path / "sources.yaml"
        config_path.write_text(yaml_content)
        config = load_sources_config(config_path)
        assert config.hackernews.requests_per_second == 1.0
        assert config.hackernews.daily_budget == 100
        assert config.stackexchange.daily_budget == 500
        # Unmodified fields keep defaults
        assert config.devto.requests_per_second == 3.0

    def test_handles_empty_yaml(self, tmp_path: Path):
        config_path = tmp_path / "sources.yaml"
        config_path.write_text("")
        config = load_sources_config(config_path)
        assert config == SourcesConfig()


class TestBuildRateLimits:
    def test_produces_domain_intervals(self):
        config = SourcesConfig()
        rate_limits, daily_budgets = build_rate_limits(config)
        # HN: 0.5 req/s -> 2.0s interval
        assert rate_limits["hn.algolia.com"] == 2.0
        # SE: 5 req/s -> 0.2s interval
        assert abs(rate_limits["api.stackexchange.com"] - 0.2) < 0.001
        # DEV.to: 3 req/s -> ~0.333s interval
        assert abs(rate_limits["dev.to"] - 1.0 / 3.0) < 0.001

    def test_produces_daily_budgets(self):
        config = SourcesConfig()
        _, daily_budgets = build_rate_limits(config)
        assert daily_budgets["api.stackexchange.com"] == 300
        # HN has no daily budget (0 = unlimited), so not in dict
        assert "hn.algolia.com" not in daily_budgets

    def test_includes_discourse_instances(self):
        config = SourcesConfig()
        rate_limits, _ = build_rate_limits(config)
        assert "community.make.com" in rate_limits
        assert "community.n8n.io" in rate_limits


class TestGetApiKey:
    def test_returns_env_var(self):
        policy = RatePolicy(api_key_env="TEST_API_KEY")
        with patch.dict(os.environ, {"TEST_API_KEY": "secret123"}):
            assert get_api_key(policy) == "secret123"

    def test_returns_none_when_not_set(self):
        policy = RatePolicy(api_key_env="NONEXISTENT_KEY_12345")
        assert get_api_key(policy) is None

    def test_returns_none_when_no_env_var_name(self):
        policy = RatePolicy()
        assert get_api_key(policy) is None
