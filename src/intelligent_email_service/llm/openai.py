import time
from typing import Any, Literal

import httpx
from pydantic import BaseModel, Field, ValidationError

from intelligent_email_service.llm.exceptions import LLMResponseError
from intelligent_email_service.llm.http import post_json, to_strict_schema
from intelligent_email_service.models.llm import ChatMessage, LLMResponse, TokenUsage

OPENAI_BASE_URL = "https://api.openai.com"


class _Message(BaseModel):
    content: str | None = None
    refusal: str | None = None


class _Choice(BaseModel):
    message: _Message
    finish_reason: str | None = None


class _Usage(BaseModel):
    prompt_tokens: int = Field(ge=0)
    completion_tokens: int = Field(ge=0)


class _ChatCompletion(BaseModel):
    model: str
    choices: list[_Choice] = Field(min_length=1)
    usage: _Usage


class OpenAIClient:
    """Chat Completions API. Reasoning models don't reliably accept
    `temperature`, so it is ignored."""

    def __init__(
        self,
        api_key: str,
        model: str,
        http_client: httpx.AsyncClient,
        max_output_tokens: int = 4096,
        reasoning_effort: Literal["low", "medium", "high"] = "low",
    ) -> None:
        self._api_key = api_key
        self.model = model
        self.http_client = http_client
        self.max_output_tokens = max_output_tokens
        self.reasoning_effort = reasoning_effort

    async def chat(
        self,
        messages: list[ChatMessage],
        *,
        temperature: float = 0.2,
        response_schema: dict[str, Any] | None = None,
    ) -> LLMResponse:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {
                    "role": "developer" if m.role == "system" else m.role,
                    "content": m.content,
                }
                for m in messages
            ],
            "max_completion_tokens": self.max_output_tokens,
            "reasoning_effort": self.reasoning_effort,
        }
        if response_schema is not None:
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": "response",
                    "schema": to_strict_schema(response_schema),
                    "strict": True,
                },
            }

        start_time = time.perf_counter()
        data = await post_json(
            self.http_client,
            "/v1/chat/completions",
            payload,
            headers={"Authorization": f"Bearer {self._api_key}"},
            provider="OpenAI",
        )
        latency_ms = (time.perf_counter() - start_time) * 1000

        try:
            raw = _ChatCompletion.model_validate(data)
        except ValidationError as exc:
            raise LLMResponseError("Invalid OpenAI response") from exc
        choice = raw.choices[0]
        if choice.message.refusal is not None or choice.message.content is None:
            raise LLMResponseError("OpenAI refused the request")

        return LLMResponse(
            model=raw.model,
            content=choice.message.content,
            usage=TokenUsage(
                input_tokens=raw.usage.prompt_tokens,
                output_tokens=raw.usage.completion_tokens,
            ),
            latency_ms=latency_ms,
            finish_reason=choice.finish_reason,
        )
