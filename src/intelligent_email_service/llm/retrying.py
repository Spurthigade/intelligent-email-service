import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

from intelligent_email_service.llm.base import LLMClient
from intelligent_email_service.llm.exceptions import (
    LLMConnectionError,
    LLMTemporaryError,
    LLMTimeoutError,
)
from intelligent_email_service.models.llm import ChatMessage, LLMResponse

MAX_RETRIES = 2
BASE_DELAY_SECONDS = 1.0
MAX_DELAY_SECONDS = 30.0


class RetryingLLMClient:
    """Retries temporary provider errors with backoff; a timeout is retried once.

    Rejected keys, other 4xx errors, refusals and bad output are never retried here.
    """

    def __init__(
        self,
        inner: LLMClient,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._inner = inner
        self._sleep = sleep

    async def chat(
        self,
        messages: list[ChatMessage],
        *,
        temperature: float = 0.2,
        response_schema: dict[str, Any] | None = None,
    ) -> LLMResponse:
        attempt, timeouts = 0, 0
        while True:
            try:
                return await self._inner.chat(
                    messages, temperature=temperature, response_schema=response_schema
                )
            except (LLMTemporaryError, LLMConnectionError, LLMTimeoutError) as error:
                timeouts += isinstance(error, LLMTimeoutError)
                if attempt == MAX_RETRIES or timeouts > 1:
                    raise
                await self._sleep(_delay(error, attempt))
                attempt += 1


def _delay(error: Exception, attempt: int) -> float:
    retry_after = getattr(error, "retry_after", None)
    delay = BASE_DELAY_SECONDS * 2**attempt if retry_after is None else retry_after
    return min(delay, MAX_DELAY_SECONDS)
