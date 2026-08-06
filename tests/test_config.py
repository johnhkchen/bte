"""Tests for bte.core.config — OperatorProfile, Capability, config persistence, and profile CLI."""

from __future__ import annotations

import json

from click.testing import CliRunner

from bte.core.config import (
    BTEConfig,
    Capability,
    OperatorProfile,
    load_config,
    save_config,
)
from bte.cli.main import cli


# --- Capability model ---


class TestCapability:
    def test_defaults(self):
        cap = Capability(category="software")
        assert cap.category == "software"
        assert cap.subcategories == []
        assert cap.proficiency == "intermediate"

    def test_custom_values(self):
        cap = Capability(
            category="content",
            subcategories=["blog posts", "documentation"],
            proficiency="expert",
        )
        assert cap.category == "content"
        assert cap.subcategories == ["blog posts", "documentation"]
        assert cap.proficiency == "expert"

    def test_json_roundtrip(self):
        cap = Capability(
            category="design",
            subcategories=["UI", "logos"],
            proficiency="advanced",
        )
        data = json.loads(cap.model_dump_json())
        restored = Capability.model_validate(data)
        assert restored == cap


# --- OperatorProfile model ---


class TestOperatorProfile:
    def test_defaults(self):
        op = OperatorProfile()
        assert op.name == ""
        assert op.capabilities == []
        assert op.tools == []
        assert op.delivery_speed == "days"
        assert op.cost_structure == ""
        assert op.quality_tier == "professional"
        assert op.domain_experience == []
        assert op.strengths == []
        assert op.constraints == []

    def test_full_profile_roundtrip(self):
        op = OperatorProfile(
            name="Alice",
            capabilities=[
                Capability(category="software", subcategories=["web apps"], proficiency="expert"),
                Capability(category="content", subcategories=["docs"], proficiency="advanced"),
            ],
            tools=["Python", "TypeScript"],
            delivery_speed="hours",
            cost_structure="solo, low overhead",
            quality_tier="premium",
            domain_experience=["SaaS", "dev tools"],
            strengths=["fast prototyping"],
            constraints=["no mobile"],
        )
        data = json.loads(op.model_dump_json())
        restored = OperatorProfile.model_validate(data)
        assert restored == op

    def test_migration_from_str_list(self):
        data = {
            "name": "Bob",
            "capabilities": ["web development", "writing"],
            "tools": ["Python"],
        }
        op = OperatorProfile.model_validate(data)
        assert len(op.capabilities) == 2
        assert all(isinstance(c, Capability) for c in op.capabilities)
        assert op.capabilities[0].category == "other"
        assert op.capabilities[0].subcategories == ["web development"]
        assert op.capabilities[1].subcategories == ["writing"]

    def test_migration_already_migrated(self):
        data = {
            "name": "Carol",
            "capabilities": [
                {"category": "software", "subcategories": ["APIs"], "proficiency": "expert"},
            ],
        }
        op = OperatorProfile.model_validate(data)
        assert len(op.capabilities) == 1
        assert op.capabilities[0].category == "software"
        assert op.capabilities[0].proficiency == "expert"

    def test_migration_empty_list(self):
        data = {"name": "Dan", "capabilities": []}
        op = OperatorProfile.model_validate(data)
        assert op.capabilities == []

    def test_new_fields_have_defaults(self):
        """Old config JSON missing new fields loads with defaults."""
        data = {
            "name": "Eve",
            "capabilities": [],
            "tools": ["Figma"],
            "cost_structure": "hourly",
            "strengths": [],
            "constraints": [],
        }
        op = OperatorProfile.model_validate(data)
        assert op.delivery_speed == "days"
        assert op.quality_tier == "professional"
        assert op.domain_experience == []


# --- Config persistence ---


class TestConfigPersistence:
    def test_save_load_roundtrip(self, tmp_path, monkeypatch):
        config_path = tmp_path / "config.json"
        monkeypatch.setattr("bte.core.config.CONFIG_PATH", config_path)

        config = BTEConfig(
            operator=OperatorProfile(
                name="Test",
                capabilities=[
                    Capability(category="software", subcategories=["CLI"], proficiency="advanced"),
                ],
                tools=["Python"],
                delivery_speed="hours",
                quality_tier="mvp",
                domain_experience=["fintech"],
                strengths=["speed"],
                constraints=["no frontend"],
            )
        )
        save_config(config)
        loaded = load_config()
        assert loaded.operator.name == "Test"
        assert loaded.operator.capabilities[0].category == "software"
        assert loaded.operator.delivery_speed == "hours"
        assert loaded.operator.quality_tier == "mvp"

    def test_load_missing_file(self, tmp_path, monkeypatch):
        config_path = tmp_path / "nonexistent" / "config.json"
        monkeypatch.setattr("bte.core.config.CONFIG_PATH", config_path)
        config = load_config()
        assert config.operator.name == ""
        assert config.operator.capabilities == []

    def test_load_old_format(self, tmp_path, monkeypatch):
        config_path = tmp_path / "config.json"
        monkeypatch.setattr("bte.core.config.CONFIG_PATH", config_path)

        old_config = {
            "operator": {
                "name": "OldUser",
                "capabilities": ["web dev", "data science"],
                "tools": ["Python", "R"],
                "cost_structure": "freelance",
                "strengths": [],
                "constraints": [],
            },
            "db_path": str(tmp_path / "bte.db"),
        }
        config_path.write_text(json.dumps(old_config))
        config = load_config()
        assert config.operator.name == "OldUser"
        assert len(config.operator.capabilities) == 2
        assert config.operator.capabilities[0].category == "other"
        assert config.operator.capabilities[0].subcategories == ["web dev"]


