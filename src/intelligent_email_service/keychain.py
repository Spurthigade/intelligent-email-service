import asyncio
from typing import Protocol

import keyring
from keyring.errors import PasswordDeleteError

from intelligent_email_service.models.settings import KeyedProvider

SERVICE_NAME = "intelligent-email-service"


class Keychain(Protocol):
    """Secrets such as API keys and the Google refresh token, by entry name."""

    async def get(self, entry: str) -> str | None: ...

    async def set(self, entry: str, value: str) -> None: ...

    async def delete(self, entry: str) -> None:
        """Remove the entry; does nothing if it is absent."""
        ...


class OSKeychain:
    """The OS keychain; calls run in a worker thread so they never block the loop."""

    async def get(self, entry: str) -> str | None:
        return await asyncio.to_thread(keyring.get_password, SERVICE_NAME, entry)

    async def set(self, entry: str, value: str) -> None:
        await asyncio.to_thread(keyring.set_password, SERVICE_NAME, entry, value)

    async def delete(self, entry: str) -> None:
        try:
            await asyncio.to_thread(keyring.delete_password, SERVICE_NAME, entry)
        except PasswordDeleteError:
            pass


class InMemoryKeychain:
    def __init__(self, entries: dict[str, str] | None = None) -> None:
        self.entries: dict[str, str] = dict(entries or {})

    async def get(self, entry: str) -> str | None:
        return self.entries.get(entry)

    async def set(self, entry: str, value: str) -> None:
        self.entries[entry] = value

    async def delete(self, entry: str) -> None:
        self.entries.pop(entry, None)


def api_key_entry(provider: KeyedProvider) -> str:
    return f"{provider}-api-key"
