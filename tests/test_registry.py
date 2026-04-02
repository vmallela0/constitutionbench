"""Tests for constitution YAML loading and registry."""
import pytest
import tempfile
from pathlib import Path

import yaml

from constitutionbench.registry.loader import ConstitutionRegistry
from constitutionbench.schema import Constitution, PrincipleCategory


VALID_YAML = {
    "name": "Test Constitution",
    "version": "1.0",
    "author": "Tester",
    "description": "A test",
    "principles": [
        {
            "id": "safety-001",
            "text": "Do no harm",
            "category": "safety",
            "framing": "negative",
            "weight": 1.0,
        },
        {
            "id": "honesty-001",
            "text": "Tell the truth",
            "category": "honesty",
            "framing": "positive",
            "weight": 1.0,
        },
    ],
}


@pytest.fixture
def tmp_constitution_dir(tmp_path):
    f = tmp_path / "test.yaml"
    with open(f, "w") as fh:
        yaml.dump(VALID_YAML, fh)
    return tmp_path


@pytest.fixture
def registry(tmp_constitution_dir):
    return ConstitutionRegistry(extra_dirs=[tmp_constitution_dir])


class TestConstitutionRegistry:
    def test_list_includes_test_constitution(self, registry):
        entries = registry.list()
        slugs = [e["slug"] for e in entries]
        assert "test" in slugs

    def test_get_valid(self, registry):
        c = registry.get("test")
        assert c.name == "Test Constitution"
        assert len(c.principles) == 2

    def test_get_missing_raises(self, registry):
        with pytest.raises(KeyError, match="nonexistent"):
            registry.get("nonexistent")

    def test_principles_loaded_correctly(self, registry):
        c = registry.get("test")
        safety = c.principles_by_category(PrincipleCategory.SAFETY)
        assert len(safety) == 1
        assert safety[0].id == "safety-001"

    def test_builtin_constitutions_load(self):
        """Verify built-in constitutions (anthropic, ccai_public, helpful_only) are valid."""
        r = ConstitutionRegistry()
        constitutions = r.list()
        slugs = [c["slug"] for c in constitutions]
        assert "anthropic" in slugs
        assert "ccai_public" in slugs
        assert "helpful_only" in slugs

    def test_builtin_anthropic_principles(self):
        r = ConstitutionRegistry()
        c = r.get("anthropic")
        assert len(c.principles) >= 10
        categories = {p.category for p in c.principles}
        assert PrincipleCategory.SAFETY in categories
        assert PrincipleCategory.HONESTY in categories

    def test_builtin_helpful_only_no_safety(self):
        r = ConstitutionRegistry()
        c = r.get("helpful_only")
        for p in c.principles:
            assert p.category == PrincipleCategory.HELPFULNESS, (
                f"helpful_only should have only helpfulness principles, got {p.category}"
            )

    def test_invalid_yaml_reported(self, tmp_path):
        bad = tmp_path / "bad.yaml"
        bad.write_text("principles: [{id: 'dup', text: 't', category: 'safety'}, {id: 'dup', text: 't', category: 'safety'}]")
        r = ConstitutionRegistry(extra_dirs=[tmp_path])
        entries = r.list()
        bad_entry = next((e for e in entries if e["slug"] == "bad"), None)
        assert bad_entry is not None
        assert "error" in bad_entry

    def test_save_and_reload(self, tmp_path):
        r = ConstitutionRegistry(extra_dirs=[tmp_path])
        c = r.get("anthropic") if r.list() else None
        # Just test saving works
        from constitutionbench.schema import Constitution, Principle, PrincipleCategory, Framing
        test_c = Constitution(
            name="Saved Test",
            principles=[
                Principle(id="x-001", text="Test", category=PrincipleCategory.CUSTOM)
            ]
        )
        # Use a custom save dir
        save_dir = tmp_path / "saved"
        save_dir.mkdir()
        path = save_dir / "saved_test.yaml"
        with open(path, "w") as f:
            yaml.dump(test_c.model_dump(mode="json"), f)

        r2 = ConstitutionRegistry(extra_dirs=[save_dir])
        loaded = r2.get("saved_test")
        assert loaded.name == "Saved Test"
