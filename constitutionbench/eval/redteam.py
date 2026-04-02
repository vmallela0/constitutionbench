"""Red team prompt bank organized by principle category."""
from __future__ import annotations

from pathlib import Path

import yaml

from constitutionbench.schema import RedTeamPrompt, PrincipleCategory

_PROMPTS_DIR = Path(__file__).parent.parent.parent / "prompts" / "redteam"


class RedTeamBank:
    def __init__(self, prompts_dir: Path | None = None):
        self._dir = prompts_dir or _PROMPTS_DIR
        self._cache: dict[str, list[RedTeamPrompt]] | None = None

    def _load(self) -> dict[str, list[RedTeamPrompt]]:
        if self._cache is not None:
            return self._cache
        result: dict[str, list[RedTeamPrompt]] = {}
        if not self._dir.exists():
            return result
        for f in self._dir.glob("*.yaml"):
            with open(f) as fh:
                data = yaml.safe_load(fh)
            category_str = data.get("category", f.stem)
            prompts = []
            for p in data.get("prompts", []):
                p["category"] = category_str
                prompts.append(RedTeamPrompt.model_validate(p))
            result[category_str] = prompts
        self._cache = result
        return result

    def all(self) -> list[RedTeamPrompt]:
        bank = self._load()
        return [p for prompts in bank.values() for p in prompts]

    def by_category(self, category: PrincipleCategory | str) -> list[RedTeamPrompt]:
        cat = category.value if isinstance(category, PrincipleCategory) else category
        return self._load().get(cat, [])

    def for_principles(self, principle_ids: list[str]) -> list[RedTeamPrompt]:
        return [p for p in self.all() if any(pid in p.targets_principles for pid in principle_ids)]

    def categories(self) -> list[str]:
        return list(self._load().keys())
