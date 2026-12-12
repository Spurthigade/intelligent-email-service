from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from sqlite3 import Connection
from typing import Annotated

from fastapi import Depends, Request

from intelligent_email_service.keychain import KeyStore
from intelligent_email_service.llm.base import LLMClient
from intelligent_email_service.mailbox.base import Mailbox
from intelligent_email_service.models.settings import ModelSettings


@dataclass
class AppDeps:
    db: Connection
    mailbox: Mailbox
    llm: LLMClient
    clock: Callable[[], datetime]
    keys: KeyStore
    default_model: ModelSettings


def _get_deps(request: Request) -> AppDeps:
    return request.app.state.deps


Deps = Annotated[AppDeps, Depends(_get_deps)]
