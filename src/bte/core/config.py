"""BTE configuration management.

Loads operator profile and system config from ~/.bte/config.json.
"""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, Field, model_validator

BTE_HOME = Path.home() / ".bte"
CONFIG_PATH = BTE_HOME / "config.json"

CAPABILITY_CATEGORIES = [
    "software",
    "content",
    "design",
    "data_analysis",
    "video",
    "audio",
    "consulting",
    "physical_goods",
    "other",
]

PROFICIENCY_LEVELS = ["beginner", "intermediate", "advanced", "expert"]

DELIVERY_SPEEDS = ["hours", "days", "weeks", "months"]

QUALITY_TIERS = ["mvp", "professional", "premium"]


class Capability(BaseModel):
    """A single capability the operator can deliver."""

    category: str
    subcategories: list[str] = Field(default_factory=list)
    proficiency: str = "intermediate"


class OperatorProfile(BaseModel):
    """What the operator can produce — anchors all domain candidate scoring."""

    name: str = ""
    capabilities: list[Capability] = Field(default_factory=list)
    tools: list[str] = Field(default_factory=list)
    delivery_speed: str = "days"
    cost_structure: str = ""
    quality_tier: str = "professional"
    domain_experience: list[str] = Field(default_factory=list)
    strengths: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def migrate_capabilities(cls, data: dict) -> dict:
        """Migrate old list[str] capabilities to list[Capability]."""
        if isinstance(data, dict) and "capabilities" in data:
            caps = data["capabilities"]
            if caps and isinstance(caps[0], str):
                data["capabilities"] = [
                    {"category": "other", "subcategories": [c]} for c in caps
                ]
        return data


class BTEConfig(BaseModel):
    """Top-level BTE configuration."""

    operator: OperatorProfile = Field(default_factory=OperatorProfile)
    db_path: str = str(BTE_HOME / "bte.db")
    default_model: str = "claude-sonnet-4-5-20250929"
    max_concurrent_experiments: int = 5


def load_config() -> BTEConfig:
    """Load config from disk, or return defaults."""
    if CONFIG_PATH.exists():
        data = json.loads(CONFIG_PATH.read_text())
        return BTEConfig.model_validate(data)
    return BTEConfig()


def save_config(config: BTEConfig) -> None:
    """Persist config to disk."""
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(config.model_dump_json(indent=2))
