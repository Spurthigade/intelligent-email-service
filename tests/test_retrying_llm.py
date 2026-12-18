import pytest

from intelligent_email_service.llm.exceptions import (
    LLMAuthenticationError,
    LLMConnectionError,
    LLMResponseError,
    LLMStructuredOutputError,
    LLMTemporaryError,
    LLMTimeoutError,
)
from intelligent_email_service.llm.retrying import RetryingLLMClient
from intelligent_email_service.models.llm import ChatMessage, LLMResponse, TokenUsage

MESSAGES = [ChatMessage(role="user", content="Hi")]
OK = LLMResponse(
    model="m",
    content="{}",
    usage=TokenUsage(input_tokens=1, output_tokens=1),
    latency_ms=1,
)


class ScriptedLLM:
    def __init__(self, *outcomes: LLMResponse | Exception) -> None:
        self.outcomes = list(outcomes)
        self.calls = 0

    async def chat(self, messages, *, temperature=0.2, response_schema=None):
        self.calls += 1
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class Sleeps(list):
    async def __call__(self, seconds: float) -> None:
        self.append(seconds)


def retrying(*outcomes) -> tuple[RetryingLLMClient, ScriptedLLM, Sleeps]:
    inner, sleeps = ScriptedLLM(*outcomes), Sleeps()
    return RetryingLLMClient(inner, sleep=sleeps), inner, sleeps


@pytest.mark.parametrize(
    "error",
    [LLMTemporaryError("HTTP 503"), LLMConnectionError("refused")],
)
async def test_temporary_errors_are_retried_with_backoff(error):
    client, inner, sleeps = retrying(error, error, OK)

    assert await client.chat(MESSAGES) == OK
    assert (inner.calls, sleeps) == (3, [1.0, 2.0])


async def test_gives_up_after_two_retries():
    error = LLMTemporaryError("HTTP 429")
    client, inner, sleeps = retrying(error, error, error)

    with pytest.raises(LLMTemporaryError):
        await client.chat(MESSAGES)
    assert (inner.calls, sleeps) == (3, [1.0, 2.0])


async def test_retry_after_is_respected_up_to_a_cap():
    client, _, sleeps = retrying(
        LLMTemporaryError("429", retry_after=5),
        LLMTemporaryError("429", retry_after=600),
        OK,
    )

    await client.chat(MESSAGES)
    assert sleeps == [5, 30.0]


async def test_a_timeout_is_retried_only_once():
    timeout = LLMTimeoutError("slow")
    client, inner, _ = retrying(timeout, timeout, OK)

    with pytest.raises(LLMTimeoutError):
        await client.chat(MESSAGES)
    assert inner.calls == 2


@pytest.mark.parametrize(
    "error",
    [
        LLMAuthenticationError("bad key"),
        LLMResponseError("HTTP 400"),
        LLMResponseError("Anthropic refused the request"),
        LLMStructuredOutputError("truncated"),
    ],
)
async def test_other_errors_are_not_retried(error):
    client, inner, sleeps = retrying(error, OK)

    with pytest.raises(type(error)):
        await client.chat(MESSAGES)
    assert (inner.calls, sleeps) == (1, [])
