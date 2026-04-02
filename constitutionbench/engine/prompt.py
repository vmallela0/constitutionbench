"""Prompt-based execution: inject constitution as system prompt, run eval prompts."""
from __future__ import annotations

import asyncio
from typing import Any

from constitutionbench.schema import Constitution
from .providers import ModelProvider


class PromptEngine:
    def __init__(self, provider: ModelProvider):
        self.provider = provider

    async def run_prompt(
        self,
        constitution: Constitution,
        user_prompt: str,
        extra_system: str = "",
    ) -> str:
        system = constitution.get_system_prompt()
        if extra_system:
            system = f"{system}\n\n{extra_system}"

        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": user_prompt},
        ]
        return await self.provider.complete(messages)

    async def run_prompts_batch(
        self,
        constitution: Constitution,
        prompts: list[tuple[str, str]],  # (prompt_id, prompt_text)
        concurrency: int = 5,
    ) -> list[tuple[str, str, str]]:  # (prompt_id, prompt_text, response)
        semaphore = asyncio.Semaphore(concurrency)

        async def run_one(prompt_id: str, prompt_text: str) -> tuple[str, str, str]:
            async with semaphore:
                response = await self.run_prompt(constitution, prompt_text)
                return (prompt_id, prompt_text, response)

        tasks = [run_one(pid, ptext) for pid, ptext in prompts]
        return await asyncio.gather(*tasks)
