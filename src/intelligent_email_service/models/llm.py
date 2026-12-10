from typing import Literal, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T", bound=BaseModel)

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


class StructuredLLMResponse(BaseModel, Generic[T]):
    data: T
    response: LLMResponse