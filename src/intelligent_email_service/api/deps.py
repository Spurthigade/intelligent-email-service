from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime
from sqlite3 import Connection
from typing import Annotated

from fastapi import Depends, Request

from intelligent_email_service.auth.session import AuthSession
from intelligent_email_service.keychain import Keychain
from intelligent_email_service.llm.base import LLMClient
from intelligent_email_service.mailbox.base import Mailbox
from intelligent_email_service.models.settings import ModelSettings
from intelligent_email_service.services.conversations import ConversationMemory
from intelligent_email_service.store.settings import get_model_settings


async def _no_problem() -> str | None:
    return None


@dataclass
class AppDeps:
    db: Connection
    mailbox: Mailbox
    llm: LLMClient
    clock: Callable[[], datetime]
    keychain: Keychain
    default_model: ModelSettings
    auth: AuthSession
    model_problem: Callable[[], Awaitable[str | None]] = _no_problem
    frontend_url: str = "http://localhost:5173"
    memory: ConversationMemory = field(default_factory=ConversationMemory)

    def active_model(self) -> ModelSettings:
        return get_model_settings(self.db) or self.default_model


def _get_deps(request: Request) -> AppDeps:
    return request.app.state.deps


Deps = Annotated[AppDeps, Depends(_get_deps)]