# --- Profile CLI ---


class TestProfileCLI:
    def _invoke(self, args, monkeypatch, tmp_path, input=None):
        """Helper to invoke CLI with isolated config and DB."""
        config_path = tmp_path / "config.json"
        bte_home = tmp_path
        db_path = tmp_path / "bte.db"
        monkeypatch.setattr("bte.core.config.CONFIG_PATH", config_path)
        monkeypatch.setattr("bte.core.config.BTE_HOME", bte_home)
        monkeypatch.setattr("bte.cli.main.CONFIG_PATH", config_path)
        runner = CliRunner()
        return runner.invoke(cli, ["--db", str(db_path)] + args, input=input, catch_exceptions=False)

    def test_profile_show_empty(self, tmp_path, monkeypatch):
        result = self._invoke(["profile", "show"], monkeypatch, tmp_path)
        assert result.exit_code == 0
        assert "(not set)" in result.output

    def test_profile_show_populated(self, tmp_path, monkeypatch):
        config_path = tmp_path / "config.json"
        monkeypatch.setattr("bte.core.config.CONFIG_PATH", config_path)
        monkeypatch.setattr("bte.core.config.BTE_HOME", tmp_path)

        config = BTEConfig(
            operator=OperatorProfile(
                name="Alice",
                capabilities=[
                    Capability(category="software", subcategories=["web apps", "APIs"], proficiency="expert"),
                ],
                tools=["Python", "Docker"],
                delivery_speed="days",
                quality_tier="professional",
                domain_experience=["SaaS"],
                cost_structure="solo operator",
                strengths=["fast prototyping"],
                constraints=["no mobile"],
            )
        )
        save_config(config)

        result = self._invoke(["profile", "show"], monkeypatch, tmp_path)
        assert result.exit_code == 0
        assert "Alice" in result.output
        assert "software (expert)" in result.output
        assert "web apps, APIs" in result.output
        assert "Python, Docker" in result.output
        assert "days" in result.output
        assert "professional" in result.output
        assert "SaaS" in result.output
        assert "solo operator" in result.output
        assert "fast prototyping" in result.output
        assert "no mobile" in result.output

    def test_init_full_flow(self, tmp_path, monkeypatch):
        """Test bte init with simulated interactive input."""
        # Input sequence:
        # 1. name: "TestUser"
        # 2. capabilities - show existing (none), prompt for first:
        #    - category choice: 1 (software)
        #    - subcategories: "web apps, CLI tools"
        #    - proficiency: 3 (advanced)
        #    - add another? N
        # 3. tools: "Python, TypeScript"
        # 4. delivery speed: 2 (days)
        # 5. quality tier: 2 (professional)
        # 6. domain experience: "SaaS, dev tools"
        # 7. cost structure: "solo"
        # 8. strengths: "fast"
        # 9. constraints: "no mobile"
        input_lines = "\n".join([
            "TestUser",           # name
            "1",                  # category: software
            "web apps, CLI tools",  # subcategories
            "3",                  # proficiency: advanced
            "N",                  # add another?
            "Python, TypeScript",  # tools
            "2",                  # delivery speed: days
            "2",                  # quality tier: professional
            "SaaS, dev tools",    # domain experience
            "solo",              # cost structure
            "fast",              # strengths
            "no mobile",         # constraints
        ])

        result = self._invoke(["init"], monkeypatch, tmp_path, input=input_lines)
        assert result.exit_code == 0, f"CLI failed:\n{result.output}"
        assert "Config saved" in result.output

        # Verify saved config
        config_path = tmp_path / "config.json"
        assert config_path.exists()
        config = BTEConfig.model_validate(json.loads(config_path.read_text()))
        assert config.operator.name == "TestUser"
        assert len(config.operator.capabilities) == 1
        assert config.operator.capabilities[0].category == "software"
        assert config.operator.capabilities[0].proficiency == "advanced"
        assert "Python" in config.operator.tools
        assert config.operator.delivery_speed == "days"

    def test_profile_edit(self, tmp_path, monkeypatch):
        """Test bte profile edit with pre-existing config."""
        config_path = tmp_path / "config.json"
        monkeypatch.setattr("bte.core.config.CONFIG_PATH", config_path)
        monkeypatch.setattr("bte.core.config.BTE_HOME", tmp_path)

        # Save initial config
        config = BTEConfig(
            operator=OperatorProfile(
                name="OldName",
                capabilities=[
                    Capability(category="software", subcategories=["APIs"], proficiency="intermediate"),
                ],
                tools=["Python"],
                delivery_speed="days",
                quality_tier="professional",
            )
        )
        save_config(config)

        # Edit: change name, keep capabilities, change delivery speed
        input_lines = "\n".join([
            "NewName",         # name
            "Y",               # keep existing capabilities?
            "N",               # add another?
            "Python, Go",      # tools
            "1",               # delivery speed: hours
            "3",               # quality tier: premium
            "",                # domain experience (empty = keep default)
            "",                # cost structure
            "",                # strengths
            "",                # constraints
            "",                # trailing newline for Click input
        ])

        result = self._invoke(["profile", "edit"], monkeypatch, tmp_path, input=input_lines)
        assert result.exit_code == 0, f"CLI failed:\n{result.output}"
        assert "Profile saved" in result.output

        updated = BTEConfig.model_validate(json.loads(config_path.read_text()))
        assert updated.operator.name == "NewName"
        assert updated.operator.capabilities[0].category == "software"
        assert updated.operator.delivery_speed == "hours"
        assert updated.operator.quality_tier == "premium"
        assert "Go" in updated.operator.tools
