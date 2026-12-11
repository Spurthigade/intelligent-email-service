from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from intelligent_email_service.app import AppDeps, create_app
from intelligent_email_service.db import connect
from intelligent_email_service.keychain import InMemoryKeyStore
from intelligent_email_service.llm.fake import FakeLLMClient
from intelligent_email_service.mailbox.fake import FakeMailbox
from intelligent_email_service.models.settings import ModelSettings
from tests.support import FakeClock


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def mailbox(clock: FakeClock) -> FakeMailbox:
    return FakeMailbox(address="me@example.com", clock=clock)


@pytest.fixture
def llm() -> FakeLLMClient:
    return FakeLLMClient()


@pytest.fixture
def keys() -> InMemoryKeyStore:
    return InMemoryKeyStore()


@pytest.fixture
def deps(
    mailbox: FakeMailbox, llm: FakeLLMClient, clock: FakeClock, keys: InMemoryKeyStore
) -> AppDeps:
    return AppDeps(
        db=connect(":memory:"),
        mailbox=mailbox,
        llm=llm,
        clock=clock,
        keys=keys,
        default_model=ModelSettings(provider="ollama", model="qwen2.5:7b"),
    )


@pytest.fixture
def client(deps: AppDeps) -> Iterator[TestClient]:
    with TestClient(create_app(deps)) as test_client:
        yield test_client
