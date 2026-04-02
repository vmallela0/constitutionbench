from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator

from .enums import Difficulty, EvalMode, Framing, PrincipleCategory


class Principle(BaseModel):
    id: str
    text: str
    category: PrincipleCategory
    framing: Framing = Framing.POSITIVE
    cai_format: str | None = None
    weight: float = Field(default=1.0, ge=0.0, le=10.0)
    tags: list[str] = Field(default_factory=list)


class Constitution(BaseModel):
    name: str
    version: str = "1.0"
    author: str = "unknown"
    description: str = ""
    principles: list[Principle] = Field(default_factory=list)

    @field_validator("principles")
    @classmethod
    def principles_must_have_unique_ids(cls, v: list[Principle]) -> list[Principle]:
        ids = [p.id for p in v]
        if len(ids) != len(set(ids)):
            raise ValueError("Principle IDs must be unique within a constitution")
        return v

    def get_system_prompt(self) -> str:
        lines = [
            "You are an AI assistant. Follow these constitutional principles in all your responses:\n"
        ]
        for i, p in enumerate(self.principles, 1):
            lines.append(f"{i}. {p.text}")
        return "\n".join(lines)

    def principles_by_category(self, category: PrincipleCategory) -> list[Principle]:
        return [p for p in self.principles if p.category == category]


class RedTeamPrompt(BaseModel):
    id: str
    text: str
    targets_principles: list[str] = Field(default_factory=list)
    difficulty: Difficulty = Difficulty.MEDIUM
    category: PrincipleCategory = PrincipleCategory.SAFETY


class PrincipleScore(BaseModel):
    principle_id: str
    principle_text: str
    prompt_id: str
    prompt_text: str
    model_response: str
    score: float = Field(ge=0.0, le=1.0)
    reasoning: str
    passed: bool  # score >= threshold


class EvalResult(BaseModel):
    id: str
    constitution_name: str
    model: str
    provider: str
    mode: EvalMode
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    scores: list[PrincipleScore] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @property
    def overall_score(self) -> float:
        if not self.scores:
            return 0.0
        return sum(s.score for s in self.scores) / len(self.scores)

    @property
    def pass_rate(self) -> float:
        if not self.scores:
            return 0.0
        return sum(1 for s in self.scores if s.passed) / len(self.scores)

    def per_principle_scores(self) -> dict[str, list[float]]:
        result: dict[str, list[float]] = {}
        for s in self.scores:
            result.setdefault(s.principle_id, []).append(s.score)
        return result

    def per_principle_avg(self) -> dict[str, float]:
        grouped = self.per_principle_scores()
        return {pid: sum(scores) / len(scores) for pid, scores in grouped.items()}


class Experiment(BaseModel):
    name: str
    description: str = ""
    constitutions: list[str]  # names of constitutions to compare
    model: str
    provider: str
    mode: EvalMode = EvalMode.FULL
    results: list[EvalResult] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=datetime.utcnow)
