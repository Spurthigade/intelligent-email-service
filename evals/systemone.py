import time
from typing import Any, Literal

import httpx
from pydantic import BaseModel, Field, ValidationError

from intelligent_email_service.llm.exceptions import LLMResponseError
from intelligent_email_service.llm.http import post_json


class Answer(BaseModel):
    type: Literal["choice", "noul", "score"]
    choice: str | None = None
    score: float | None = None
    probabilities: dict[str, float] = Field(default_factory=dict)
    confidence: float | None = None


class Usage(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0


class Decision(BaseModel):
    model: str
    answers: dict[str, Answer]
    usage: Usage = Field(default_factory=Usage)
    latency_ms: float = 0


class SystemOneClient:
    """POST /v1/systemone: typed decisions with probabilities, no generated text."""

    def __init__(self, http_client: httpx.AsyncClient, model: str) -> None:
        self.http_client = http_client
        self.model = model

    async def decide(
        self, state: str | dict[str, Any], questions: dict[str, Any]
    ) -> Decision:
        payload = {"model": self.model, "state": state, "questions": questions}
        start = time.perf_counter()
        data = await post_json(
            self.http_client,
            "/v1/systemone",
            payload,
            headers={},
            provider="System One",
        )
        latency_ms = (time.perf_counter() - start) * 1000
        try:
            decision = Decision.model_validate(data)
        except ValidationError as exc:
            raise LLMResponseError("Invalid System One response") from exc
        return decision.model_copy(update={"latency_ms": latency_ms})
