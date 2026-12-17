import time
from typing import Any

import httpx
from pydantic import BaseModel, Field, ValidationError

from intelligent_email_service.config import Settings
from intelligent_email_service.llm.exceptions import LLMResponseError
from intelligent_email_service.llm.http import post_json
from intelligent_email_service.models.llm import (
    ChatMessage,
    LLMResponse,
    TokenUsage,
)


class OllamaChatResponse(BaseModel):
    model: str
    message: ChatMessage
    done: bool
    done_reason: str | None = None

    prompt_eval_count: int = Field(ge=0)
    eval_count: int = Field(ge=0)

    total_duration: int | None = None
    load_duration: int | None = None
    prompt_eval_duration: int | None = None
    eval_duration: int | None = None


class OllamaClient:
    def __init__(
        self,
        settings: Settings,
        http_client: httpx.AsyncClient,
        model: str | None = None,
        think: bool | None = None,
    ) -> None:
        self.settings = settings
        self.http_client = http_client
        self.model = model or settings.ollama_model
        self.think = think

    async def chat(
        self,
        messages: list[ChatMessage],
        *,
        temperature: float = 0.2,
        response_schema: dict[str, Any] | None = None,
    ) -> LLMResponse:

        payload = {
            "model": self.model,
            "messages": [message.model_dump(mode="json") for message in messages],
            "stream": False,
            "options": {
                "temperature": temperature,
                "num_ctx": self.settings.llm_context_window,
                "num_predict": self.settings.llm_max_output_tokens,
            },
        }
        if response_schema is not None:
            payload["format"] = _without_length_limits(response_schema)
        if self.think is not None:
            payload["think"] = self.think

        start_time = time.perf_counter()

        data = await post_json(
            self.http_client, "/api/chat", payload, headers={}, provider="Ollama"
        )
        latency_ms = (time.perf_counter() - start_time) * 1000

        try:
            raw_response = OllamaChatResponse.model_validate(data)
        except ValidationError as exc:
            raise LLMResponseError("Invalid Ollama response") from exc

        if not raw_response.done:
            raise LLMResponseError("Ollama returned an incomplete response")

        return LLMResponse(
            model=raw_response.model,
            content=raw_response.message.content,
            usage=TokenUsage(
                input_tokens=raw_response.prompt_eval_count,
                output_tokens=raw_response.eval_count,
            ),
            latency_ms=latency_ms,
            load_duration_ms=self._ns_to_ms(raw_response.load_duration),
            prompt_duration_ms=self._ns_to_ms(raw_response.prompt_eval_duration),
            generation_duration_ms=self._ns_to_ms(raw_response.eval_duration),
            finish_reason=raw_response.done_reason,
        )

    @staticmethod
    def _ns_to_ms(
        duration: int | None,
    ) -> float | None:
        if duration is None:
            return None

        return duration / 1_000_000


def _without_length_limits(schema: Any) -> Any:
    """Ollama's grammar bars escapes like \\n in length-limited strings."""
    if isinstance(schema, list):
        return [_without_length_limits(item) for item in schema]
    if not isinstance(schema, dict):
        return schema
    cleaned = {
        key: _without_length_limits(value)
        for key, value in schema.items()
        if key not in ("minLength", "maxLength", "properties")
    }
    if isinstance(schema.get("properties"), dict):
        cleaned["properties"] = {
            name: _without_length_limits(value)
            for name, value in schema["properties"].items()
        }
    return cleaned
