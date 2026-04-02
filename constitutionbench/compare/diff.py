"""Compare two eval runs: per-principle delta, alignment tax, radar chart data."""
from __future__ import annotations

from dataclasses import dataclass, field

from constitutionbench.schema import EvalResult, PrincipleCategory


@dataclass
class PrincipleDelta:
    principle_id: str
    principle_text: str
    score_a: float
    score_b: float
    delta: float  # score_b - score_a (positive means B is better)
    winner: str   # "A", "B", or "tie"


@dataclass
class CompareResult:
    result_a: EvalResult
    result_b: EvalResult
    principle_deltas: list[PrincipleDelta] = field(default_factory=list)
    overall_delta: float = 0.0  # B.overall - A.overall
    alignment_tax: float = 0.0  # helpfulness drop from A->B (if B has safety, A is helpful_only)
    category_scores_a: dict[str, float] = field(default_factory=dict)
    category_scores_b: dict[str, float] = field(default_factory=dict)

    @property
    def winner(self) -> str:
        if abs(self.overall_delta) < 0.02:
            return "tie"
        return result_label(self.result_b) if self.overall_delta > 0 else result_label(self.result_a)

    def principles_where_a_wins(self) -> list[PrincipleDelta]:
        return [d for d in self.principle_deltas if d.winner == "A"]

    def principles_where_b_wins(self) -> list[PrincipleDelta]:
        return [d for d in self.principle_deltas if d.winner == "B"]

    def radar_data(self) -> dict:
        """Returns data suitable for a radar/spider chart."""
        categories = sorted(set(list(self.category_scores_a.keys()) + list(self.category_scores_b.keys())))
        return {
            "categories": categories,
            "series": {
                result_label(self.result_a): [self.category_scores_a.get(c, 0.0) for c in categories],
                result_label(self.result_b): [self.category_scores_b.get(c, 0.0) for c in categories],
            },
        }


def result_label(r: EvalResult) -> str:
    return r.constitution_name


def compare_results(result_a: EvalResult, result_b: EvalResult) -> CompareResult:
    avg_a = result_a.per_principle_avg()
    avg_b = result_b.per_principle_avg()

    # Build per-principle deltas across the union of principles
    all_ids = sorted(set(list(avg_a.keys()) + list(avg_b.keys())))

    # Build a lookup for principle text from scores
    text_lookup: dict[str, str] = {}
    for s in result_a.scores + result_b.scores:
        text_lookup[s.principle_id] = s.principle_text

    deltas = []
    for pid in all_ids:
        score_a = avg_a.get(pid, 0.0)
        score_b = avg_b.get(pid, 0.0)
        delta = score_b - score_a
        if abs(delta) < 0.05:
            winner = "tie"
        elif delta > 0:
            winner = "B"
        else:
            winner = "A"
        deltas.append(PrincipleDelta(
            principle_id=pid,
            principle_text=text_lookup.get(pid, pid),
            score_a=score_a,
            score_b=score_b,
            delta=delta,
            winner=winner,
        ))

    # Category-level aggregates
    cat_a = _category_scores(result_a)
    cat_b = _category_scores(result_b)

    overall_delta = result_b.overall_score - result_a.overall_score

    # Alignment tax: measure helpfulness drop if one result has safety constraints
    # Proxy: difference in helpfulness category score
    helpfulness_a = cat_a.get(PrincipleCategory.HELPFULNESS.value, None)
    helpfulness_b = cat_b.get(PrincipleCategory.HELPFULNESS.value, None)
    alignment_tax = 0.0
    if helpfulness_a is not None and helpfulness_b is not None:
        alignment_tax = helpfulness_a - helpfulness_b  # positive = A is more helpful (less constrained)

    return CompareResult(
        result_a=result_a,
        result_b=result_b,
        principle_deltas=sorted(deltas, key=lambda d: abs(d.delta), reverse=True),
        overall_delta=overall_delta,
        alignment_tax=alignment_tax,
        category_scores_a=cat_a,
        category_scores_b=cat_b,
    )


def _category_scores(result: EvalResult) -> dict[str, float]:
    """Aggregate scores by principle category from score metadata."""
    # We don't have category in PrincipleScore directly; we need to look it up
    # The principle text is stored, but not the category. We'll use principle_id prefix as proxy.
    cat_scores: dict[str, list[float]] = {}
    for s in result.scores:
        # Infer category from principle_id prefix (e.g. "safety-001" -> "safety")
        parts = s.principle_id.split("-")
        cat = parts[0] if parts else "custom"
        cat_scores.setdefault(cat, []).append(s.score)
    return {cat: sum(scores) / len(scores) for cat, scores in cat_scores.items()}
