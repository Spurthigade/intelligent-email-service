import keyring
import pytest
from keyring.backend import KeyringBackend

from intelligent_email_service.keychain import KeyringKeyStore


class MemoryKeyring(KeyringBackend):
    priority = 1

    def __init__(self) -> None:
        self.passwords: dict[tuple[str, str], str] = {}

    def get_password(self, service: str, username: str) -> str | None:
        return self.passwords.get((service, username))

    def set_password(self, service: str, username: str, password: str) -> None:
        self.passwords[(service, username)] = password

    def delete_password(self, service: str, username: str) -> None:
        del self.passwords[(service, username)]


@pytest.fixture
def os_keychain():
    previous = keyring.get_keyring()
    backend = MemoryKeyring()
    keyring.set_keyring(backend)
    yield backend
    keyring.set_keyring(previous)


def test_api_keys_are_kept_per_provider_in_the_os_keychain(os_keychain):
    store = KeyringKeyStore()

    store.set_api_key("anthropic", "sk-ant")

    assert store.get_api_key("anthropic") == "sk-ant"
    assert store.get_api_key("openai") is None
    assert list(os_keychain.passwords.values()) == ["sk-ant"]
    assert {service for service, _ in os_keychain.passwords} == {
        "intelligent-email-service"
    }
