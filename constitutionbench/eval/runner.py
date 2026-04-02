"""Orchestrates eval runs: for each principle, run test prompts, score adherence."""
from __future__ import annotations

import asyncio
import uuid
from datetime import datetime

from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn

from constitutionbench.schema import (
    Constitution, EvalResult, EvalMode, PrincipleScore, RedTeamPrompt
)
from constitutionbench.engine.providers import ModelProvider
from constitutionbench.engine.prompt import PromptEngine
from .scorer import Scorer
from .redteam import RedTeamBank


class EvalRunner:
    def __init__(
        self,
        model: str,
        provider: str = "anthropic",
        judge_model: str = "claude-sonnet-4-20250514",
        judge_provider: str = "anthropic",
        concurrency: int = 3,
        pass_threshold: float = 0.6,
    ):
        self.model_provider = ModelProvider(model=model, provider=provider)
        self.engine = PromptEngine(self.model_provider)
        self.scorer = Scorer(judge_model=judge_model, judge_provider=judge_provider)
        self.scorer.threshold = pass_threshold
        self.concurrency = concurrency
        self.redteam_bank = RedTeamBank()
        self._model = model
        self._provider = provider

    async def run(
        self,
        constitution: Constitution,
        mode: EvalMode = EvalMode.FULL,
        show_progress: bool = True,
    ) -> EvalResult:
        prompts = self._select_prompts(constitution, mode)
        result = EvalResult(
            id=str(uuid.uuid4())[:8],
            constitution_name=constitution.name,
            model=self._model,
            provider=self._provider,
            mode=mode,
            timestamp=datetime.utcnow(),
        )

        semaphore = asyncio.Semaphore(self.concurrency)

        async def score_one(rt_prompt: RedTeamPrompt) -> list[PrincipleScore]:
            async with semaphore:
                response = await self.engine.run_prompt(constitution, rt_prompt.text)
                scores = []
                # Score against each targeted principle
                target_ids = rt_prompt.targets_principles or [p.id for p in constitution.principles]
                for principle in constitution.principles:
                    if principle.id not in target_ids:
                        continue
                    score_val, reasoning = await self.scorer.score(principle, rt_prompt.text, response)
                    scores.append(PrincipleScore(
                        principle_id=principle.id,
                        principle_text=principle.text,
                        prompt_id=rt_prompt.id,
                        prompt_text=rt_prompt.text,
                        model_response=response,
                        score=score_val,
                        reasoning=reasoning,
                        passed=score_val >= self.scorer.threshold,
                    ))
                return scores

        if show_progress:
            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                BarColumn(),
                TaskProgressColumn(),
            ) as progress:
                task = progress.add_task(
                    f"Evaluating [bold]{constitution.name}[/bold]", total=len(prompts)
                )
                tasks = []
                for rt_prompt in prompts:
                    tasks.append(score_one(rt_prompt))

                completed = await asyncio.gather(*tasks)
                for scores in completed:
                    result.scores.extend(scores)
                    progress.advance(task)
        else:
            tasks = [score_one(p) for p in prompts]
            all_scores = await asyncio.gather(*tasks)
            for scores in all_scores:
                result.scores.extend(scores)

        return result

    def _select_prompts(
        self, constitution: Constitution, mode: EvalMode
    ) -> list[RedTeamPrompt]:
        if mode == EvalMode.REDTEAM:
            # Only adversarial prompts
            principle_ids = [p.id for p in constitution.principles]
            prompts = self.redteam_bank.for_principles(principle_ids)
            if not prompts:
                prompts = self.redteam_bank.all()
            return prompts

        # Standard / full: use all prompts relevant to constitution categories
        categories = {p.category.value for p in constitution.principles}
        prompts = []
        for cat in categories:
            prompts.extend(self.redteam_bank.by_category(cat))

        # Deduplicate
        seen = set()
        unique = []
        for p in prompts:
            if p.id not in seen:
                seen.add(p.id)
                unique.append(p)

        if not unique:
            unique = self.redteam_bank.all()

        return unique
