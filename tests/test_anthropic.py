import json

import httpx
import pytest

from intelligent_email_service.llm.anthropic import AnthropicClient
from intelligent_email_service.llm.exceptions import (
    LLMAuthenticationError,
    LLMConnectionError,
    LLMOutputTruncatedError,
    LLMResponseError,
    LLMTemporaryError,
    LLMTimeoutError,
)
from intelligent_email_service.llm.structured import StructuredLLMClient
from intelligent_email_service.models.dynamic import create_classification_model
from intelligent_email_service.models.llm import ChatMessage

MESSAGES = [
    ChatMessage(role="system", content="You classify emails."),
    ChatMessage(role="user", content="Classify this email."),
    ChatMessage(role="assistant", content="{}"),
    ChatMessage(role="user", content="Fix it."),
]


def reply(text: str = '{"topic": "receipts", "priority": "low"}', **overrides):
    body = {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": "claude-haiku-5-5",
        "content": [
            {"type": "thinking", "thinking": "", "signature": "sig"},
            {"type": "text", "text": text},
        ],
        "stop_reason": "end_turn",
        "stop_details": None,
        "usage": {"input_tokens": 120, "output_tokens": 30},
    }
    return {**body, **overrides}


def make_client(handler) -> AnthropicClient:
    http_client = httpx.AsyncClient(
        base_url="https://api.anthropic.com", transport=httpx.MockTransport(handler)
    )
    return AnthropicClient(
        api_key="sk-ant-test", model="claude-haiku-5-5", http_client=http_client
    )


async def test_chat_sends_a_messages_request_with_a_strict_output_schema():
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=reply())

    schema = create_classification_model(("receipts", "other")).model_json_schema()
    result = await make_client(handler).chat(
        MESSAGES, temperature=0.1, response_schema=schema
    )

    (request,) = requests
    assert request.method == "POST"
    assert request.url.path == "/v1/messages"
    assert request.headers["x-api-key"] == "sk-ant-test"
    assert request.headers["anthropic-version"]
    payload = json.loads(request.content)
    assert payload["model"] == "claude-haiku-5-5"
    assert payload["system"] == "You classify emails."
    assert [m["role"] for m in payload["messages"]] == ["user", "assistant", "user"]
    assert payload["messages"][0]["content"] == "Classify this email."
    assert "temperature" not in payload
    assert payload["max_tokens"] >= 2048
    output_format = payload["output_config"]["format"]
    assert output_format["type"] == "json_schema"
    assert output_format["schema"]["additionalProperties"] is False
    assert sorted(output_format["schema"]["required"]) == ["priority", "topic"]
    assert "minLength" not in json.dumps(output_format["schema"])

    assert result.content == '{"topic": "receipts", "priority": "low"}'
    assert result.model == "claude-haiku-5-5"
    assert (result.usage.input_tokens, result.usage.output_tokens) == (120, 30)
    assert result.finish_reason == "end_turn"


async def test_chat_without_a_schema_sends_no_output_format():
    def handler(request: httpx.Request) -> httpx.Response:
        assert "format" not in json.loads(request.content).get("output_config", {})
        return httpx.Response(200, json=reply("A summary."))

    result = await make_client(handler).chat(MESSAGES[:2])

    assert result.content == "A summary."


async def test_truncated_output_is_reported_as_length():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, json=reply('{"topic": "rec', stop_reason="max_tokens")
        )

    result = await make_client(handler).chat(MESSAGES[:2])

    assert result.finish_reason == "length"


async def test_refusal_is_an_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=reply("", stop_reason="refusal"))

    with pytest.raises(LLMResponseError):
        await make_client(handler).chat(MESSAGES[:2])


def error(status: int, error_type: str) -> httpx.Response:
    return httpx.Response(
        status,
        json={"type": "error", "error": {"type": error_type, "message": "no"}},
    )


@pytest.mark.parametrize(
    ("response", "expected"),
    [
        (error(401, "authentication_error"), LLMAuthenticationError),
        (error(403, "permission_error"), LLMAuthenticationError),
        (error(404, "not_found_error"), LLMResponseError),
        (error(529, "overloaded_error"), LLMTemporaryError),
        (error(429, "rate_limit_error"), LLMTemporaryError),
        (httpx.Response(200, json={"unexpected": True}), LLMResponseError),
    ],
)
async def test_error_responses_are_mapped(response, expected):
    with pytest.raises(expected):
        await make_client(lambda request: response).chat(MESSAGES[:2])


async def test_transport_failures_are_mapped():
    def timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    def refused(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    with pytest.raises(LLMTimeoutError):
        await make_client(timeout).chat(MESSAGES[:2])
    with pytest.raises(LLMConnectionError):
        await make_client(refused).chat(MESSAGES[:2])


async def test_api_key_never_appears_in_errors():
    with pytest.raises(LLMAuthenticationError) as raised:
        await make_client(lambda request: error(401, "authentication_error")).chat(
            MESSAGES[:2]
        )

    assert "sk-ant-test" not in str(raised.value)
    assert "sk-ant-test" not in repr(raised.value.__cause__)


async def test_structured_generation_parses_and_detects_truncation():
    model = create_classification_model(("receipts", "other"))
    ok = make_client(lambda request: httpx.Response(200, json=reply()))
    cut = make_client(
        lambda request: httpx.Response(
            200, json=reply('{"topic": "rec', stop_reason="max_tokens")
        )
    )

    result = await StructuredLLMClient(ok).generate(MESSAGES[:2], model)

    assert (result.data.topic, result.data.priority) == ("receipts", "low")
    with pytest.raises(LLMOutputTruncatedError):
        await StructuredLLMClient(cut).generate(MESSAGES[:2], model)


async def test_retry_after_is_read_from_a_rate_limit_response():
    limited = httpx.Response(429, headers={"retry-after": "7"}, json={})

    with pytest.raises(LLMTemporaryError) as caught:
        await make_client(lambda request: limited).chat(MESSAGES[:2])
    assert caught.value.retry_after == 7
