from typing import Protocol

from intelligent_email_service.models.llm import (
    ChatMessage,
    LLMResponse,
)


class LLMClient(Protocol):
    def chat(
        self,
        messages: list[ChatMessage],
        *,
        temperature: float = 0.2,
    ) -> LLMResponse: ...
