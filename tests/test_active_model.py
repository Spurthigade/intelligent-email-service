import asyncio
import json

import httpx
import pytest

from intelligent_email_service.config import Settings
from intelligent_email_service.keychain import InMemoryKeychain
from intelligent_email_service.llm.active import ActiveModelClient, ProviderHttpClients
from intelligent_email_service.llm.exceptions import LLMAuthenticationError
from intelligent_email_service.models.llm import ChatMessage
from intelligent_email_service.models.settings import ModelSettings

MESSAGES = [
    ChatMessage(role="system", content="Summarize."),
    ChatMessage(role="user", content="Hello"),
]

CANNED = {
    "/api/chat": {
        "model": "llama3.1:8b",
        "message": {"role": "assistant", "content": "from ollama"},
        "done": True,
        "done_reason": "stop",
        "prompt_eval_count": 1,
        "eval_count": 1,
    },
    "/v1/messages": {
        "model": "claude-haiku-5-5",
        "content": [{"type": "text", "text": "from anthropic"}],
        "stop_reason": "end_turn",
        "usage": {"input_tokens": 1, "output_tokens": 1},
    },
    "/v1/chat/completions": {
        "model": "gpt-6-luna",
        "choices": [{"message": {"content": "from openai"}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 1, "completion_tokens": 1},
    },
}


@pytest.fixture
def requests() -> list[httpx.Request]:
    return []


@pytest.fixture
def http(requests) -> ProviderHttpClients:
    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=CANNED[request.url.path])

    def client(base_url: str) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            base_url=base_url, transport=httpx.MockTransport(handler)
        )

    return ProviderHttpClients(
        ollama=client("http://ollama"),
        anthropic=client("https://anthropic"),
        openai=client("https://openai"),
    )


@pytest.fixture
def keys() -> InMemoryKeychain:
    return InMemoryKeychain({"anthropic-api-key": "sk-ant", "openai-api-key": "sk-oai"})


@pytest.mark.parametrize(
    ("active", "content", "auth_header"),
    [
        (ModelSettings(provider="ollama", model="llama3.1:8b"), "from ollama", None),
        (
            ModelSettings(provider="anthropic", model="claude-haiku-5-5"),
            "from anthropic",
            ("x-api-key", "sk-ant"),
        ),
        (
            ModelSettings(provider="openai", model="gpt-6-luna"),
            "from openai",
            ("authorization", "Bearer sk-oai"),
        ),
    ],
)
async def test_each_call_goes_to_the_active_provider_and_model(
    http, keys, requests, active, content, auth_header
):
    client = ActiveModelClient(lambda: active, keys, http, Settings(_env_file=None))

    result = await client.chat(MESSAGES)

    assert result.content == content
    (request,) = requests
    assert json.loads(request.content)["model"] == active.model
    if auth_header:
        name, value = auth_header
        assert request.headers[name] == value


async def test_switching_the_active_model_applies_to_the_next_call(
    http, keys, requests
):
    active = ModelSettings(provider="ollama", model="llama3.1:8b")
    client = ActiveModelClient(lambda: active, keys, http, Settings(_env_file=None))

    await client.chat(MESSAGES)
    active = ModelSettings(provider="openai", model="gpt-6-luna")
    result = await client.chat(MESSAGES)

    assert result.content == "from openai"
    assert [r.url.path for r in requests] == ["/api/chat", "/v1/chat/completions"]


async def test_ollama_models_answer_without_thinking_first(http, keys, requests):
    active = ModelSettings(provider="ollama", model="gemma4:12b")
    client = ActiveModelClient(lambda: active, keys, http, Settings(_env_file=None))

    await client.chat(MESSAGES)

    (request,) = requests
    assert json.loads(request.content)["think"] is False


async def test_missing_api_key_is_an_authentication_error(http, requests):
    active = ModelSettings(provider="anthropic", model="claude-haiku-5-5")
    client = ActiveModelClient(
        lambda: active, InMemoryKeychain(), http, Settings(_env_file=None)
    )

    with pytest.raises(LLMAuthenticationError):
        await client.chat(MESSAGES)
    assert requests == []


async def test_ollama_calls_wait_their_turn_instead_of_queueing_inside_ollama(keys):
    in_flight, most_in_flight = 0, 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal in_flight, most_in_flight
        in_flight += 1
        most_in_flight = max(most_in_flight, in_flight)
        await asyncio.sleep(0.01)
        in_flight -= 1
        return httpx.Response(200, json=CANNED["/api/chat"])

    ollama = httpx.AsyncClient(
        base_url="http://ollama", transport=httpx.MockTransport(handler)
    )
    unused = httpx.AsyncClient()
    llm = ActiveModelClient(
        lambda: ModelSettings(provider="ollama", model="llama3.1:8b"),
        keys,
        ProviderHttpClients(ollama=ollama, anthropic=unused, openai=unused),
        Settings(),
    )

    await asyncio.gather(*(llm.chat(MESSAGES) for _ in range(4)))

    assert most_in_flight == 1


def ollama_answering(handler) -> ProviderHttpClients:
    client = httpx.AsyncClient(
        base_url="http://ollama", transport=httpx.MockTransport(handler)
    )
    return ProviderHttpClients(ollama=client, anthropic=client, openai=client)


async def problem_with(active: ModelSettings, http, keychain=None) -> str | None:
    client = ActiveModelClient(
        lambda: active, keychain or InMemoryKeychain(), http, Settings(_env_file=None)
    )
    return await client.problem()


async def test_problem_says_how_to_download_a_missing_ollama_model():
    gemma = ModelSettings(provider="ollama", model="gemma4:12b")

    def installed(request: httpx.Request) -> httpx.Response:
        assert json.loads(request.content) == {"model": "gemma4:12b"}
        return httpx.Response(200, json={})

    def unreachable(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    missing = ollama_answering(lambda _: httpx.Response(404, json={"error": "no"}))

    assert await problem_with(gemma, ollama_answering(installed)) is None
    assert "ollama pull gemma4:12b" in await problem_with(gemma, missing)
    assert "isn't running" in await problem_with(gemma, ollama_answering(unreachable))


async def test_problem_for_a_paid_provider_is_a_missing_api_key(http, keys):
    claude = ModelSettings(provider="anthropic", model="claude-haiku-5-5")

    assert await problem_with(claude, http, keys) is None
    assert "No API key" in await problem_with(claude, http)
