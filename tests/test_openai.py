import json

import httpx
import pytest

from intelligent_email_service.llm.exceptions import (
    LLMAuthenticationError,
    LLMConnectionError,
    LLMOutputTruncatedError,
    LLMResponseError,
    LLMTimeoutError,
)
from intelligent_email_service.llm.openai import OpenAIClient
from intelligent_email_service.llm.structured import StructuredLLMClient
from intelligent_email_service.models.dynamic import create_classification_model
from intelligent_email_service.models.llm import ChatMessage

MESSAGES = [
    ChatMessage(role="system", content="You classify emails."),
    ChatMessage(role="user", content="Classify this email."),
]


def completion(
    content: str | None = '{"topic": "receipts", "priority": "low"}',
    finish_reason: str = "stop",
    refusal: str | None = None,
):
    return {
        "id": "chatcmpl-1",
        "object": "chat.completion",
        "created": 0,
        "model": "gpt-6-luna-2026-11-01",
        "choices": [
            {
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": content,
                    "refusal": refusal,
                },
                "finish_reason": finish_reason,
            }
        ],
        "usage": {"prompt_tokens": 90, "completion_tokens": 20, "total_tokens": 110},
    }


def make_client(handler) -> OpenAIClient:
    http_client = httpx.AsyncClient(
        base_url="https://api.openai.com", transport=httpx.MockTransport(handler)
    )
    return OpenAIClient(
        api_key="sk-openai-test", model="gpt-6-luna", http_client=http_client
    )


async def test_chat_sends_a_chat_completion_with_a_strict_json_schema():
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=completion())

    schema = create_classification_model(("receipts", "other")).model_json_schema()
    result = await make_client(handler).chat(
        MESSAGES, temperature=0.1, response_schema=schema
    )

    (request,) = requests
    assert request.method == "POST"
    assert request.url.path == "/v1/chat/completions"
    assert request.headers["authorization"] == "Bearer sk-openai-test"
    payload = json.loads(request.content)
    assert payload["model"] == "gpt-6-luna"
    assert payload["messages"] == [
        {"role": "developer", "content": "You classify emails."},
        {"role": "user", "content": "Classify this email."},
    ]
    assert "temperature" not in payload
    assert payload["max_completion_tokens"] >= 2048
    response_format = payload["response_format"]
    assert response_format["type"] == "json_schema"
    assert response_format["json_schema"]["strict"] is True
    assert response_format["json_schema"]["name"]
    strict_schema = response_format["json_schema"]["schema"]
    assert strict_schema["additionalProperties"] is False
    assert sorted(strict_schema["required"]) == ["priority", "topic"]

    assert result.content == '{"topic": "receipts", "priority": "low"}'
    assert result.model == "gpt-6-luna-2026-11-01"
    assert (result.usage.input_tokens, result.usage.output_tokens) == (90, 20)
    assert result.finish_reason == "stop"


async def test_chat_without_a_schema_sends_no_response_format():
    def handler(request: httpx.Request) -> httpx.Response:
        assert "response_format" not in json.loads(request.content)
        return httpx.Response(200, json=completion("A summary."))

    assert (await make_client(handler).chat(MESSAGES)).content == "A summary."


async def test_truncated_output_is_reported_as_length():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=completion('{"to', finish_reason="length"))

    assert (await make_client(handler).chat(MESSAGES)).finish_reason == "length"


async def test_refusal_is_an_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=completion(None, refusal="I can't help."))

    with pytest.raises(LLMResponseError):
        await make_client(handler).chat(MESSAGES)


def error(status: int, error_type: str) -> httpx.Response:
    return httpx.Response(
        status, json={"error": {"message": "no", "type": error_type, "code": None}}
    )


@pytest.mark.parametrize(
    ("response", "expected"),
    [
        (error(401, "invalid_request_error"), LLMAuthenticationError),
        (error(404, "invalid_request_error"), LLMResponseError),
        (error(429, "insufficient_quota"), LLMResponseError),
        (error(503, "service_unavailable_error"), LLMResponseError),
        (httpx.Response(200, json={"choices": []}), LLMResponseError),
    ],
)
async def test_error_responses_are_mapped(response, expected):
    with pytest.raises(expected):
        await make_client(lambda request: response).chat(MESSAGES)


async def test_transport_failures_are_mapped():
    def timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    def refused(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    with pytest.raises(LLMTimeoutError):
        await make_client(timeout).chat(MESSAGES)
    with pytest.raises(LLMConnectionError):
        await make_client(refused).chat(MESSAGES)


async def test_structured_generation_parses_and_detects_truncation():
    model = create_classification_model(("receipts", "other"))
    ok = make_client(lambda request: httpx.Response(200, json=completion()))
    cut = make_client(
        lambda request: httpx.Response(
            200, json=completion('{"to', finish_reason="length")
        )
    )

    result = await StructuredLLMClient(ok).generate(MESSAGES, model)

    assert (result.data.topic, result.data.priority) == ("receipts", "low")
    with pytest.raises(LLMOutputTruncatedError):
        await StructuredLLMClient(cut).generate(MESSAGES, model)
