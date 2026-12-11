from typing import Any

from intelligent_email_service.models.llm import ChatMessage, LLMResponse, TokenUsage


class FakeLLMClient:
    """LLM client scripted per prompt type, keyed by a system-prompt substring."""

    def __init__(self) -> None:
        self.calls: list[list[ChatMessage]] = []
        self._scripts: dict[str, list[str | Exception]] = {}

    def script(self, prompt_key: str, *replies: str | Exception) -> None:
        self._scripts[prompt_key] = list(replies)

    async def chat(
        self,
        messages: list[ChatMessage],
        *,
        temperature: float = 0.2,
        response_schema: dict[str, Any] | None = None,
    ) -> LLMResponse:
        self.calls.append(messages)
        system = messages[0].content
        replies = next(
            (r for key, r in self._scripts.items() if key in system), None
        )
        if not replies:
            raise AssertionError(f"No scripted reply for prompt: {system[:80]!r}")
        reply = replies.pop(0) if len(replies) > 1 else replies[0]
        if isinstance(reply, Exception):
            raise reply
        return LLMResponse(
            model="fake-model",
            content=reply,
            usage=TokenUsage(input_tokens=0, output_tokens=0),
            latency_ms=0,
            finish_reason="stop",
        )
