from datetime import UTC, datetime

import httpx
import uvicorn

from intelligent_email_service.app import AppDeps, create_app
from intelligent_email_service.auth.google import (
    GoogleOAuthClient,
    load_client_credentials,
)
from intelligent_email_service.auth.session import AuthSession
from intelligent_email_service.config import Settings, get_settings
from intelligent_email_service.db import connect
from intelligent_email_service.keychain import Keychain, OSKeychain
from intelligent_email_service.llm.active import ActiveModelClient, ProviderHttpClients
from intelligent_email_service.llm.anthropic import ANTHROPIC_BASE_URL
from intelligent_email_service.llm.openai import OPENAI_BASE_URL
from intelligent_email_service.llm.retrying import RetryingLLMClient
from intelligent_email_service.mailbox.gmail import GMAIL_BASE_URL, GmailMailbox
from intelligent_email_service.models.settings import ModelSettings
from intelligent_email_service.store.settings import get_model_settings

# An open browser tab keeps its Sync event stream open, so don't wait for it.
SHUTDOWN_SECONDS = 3


def now() -> datetime:
    return datetime.now(UTC)


def build_auth(settings: Settings, keychain: Keychain) -> AuthSession:
    credentials = load_client_credentials(settings.google_client_file)
    google = (
        GoogleOAuthClient(credentials, httpx.AsyncClient(timeout=30))
        if credentials
        else None
    )
    return AuthSession(
        keychain,
        google,
        redirect_uri=f"http://{settings.host}:{settings.port}/auth/callback",
        clock=now,
    )


def main() -> None:
    settings = get_settings()
    db = connect(str(settings.database_path))
    keychain = OSKeychain()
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
    auth = build_auth(settings, keychain)
    gmail = httpx.AsyncClient(base_url=GMAIL_BASE_URL, timeout=30)
    active_model = ActiveModelClient(
        lambda: get_model_settings(db) or default_model, keychain, http, settings
    )
    deps = AppDeps(
        db=db,
        mailbox=GmailMailbox(auth, gmail),
        llm=RetryingLLMClient(active_model),
        clock=now,
        keychain=keychain,
        default_model=default_model,
        model_problem=active_model.problem,
        auth=auth,
        frontend_url=settings.frontend_url,
    )
    uvicorn.run(
        create_app(deps),
        host=settings.host,
        port=settings.port,
        timeout_graceful_shutdown=SHUTDOWN_SECONDS,
    )


if __name__ == "__main__":
    main()
