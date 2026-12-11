from typing import Protocol

import keyring

from intelligent_email_service.models.settings import KeyedProvider

SERVICE_NAME = "intelligent-email-service"


class KeyStore(Protocol):
    def get_api_key(self, provider: KeyedProvider) -> str | None: ...

    def set_api_key(self, provider: KeyedProvider, api_key: str) -> None: ...


class KeyringKeyStore:
    """API keys in the OS keychain, one entry per provider."""

    def get_api_key(self, provider: KeyedProvider) -> str | None:
        return keyring.get_password(SERVICE_NAME, _username(provider))

    def set_api_key(self, provider: KeyedProvider, api_key: str) -> None:
        keyring.set_password(SERVICE_NAME, _username(provider), api_key)


class InMemoryKeyStore:
    def __init__(self) -> None:
        self._keys: dict[str, str] = {}

    def get_api_key(self, provider: KeyedProvider) -> str | None:
        return self._keys.get(provider)

    def set_api_key(self, provider: KeyedProvider, api_key: str) -> None:
        self._keys[provider] = api_key


def _username(provider: KeyedProvider) -> str:
    return f"{provider}-api-key"
