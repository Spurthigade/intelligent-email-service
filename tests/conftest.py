from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from intelligent_email_service.app import AppDeps, create_app
from intelligent_email_service.auth.secrets import InMemorySecretStore
from intelligent_email_service.auth.session import AuthSession
from intelligent_email_service.db import connect
from intelligent_email_service.llm.fake import FakeLLMClient
from intelligent_email_service.mailbox.fake import FakeMailbox
from tests.fake_google import FakeGoogle, make_auth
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
def secrets() -> InMemorySecretStore:
    return InMemorySecretStore()


@pytest.fixture
def google() -> FakeGoogle:
    return FakeGoogle()


@pytest.fixture
def auth(
    secrets: InMemorySecretStore, google: FakeGoogle, clock: FakeClock
) -> AuthSession:
    return make_auth(secrets, google, clock)


@pytest.fixture
def deps(
    mailbox: FakeMailbox, llm: FakeLLMClient, clock: FakeClock, auth: AuthSession
) -> AppDeps:
    return AppDeps(
        db=connect(":memory:"), mailbox=mailbox, llm=llm, clock=clock, auth=auth
    )


@pytest.fixture
def client(deps: AppDeps) -> Iterator[TestClient]:
    with TestClient(create_app(deps)) as test_client:
        yield test_client
