import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import httpx

from intelligent_email_service.config import Settings
from intelligent_email_service.keychain import Keychain, api_key_entry
from intelligent_email_service.llm.anthropic import AnthropicClient
from intelligent_email_service.llm.base import LLMClient
from intelligent_email_service.llm.exceptions import LLMAuthenticationError
from intelligent_email_service.llm.ollama import OllamaClient
from intelligent_email_service.llm.openai import OpenAIClient
from intelligent_email_service.models.llm import ChatMessage, LLMResponse
from intelligent_email_service.models.settings import KeyedProvider, ModelSettings

# Ollama runs one request at a time by default; queueing here keeps queue time
# out of the request timeout.
OLLAMA_MAX_IN_FLIGHT = 1


@dataclass(frozen=True)
class ProviderHttpClients:
    ollama: httpx.AsyncClient
    anthropic: httpx.AsyncClient
    openai: httpx.AsyncClient


class ActiveModelClient:
    """LLMClient that sends each call to the provider and model active right now."""

    def __init__(
        self,
        active_model: Callable[[], ModelSettings],
        keychain: Keychain,
        http: ProviderHttpClients,
        settings: Settings,
    ) -> None:
        self.active_model = active_model
        self.keychain = keychain
        self.http = http
        self.settings = settings
        self._ollama_turn = asyncio.Semaphore(OLLAMA_MAX_IN_FLIGHT)

    async def chat(
        self,
        messages: list[ChatMessage],
        *,
        temperature: float = 0.2,
        response_schema: dict[str, Any] | None = None,
    ) -> LLMResponse:
        active = self.active_model()
        client = await self._client(active)
        if active.provider != "ollama":
            return await client.chat(
                messages, temperature=temperature, response_schema=response_schema
            )
        async with self._ollama_turn:
            return await client.chat(
                messages, temperature=temperature, response_schema=response_schema
            )

    async def problem(self) -> str | None:
        """Why the active model can't be used right now, or None if it looks usable."""
        active = self.active_model()
        if active.provider != "ollama":
            if await self.keychain.get(api_key_entry(active.provider)) is None:
                return f"No API key saved for {active.provider}. Add one in Settings."
            return None
        try:
            response = await self.http.ollama.post(
                "/api/show", json={"model": active.model}, timeout=5
            )
        except httpx.HTTPError:
            return "Ollama isn't running. Start it to sync."
        if response.status_code == 404:
            return f"{active.model} isn't downloaded. Run: ollama pull {active.model}"
        return None

    async def _client(self, active: ModelSettings) -> LLMClient:
        max_tokens = self.settings.llm_cloud_max_output_tokens
        match active.provider:
            case "ollama":
                return OllamaClient(
                    self.settings, self.http.ollama, active.model, think=False
                )
            case "anthropic":
                return AnthropicClient(
                    await self._api_key("anthropic"),
                    active.model,
                    self.http.anthropic,
                    max_output_tokens=max_tokens,
                )
            case "openai":
                return OpenAIClient(
                    await self._api_key("openai"),
                    active.model,
                    self.http.openai,
                    max_output_tokens=max_tokens,
                )

    async def _api_key(self, provider: KeyedProvider) -> str:
        api_key = await self.keychain.get(api_key_entry(provider))
        if api_key is None:
            raise LLMAuthenticationError(f"No API key saved for {provider}")
        return api_key
