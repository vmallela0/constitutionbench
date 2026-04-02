"""Model provider abstraction via litellm."""
from __future__ import annotations

import os
from typing import Any


class ModelProvider:
    """Thin wrapper around litellm for consistent model calling."""

    # Map short provider names to litellm prefix conventions
    PROVIDER_MAP = {
        "anthropic": "",          # litellm uses bare model name for anthropic
        "openai": "",             # same
        "ollama": "ollama/",
        "together": "together_ai/",
        "groq": "groq/",
        "cohere": "cohere/",
        "mistral": "mistral/",
        "vertex": "vertex_ai/",
    }

    def __init__(self, model: str, provider: str = "anthropic", **kwargs: Any):
        self.model = model
        self.provider = provider.lower()
        self.kwargs = kwargs

    def _resolve_model(self) -> str:
        prefix = self.PROVIDER_MAP.get(self.provider, f"{self.provider}/")
        if self.model.startswith(prefix) or not prefix:
            return self.model
        return f"{prefix}{self.model}"

    async def complete(self, messages: list[dict], **kwargs: Any) -> str:
        try:
            import litellm
        except ImportError:
            raise ImportError("litellm is required: pip install litellm")

        model = self._resolve_model()
        params = {**self.kwargs, **kwargs}
        response = await litellm.acompletion(
            model=model,
            messages=messages,
            **params,
        )
        return response.choices[0].message.content or ""

    def complete_sync(self, messages: list[dict], **kwargs: Any) -> str:
        try:
            import litellm
        except ImportError:
            raise ImportError("litellm is required: pip install litellm")

        model = self._resolve_model()
        params = {**self.kwargs, **kwargs}
        response = litellm.completion(
            model=model,
            messages=messages,
            **params,
        )
        return response.choices[0].message.content or ""
