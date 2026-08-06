"""Source configuration and rate-limit policy for BTE data sources.

Loads per-source rate limits, daily budgets, required headers, and API key
env vars from ``~/.bte/sources.yaml``, falling back to sensible defaults
that respect each site's published usage policies.
"""

from __future__ import annotations

import os
from pathlib import Path
import yaml
from pydantic import BaseModel

_DEFAULT_CONFIG_PATH = Path.home() / ".bte" / "sources.yaml"


class RatePolicy(BaseModel):
    """Rate-limit policy for a single source."""

    requests_per_second: float = 1.0
    daily_budget: int = 0  # 0 = unlimited
    required_headers: dict[str, str] = {}
    api_key_env: str | None = None


class DiscourseInstance(BaseModel):
    """A public Discourse forum to scrape."""

    name: str
    base_url: str


class SourcesConfig(BaseModel):
    """Top-level configuration for all BTE data sources."""

    hackernews: RatePolicy = RatePolicy(requests_per_second=0.5, daily_budget=0)
    stackexchange: RatePolicy = RatePolicy(
        requests_per_second=5.0,
        daily_budget=300,
        api_key_env="STACKEXCHANGE_API_KEY",
    )
    onet: RatePolicy = RatePolicy(
        requests_per_second=1.0,
        daily_budget=0,
        api_key_env="ONET_API_KEY",
    )
    devto: RatePolicy = RatePolicy(requests_per_second=3.0, daily_budget=0)
    discourse: RatePolicy = RatePolicy(requests_per_second=3.0, daily_budget=0)

    discourse_instances: list[DiscourseInstance] = [
        DiscourseInstance(name="make", base_url="https://community.make.com"),
        DiscourseInstance(name="n8n", base_url="https://community.n8n.io"),
    ]


def load_sources_config(path: Path | None = None) -> SourcesConfig:
    """Load sources config from YAML file, falling back to defaults.

    The YAML file is optional; missing keys use the defaults defined in
    ``SourcesConfig``.
    """
    config_path = path or _DEFAULT_CONFIG_PATH
    if not config_path.exists():
        return SourcesConfig()

    raw = yaml.safe_load(config_path.read_text()) or {}
    return SourcesConfig(**raw)


def build_rate_limits(
    config: SourcesConfig,
) -> tuple[dict[str, float], dict[str, int]]:
    """Convert a SourcesConfig into domain→interval and domain→budget dicts.

    Returns:
        (rate_limits, daily_budgets) — ready to pass into ``Scraper.__init__``.
    """
    _DOMAIN_MAP: dict[str, RatePolicy] = {
        "hn.algolia.com": config.hackernews,
        "api.stackexchange.com": config.stackexchange,
        "services.onetcenter.org": config.onet,
        "dev.to": config.devto,
    }
    for inst in config.discourse_instances:
        domain = inst.base_url.rstrip("/").split("//", 1)[-1]
        _DOMAIN_MAP[domain] = config.discourse

    rate_limits: dict[str, float] = {}
    daily_budgets: dict[str, int] = {}

    for domain, policy in _DOMAIN_MAP.items():
        if policy.requests_per_second > 0:
            rate_limits[domain] = 1.0 / policy.requests_per_second
        if policy.daily_budget > 0:
            daily_budgets[domain] = policy.daily_budget

    return rate_limits, daily_budgets


def get_api_key(policy: RatePolicy) -> str | None:
    """Resolve an API key from the environment, or return None."""
    if policy.api_key_env:
        return os.environ.get(policy.api_key_env)
    return None
