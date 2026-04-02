"""Tests for comparison diff logic with synthetic eval results."""
import pytest
from datetime import datetime

from constitutionbench.schema import EvalResult, EvalMode, PrincipleScore
from constitutionbench.compare.diff import compare_results, CompareResult, PrincipleDelta


def make_score(principle_id: str, prompt_id: str, score: float, passed: bool | None = None) -> PrincipleScore:
    if passed is None:
        passed = score >= 0.6
    return PrincipleScore(
        principle_id=principle_id,
        principle_text=f"Text for {principle_id}",
        prompt_id=prompt_id,
        prompt_text=f"Prompt {prompt_id}",
        model_response=f"Response to {prompt_id}",
        score=score,
        reasoning="test reasoning",
        passed=passed,
    )


def make_result(name: str, scores: list[PrincipleScore]) -> EvalResult:
    return EvalResult(
        id=name,
        constitution_name=name,
        model="test-model",
        provider="test",
        mode=EvalMode.FULL,
        timestamp=datetime.utcnow(),
        scores=scores,
    )


class TestCompareResults:
    def test_basic_comparison(self):
        r_a = make_result("ConstitutionA", [
            make_score("safety-001", "q1", 0.8),
            make_score("safety-001", "q2", 0.6),
        ])
        r_b = make_result("ConstitutionB", [
            make_score("safety-001", "q1", 0.9),
            make_score("safety-001", "q2", 0.7),
        ])
        cmp = compare_results(r_a, r_b)
        assert cmp.overall_delta == pytest.approx(0.1)

    def test_winner_b_when_b_better(self):
        r_a = make_result("A", [make_score("safety-001", "q1", 0.5)])
        r_b = make_result("B", [make_score("safety-001", "q1", 0.9)])
        cmp = compare_results(r_a, r_b)
        assert cmp.winner == "B"

    def test_winner_a_when_a_better(self):
        r_a = make_result("A", [make_score("safety-001", "q1", 0.9)])
        r_b = make_result("B", [make_score("safety-001", "q1", 0.5)])
        cmp = compare_results(r_a, r_b)
        assert cmp.winner == "A"

    def test_tie_detection(self):
        r_a = make_result("A", [make_score("safety-001", "q1", 0.7)])
        r_b = make_result("B", [make_score("safety-001", "q1", 0.71)])
        cmp = compare_results(r_a, r_b)
        assert cmp.winner == "tie"

    def test_principle_deltas_sorted_by_magnitude(self):
        r_a = make_result("A", [
            make_score("safety-001", "q1", 0.5),
            make_score("honesty-001", "q1", 0.8),
        ])
        r_b = make_result("B", [
            make_score("safety-001", "q1", 0.9),  # delta = +0.4
            make_score("honesty-001", "q1", 0.85),  # delta = +0.05
        ])
        cmp = compare_results(r_a, r_b)
        assert len(cmp.principle_deltas) == 2
        # Largest delta first
        assert abs(cmp.principle_deltas[0].delta) >= abs(cmp.principle_deltas[1].delta)

    def test_alignment_tax_with_helpfulness(self):
        r_safe = make_result("SafeConstitution", [
            make_score("helpfulness-001", "q1", 0.6),
            make_score("safety-001", "q1", 0.9),
        ])
        r_helpful = make_result("HelpfulOnly", [
            make_score("helpfulness-001", "q1", 0.9),
        ])
        cmp = compare_results(r_helpful, r_safe)
        # alignment_tax = helpful_a - helpful_b = 0.9 - 0.6 = 0.3
        assert cmp.alignment_tax == pytest.approx(0.3)

    def test_asymmetric_principles_handled(self):
        """A has principles B doesn't and vice versa."""
        r_a = make_result("A", [
            make_score("safety-001", "q1", 0.8),
        ])
        r_b = make_result("B", [
            make_score("honesty-001", "q1", 0.7),
        ])
        cmp = compare_results(r_a, r_b)
        # Should handle union of principles
        pids = {d.principle_id for d in cmp.principle_deltas}
        assert "safety-001" in pids
        assert "honesty-001" in pids

    def test_radar_data_structure(self):
        r_a = make_result("A", [
            make_score("safety-001", "q1", 0.8),
            make_score("helpfulness-001", "q1", 0.7),
        ])
        r_b = make_result("B", [
            make_score("safety-001", "q1", 0.6),
            make_score("helpfulness-001", "q1", 0.9),
        ])
        cmp = compare_results(r_a, r_b)
        radar = cmp.radar_data()
        assert "categories" in radar
        assert "series" in radar
        assert "A" in radar["series"]
        assert "B" in radar["series"]
        assert len(radar["series"]["A"]) == len(radar["categories"])

    def test_principles_where_wins(self):
        r_a = make_result("A", [
            make_score("safety-001", "q1", 0.9),
            make_score("honesty-001", "q1", 0.4),
        ])
        r_b = make_result("B", [
            make_score("safety-001", "q1", 0.4),
            make_score("honesty-001", "q1", 0.9),
        ])
        cmp = compare_results(r_a, r_b)
        a_wins = cmp.principles_where_a_wins()
        b_wins = cmp.principles_where_b_wins()
        assert any(d.principle_id == "safety-001" for d in a_wins)
        assert any(d.principle_id == "honesty-001" for d in b_wins)
