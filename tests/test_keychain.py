import threading

import keyring
import pytest
from keyring.backend import KeyringBackend
from keyring.errors import PasswordDeleteError

from intelligent_email_service.auth.session import REFRESH_TOKEN_KEY
from intelligent_email_service.keychain import OSKeychain, api_key_entry


class MemoryKeyring(KeyringBackend):
    priority = 1

    def __init__(self) -> None:
        self.passwords: dict[tuple[str, str], str] = {}
        self.threads: set[int] = set()

    def get_password(self, service: str, username: str) -> str | None:
        self.threads.add(threading.get_ident())
        return self.passwords.get((service, username))

    def set_password(self, service: str, username: str, password: str) -> None:
        self.threads.add(threading.get_ident())
        self.passwords[(service, username)] = password

    def delete_password(self, service: str, username: str) -> None:
        self.threads.add(threading.get_ident())
        if self.passwords.pop((service, username), None) is None:
            raise PasswordDeleteError(username)


@pytest.fixture
def os_keychain():
    previous = keyring.get_keyring()
    backend = MemoryKeyring()
    keyring.set_keyring(backend)
    yield backend
    keyring.set_keyring(previous)


async def test_entries_keep_their_names_in_the_os_keychain(os_keychain):
    keychain = OSKeychain()

    await keychain.set(api_key_entry("anthropic"), "sk-ant")
    await keychain.set(REFRESH_TOKEN_KEY, "refresh-1")

    assert await keychain.get(api_key_entry("anthropic")) == "sk-ant"
    assert await keychain.get(api_key_entry("openai")) is None
    assert os_keychain.passwords == {
        ("intelligent-email-service", "anthropic-api-key"): "sk-ant",
        ("intelligent-email-service", "google_refresh_token"): "refresh-1",
    }


async def test_deleting_an_absent_entry_does_nothing(os_keychain):
    keychain = OSKeychain()
    await keychain.set(REFRESH_TOKEN_KEY, "refresh-1")

    await keychain.delete(REFRESH_TOKEN_KEY)
    await keychain.delete(REFRESH_TOKEN_KEY)

    assert await keychain.get(REFRESH_TOKEN_KEY) is None


async def test_os_keychain_calls_run_off_the_event_loop_thread(os_keychain):
    keychain = OSKeychain()

    await keychain.set(REFRESH_TOKEN_KEY, "refresh-1")
    await keychain.get(REFRESH_TOKEN_KEY)
    await keychain.delete(REFRESH_TOKEN_KEY)

    assert threading.get_ident() not in os_keychain.threads
