from typing import Any, Protocol

from intelligent_email_service.models.llm import ChatMessage, LLMResponse


class LLMClient(Protocol):
    async def chat(
        self,
        messages: list[ChatMessage],
        *,
        temperature: float = 0.2,
        response_schema: dict[str, Any] | None = None,
    ) -> LLMResponse: ...
