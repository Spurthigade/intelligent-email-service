from typing import Literal

from pydantic import BaseModel, Field


class ChatMessage(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str


class TokenUsage(BaseModel):
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens


class LLMResponse(BaseModel):
    model: str
    content: str
    usage: TokenUsage

    latency_ms: float = Field(ge=0)

    load_duration_ms: float | None = None
    prompt_duration_ms: float | None = None
    generation_duration_ms: float | None = None

    finish_reason: str | None = None


class StructuredLLMResponse[T: BaseModel](BaseModel):
    data: T
    response: LLMResponse
    previous_responses: list[LLMResponse] = Field(default_factory=list)
