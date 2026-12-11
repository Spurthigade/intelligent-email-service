from datetime import UTC, datetime

import httpx
import uvicorn

from intelligent_email_service.app import AppDeps, create_app
from intelligent_email_service.config import get_settings
from intelligent_email_service.db import connect
from intelligent_email_service.keychain import KeyringKeyStore
from intelligent_email_service.llm.active import ActiveModelClient, ProviderHttpClients
from intelligent_email_service.llm.anthropic import ANTHROPIC_BASE_URL
from intelligent_email_service.llm.openai import OPENAI_BASE_URL
from intelligent_email_service.mailbox.fake import FakeMailbox
from intelligent_email_service.models.settings import ModelSettings
from intelligent_email_service.store.settings import get_model_settings


def now() -> datetime:
    return datetime.now(UTC)


def main() -> None:
    settings = get_settings()
    db = connect(str(settings.database_path))
    keys = KeyringKeyStore()
    default_model = ModelSettings(provider="ollama", model=settings.ollama_model)
    cloud_timeout = httpx.Timeout(settings.llm_cloud_timeout_seconds, connect=10.0)
    http = ProviderHttpClients(
        ollama=httpx.AsyncClient(
            base_url=settings.ollama_base_url,
            timeout=httpx.Timeout(settings.ollama_timeout_seconds, connect=5.0),
        ),
        anthropic=httpx.AsyncClient(base_url=ANTHROPIC_BASE_URL, timeout=cloud_timeout),
        openai=httpx.AsyncClient(base_url=OPENAI_BASE_URL, timeout=cloud_timeout),
    )
    deps = AppDeps(
        db=db,
        # Replaced by the Gmail Mailbox once sign-in exists (#9, #10).
        mailbox=FakeMailbox(address="me@localhost", clock=now),
        llm=ActiveModelClient(
            lambda: get_model_settings(db) or default_model, keys, http, settings
        ),
        clock=now,
        keys=keys,
        default_model=default_model,
    )
    uvicorn.run(create_app(deps), host=settings.host, port=settings.port)


if __name__ == "__main__":
    main()
