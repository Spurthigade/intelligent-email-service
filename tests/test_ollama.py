import json
from typing import Annotated

import httpx
import pytest
from pydantic import BaseModel, Field, StringConstraints

from intelligent_email_service.config import Settings
from intelligent_email_service.llm.exceptions import (
    LLMConnectionError,
    LLMResponseError,
    LLMStructuredOutputError,
    LLMTimeoutError,
)
from intelligent_email_service.llm.ollama import OllamaClient
from intelligent_email_service.llm.structured import StructuredLLMClient
from intelligent_email_service.models.llm import ChatMessage


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None,
        ollama_base_url="http://localhost:11434",
        ollama_model="qwen2.5:7b",
        llm_context_window=4096,
        llm_max_output_tokens=512,
    )


@pytest.fixture
def messages() -> list[ChatMessage]:
    return [
        ChatMessage(
            role="system",
            content="You are an email assistant.",
        ),
        ChatMessage(
            role="user",
            content="Summarize this email.",
        ),
    ]


async def test_successful_chat(settings, messages):

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert request.url.path == "/api/chat"

        payload = json.loads(request.content)

        assert payload["model"] == "qwen2.5:7b"
        assert payload["stream"] is False
        assert payload["options"]["temperature"] == 0.2

        assert payload["messages"][0]["role"] == "system"
        assert payload["messages"][1]["role"] == "user"

        return httpx.Response(
            200,
            json={
                "model": "qwen2.5:7b",
                "message": {
                    "role": "assistant",
                    "content": "This is a test summary.",
                },
                "done": True,
                "done_reason": "stop",
                "prompt_eval_count": 100,
                "eval_count": 25,
                "load_duration": 100_000_000,
                "prompt_eval_duration": 200_000_000,
                "eval_duration": 500_000_000,
            },
        )

    transport = httpx.MockTransport(handler)

    async with httpx.AsyncClient(
        base_url=settings.ollama_base_url,
        transport=transport,
    ) as http_client:
        client = OllamaClient(settings, http_client)

        result = await client.chat(messages)

    assert result.content == "This is a test summary."
    assert result.usage.input_tokens == 100
    assert result.usage.output_tokens == 25
    assert result.usage.total_tokens == 125
    assert result.generation_duration_ms == 500
    assert result.finish_reason == "stop"
    assert result.latency_ms >= 0


async def test_connection_error(settings, messages):

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(
            "Connection refused",
            request=request,
        )

    async with httpx.AsyncClient(
        base_url=settings.ollama_base_url,
        transport=httpx.MockTransport(handler),
    ) as http_client:
        client = OllamaClient(settings, http_client)

        with pytest.raises(LLMConnectionError):
            await client.chat(messages)


async def test_timeout(settings, messages):

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout(
            "Request timed out",
            request=request,
        )

    async with httpx.AsyncClient(
        base_url=settings.ollama_base_url,
        transport=httpx.MockTransport(handler),
    ) as http_client:
        client = OllamaClient(settings, http_client)

        with pytest.raises(LLMTimeoutError):
            await client.chat(messages)


async def test_http_error(settings, messages):

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            404,
            json={"error": "Model not found"},
        )

    async with httpx.AsyncClient(
        base_url=settings.ollama_base_url,
        transport=httpx.MockTransport(handler),
    ) as http_client:
        client = OllamaClient(settings, http_client)

        with pytest.raises(LLMResponseError):
            await client.chat(messages)


async def test_invalid_response(settings, messages):

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"unexpected": "response"},
        )

    async with httpx.AsyncClient(
        base_url=settings.ollama_base_url,
        transport=httpx.MockTransport(handler),
    ) as http_client:
        client = OllamaClient(settings, http_client)

        with pytest.raises(LLMResponseError):
            await client.chat(messages)


@pytest.mark.parametrize(("think", "sent"), [(None, "absent"), (False, False)])
async def test_think_is_sent_only_when_set(settings, messages, think, sent):
    payloads = []

    def handler(request: httpx.Request) -> httpx.Response:
        payloads.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "model": "qwen2.5:7b",
                "message": {"role": "assistant", "content": "ok"},
                "done": True,
                "prompt_eval_count": 1,
                "eval_count": 1,
            },
        )

    async with httpx.AsyncClient(
        base_url=settings.ollama_base_url, transport=httpx.MockTransport(handler)
    ) as http_client:
        await OllamaClient(settings, http_client, think=think).chat(messages)

    assert payloads[0].get("think", "absent") == sent


def _ok(content: str):
    def handler(request: httpx.Request) -> httpx.Response:
        handler.payloads.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "model": "qwen2.5:7b",
                "message": {"role": "assistant", "content": content},
                "done": True,
                "prompt_eval_count": 1,
                "eval_count": 1,
            },
        )

    handler.payloads = []
    return handler


class Draft(BaseModel):
    draft: str = Field(min_length=1, max_length=20)
    maxLength: int
    notes: list[Annotated[str, StringConstraints(min_length=1)]]


async def test_format_has_no_string_length_limits(settings, messages):
    handler = _ok('{"draft": "Hi,\\n\\nAlex", "maxLength": 1, "notes": ["a"]}')
    async with httpx.AsyncClient(
        base_url=settings.ollama_base_url, transport=httpx.MockTransport(handler)
    ) as http_client:
        client = StructuredLLMClient(OllamaClient(settings, http_client))
        result = await client.generate(messages, Draft)

    sent = handler.payloads[0]["format"]
    assert sent["properties"]["draft"] == {"title": "Draft", "type": "string"}
    assert sent["properties"]["notes"]["items"] == {"type": "string"}
    assert sent["properties"]["maxLength"]["type"] == "integer"
    assert sent["required"] == ["draft", "maxLength", "notes"]
    assert result.data.draft == "Hi,\n\nAlex"


@pytest.mark.parametrize("draft", ["", "x" * 21])
async def test_length_limits_are_still_validated(settings, messages, draft):
    handler = _ok(json.dumps({"draft": draft, "maxLength": 1, "notes": ["a"]}))
    async with httpx.AsyncClient(
        base_url=settings.ollama_base_url, transport=httpx.MockTransport(handler)
    ) as http_client:
        client = StructuredLLMClient(OllamaClient(settings, http_client), max_retries=0)
        with pytest.raises(LLMStructuredOutputError):
            await client.generate(messages, Draft)
