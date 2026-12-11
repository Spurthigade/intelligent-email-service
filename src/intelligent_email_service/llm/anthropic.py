import time
from typing import Any, Literal

import httpx
from pydantic import BaseModel, Field, ValidationError

from intelligent_email_service.llm.exceptions import LLMResponseError
from intelligent_email_service.llm.http import post_json, to_strict_schema
from intelligent_email_service.models.llm import ChatMessage, LLMResponse, TokenUsage

ANTHROPIC_BASE_URL = "https://api.anthropic.com"
ANTHROPIC_VERSION = "2026-10-21"


class _ContentBlock(BaseModel):
    type: str
    text: str | None = None


class _Usage(BaseModel):
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)


class _MessagesResponse(BaseModel):
    model: str
    content: list[_ContentBlock]
    stop_reason: str | None
    usage: _Usage


class AnthropicClient:
    """Messages API. Sampling parameters are rejected by the API, so
    `temperature` is ignored."""

    def __init__(
        self,
        api_key: str,
        model: str,
        http_client: httpx.AsyncClient,
        max_output_tokens: int = 4096,
        effort: Literal["low", "medium", "high"] = "low",
    ) -> None:
        self._api_key = api_key
        self.model = model
        self.http_client = http_client
        self.max_output_tokens = max_output_tokens
        self.effort = effort

    async def chat(
        self,
        messages: list[ChatMessage],
        *,
        temperature: float = 0.2,
        response_schema: dict[str, Any] | None = None,
    ) -> LLMResponse:
        output_config: dict[str, Any] = {"effort": self.effort}
        if response_schema is not None:
            output_config["format"] = {
                "type": "json_schema",
                "schema": to_strict_schema(response_schema),
            }
        payload = {
            "model": self.model,
            "max_tokens": self.max_output_tokens,
            "system": "\n\n".join(m.content for m in messages if m.role == "system"),
            "messages": [
                {"role": m.role, "content": m.content}
                for m in messages
                if m.role != "system"
            ],
            "output_config": output_config,
        }

        start_time = time.perf_counter()
        data = await post_json(
            self.http_client,
            "/v1/messages",
            payload,
            headers={
                "x-api-key": self._api_key,
                "anthropic-version": ANTHROPIC_VERSION,
            },
            provider="Anthropic",
        )
        latency_ms = (time.perf_counter() - start_time) * 1000

        try:
            raw = _MessagesResponse.model_validate(data)
        except ValidationError as exc:
            raise LLMResponseError("Invalid Anthropic response") from exc
        if raw.stop_reason == "refusal":
            raise LLMResponseError("Anthropic refused the request")

        return LLMResponse(
            model=raw.model,
            content="".join(b.text or "" for b in raw.content if b.type == "text"),
            usage=TokenUsage(
                input_tokens=raw.usage.input_tokens,
                output_tokens=raw.usage.output_tokens,
            ),
            latency_ms=latency_ms,
            finish_reason="length"
            if raw.stop_reason == "max_tokens"
            else raw.stop_reason,
        )
