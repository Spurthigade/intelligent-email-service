import json

import httpx
import pytest

from intelligent_email_service.config import Settings
from intelligent_email_service.keychain import InMemoryKeyStore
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
def keys() -> InMemoryKeyStore:
    store = InMemoryKeyStore()
    store.set_api_key("anthropic", "sk-ant")
    store.set_api_key("openai", "sk-oai")
    return store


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


async def test_missing_api_key_is_an_authentication_error(http, requests):
    active = ModelSettings(provider="anthropic", model="claude-haiku-5-5")
    client = ActiveModelClient(
        lambda: active, InMemoryKeyStore(), http, Settings(_env_file=None)
    )

    with pytest.raises(LLMAuthenticationError):
        await client.chat(MESSAGES)
    assert requests == []
