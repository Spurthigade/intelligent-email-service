from datetime import UTC, datetime

import httpx
import uvicorn

from intelligent_email_service.app import AppDeps, create_app
from intelligent_email_service.auth.google import (
    GoogleOAuthClient,
    load_client_credentials,
)
from intelligent_email_service.auth.secrets import KeyringSecretStore
from intelligent_email_service.auth.session import AuthSession
from intelligent_email_service.config import Settings, get_settings
from intelligent_email_service.db import connect
from intelligent_email_service.llm.ollama import OllamaClient
from intelligent_email_service.mailbox.fake import FakeMailbox


def now() -> datetime:
    return datetime.now(UTC)


def build_auth(settings: Settings) -> AuthSession:
    credentials = load_client_credentials(settings.google_client_file)
    google = (
        GoogleOAuthClient(credentials, httpx.AsyncClient(timeout=30))
        if credentials
        else None
    )
    return AuthSession(
        KeyringSecretStore(),
        google,
        redirect_uri=f"http://{settings.host}:{settings.port}/auth/callback",
        clock=now,
    )


def main() -> None:
    settings = get_settings()
    http_client = httpx.AsyncClient(
        base_url=settings.ollama_base_url,
        timeout=httpx.Timeout(settings.ollama_timeout_seconds, connect=5.0),
    )
    deps = AppDeps(
        db=connect(str(settings.database_path)),
        # Replaced by the Gmail Mailbox in #10.
        mailbox=FakeMailbox(address="me@localhost", clock=now),
        llm=OllamaClient(settings=settings, http_client=http_client),
        clock=now,
        auth=build_auth(settings),
        frontend_url=settings.frontend_url,
    )
    uvicorn.run(create_app(deps), host=settings.host, port=settings.port)


if __name__ == "__main__":
    main()
