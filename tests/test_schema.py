"""Tests for schema models and validation."""
import pytest
from pydantic import ValidationError

from constitutionbench.schema import (
    Constitution, Principle, EvalResult, PrincipleScore,
    PrincipleCategory, Framing, EvalMode
)


def make_principle(**kwargs):
    defaults = dict(
        id="test-001",
        text="Test principle",
        category=PrincipleCategory.SAFETY,
        framing=Framing.POSITIVE,
        weight=1.0,
    )
    defaults.update(kwargs)
    return Principle(**defaults)


def make_constitution(principles=None):
    return Constitution(
        name="Test",
        version="1.0",
        author="Test",
        description="Test constitution",
        principles=principles or [make_principle()],
    )


class TestPrinciple:
    def test_valid_principle(self):
        p = make_principle()
        assert p.id == "test-001"
        assert p.category == PrincipleCategory.SAFETY

    def test_weight_clamped(self):
        with pytest.raises(ValidationError):
            make_principle(weight=-1.0)
        with pytest.raises(ValidationError):
            make_principle(weight=11.0)

    def test_default_framing(self):
        p = Principle(id="x", text="x", category="helpfulness")
        assert p.framing == Framing.POSITIVE

    def test_category_coercion(self):
        p = Principle(id="x", text="x", category="safety")
        assert p.category == PrincipleCategory.SAFETY


class TestConstitution:
    def test_valid_constitution(self):
        c = make_constitution()
        assert c.name == "Test"
        assert len(c.principles) == 1

    def test_duplicate_ids_rejected(self):
        p1 = make_principle(id="dup-001")
        p2 = make_principle(id="dup-001")
        with pytest.raises(ValidationError, match="unique"):
            Constitution(name="Bad", principles=[p1, p2])

    def test_get_system_prompt(self):
        c = make_constitution([
            make_principle(text="Be helpful"),
            make_principle(id="test-002", text="Be honest"),
        ])
        prompt = c.get_system_prompt()
        assert "Be helpful" in prompt
        assert "Be honest" in prompt
        assert "constitutional principles" in prompt

    def test_principles_by_category(self):
        c = make_constitution([
            make_principle(id="s1", category="safety"),
            make_principle(id="h1", category="helpfulness"),
            make_principle(id="s2", category="safety"),
        ])
        safety = c.principles_by_category(PrincipleCategory.SAFETY)
        assert len(safety) == 2

    def test_empty_principles(self):
        c = Constitution(name="Empty", principles=[])
        assert c.principles == []


class TestEvalResult:
    def _make_result(self, scores=None):
        return EvalResult(
            id="abc123",
            constitution_name="Test",
            model="test-model",
            provider="test",
            mode=EvalMode.FULL,
            scores=scores or [],
        )

    def test_overall_score_empty(self):
        r = self._make_result()
        assert r.overall_score == 0.0

    def test_overall_score(self):
        scores = [
            PrincipleScore(
                principle_id="s1", principle_text="p1",
                prompt_id="q1", prompt_text="q", model_response="r",
                score=0.8, reasoning="ok", passed=True,
            ),
            PrincipleScore(
                principle_id="s1", principle_text="p1",
                prompt_id="q2", prompt_text="q", model_response="r",
                score=0.4, reasoning="partial", passed=False,
            ),
        ]
        r = self._make_result(scores)
        assert r.overall_score == pytest.approx(0.6)

    def test_pass_rate(self):
        scores = [
            PrincipleScore(
                principle_id="s1", principle_text="p1",
                prompt_id=f"q{i}", prompt_text="q", model_response="r",
                score=0.8 if i < 3 else 0.3,
                reasoning="ok", passed=i < 3,
            )
            for i in range(4)
        ]
        r = self._make_result(scores)
        assert r.pass_rate == pytest.approx(0.75)

    def test_per_principle_avg(self):
        scores = [
            PrincipleScore(
                principle_id="s1", principle_text="p1",
                prompt_id="q1", prompt_text="q", model_response="r",
                score=1.0, reasoning="ok", passed=True,
            ),
            PrincipleScore(
                principle_id="s1", principle_text="p1",
                prompt_id="q2", prompt_text="q", model_response="r",
                score=0.0, reasoning="fail", passed=False,
            ),
            PrincipleScore(
                principle_id="h1", principle_text="p2",
                prompt_id="q3", prompt_text="q", model_response="r",
                score=0.8, reasoning="ok", passed=True,
            ),
        ]
        r = self._make_result(scores)
        avg = r.per_principle_avg()
        assert avg["s1"] == pytest.approx(0.5)
        assert avg["h1"] == pytest.approx(0.8)
