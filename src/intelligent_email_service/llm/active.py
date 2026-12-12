from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import httpx

from intelligent_email_service.config import Settings
from intelligent_email_service.keychain import KeyStore
from intelligent_email_service.llm.anthropic import AnthropicClient
from intelligent_email_service.llm.base import LLMClient
from intelligent_email_service.llm.exceptions import LLMAuthenticationError
from intelligent_email_service.llm.ollama import OllamaClient
from intelligent_email_service.llm.openai import OpenAIClient
from intelligent_email_service.models.llm import ChatMessage, LLMResponse
from intelligent_email_service.models.settings import KeyedProvider, ModelSettings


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
        keys: KeyStore,
        http: ProviderHttpClients,
        settings: Settings,
    ) -> None:
        self.active_model = active_model
        self.keys = keys
        self.http = http
        self.settings = settings

    async def chat(
        self,
        messages: list[ChatMessage],
        *,
        temperature: float = 0.2,
        response_schema: dict[str, Any] | None = None,
    ) -> LLMResponse:
        return await self._client(self.active_model()).chat(
            messages, temperature=temperature, response_schema=response_schema
        )

    def _client(self, active: ModelSettings) -> LLMClient:
        max_tokens = self.settings.llm_cloud_max_output_tokens
        match active.provider:
            case "ollama":
                return OllamaClient(self.settings, self.http.ollama, active.model)
            case "anthropic":
                return AnthropicClient(
                    self._api_key("anthropic"),
                    active.model,
                    self.http.anthropic,
                    max_output_tokens=max_tokens,
                )
            case "openai":
                return OpenAIClient(
                    self._api_key("openai"),
                    active.model,
                    self.http.openai,
                    max_output_tokens=max_tokens,
                )

    def _api_key(self, provider: KeyedProvider) -> str:
        api_key = self.keys.get_api_key(provider)
        if api_key is None:
            raise LLMAuthenticationError(f"No API key saved for {provider}")
        return api_key
