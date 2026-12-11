from datetime import UTC, datetime

import httpx
import uvicorn

from intelligent_email_service.app import AppDeps, create_app
from intelligent_email_service.config import get_settings
from intelligent_email_service.db import connect
from intelligent_email_service.llm.ollama import OllamaClient
from intelligent_email_service.mailbox.fake import FakeMailbox


def now() -> datetime:
    return datetime.now(UTC)


def main() -> None:
    settings = get_settings()
    http_client = httpx.AsyncClient(
        base_url=settings.ollama_base_url,
        timeout=httpx.Timeout(settings.ollama_timeout_seconds, connect=5.0),
    )
    deps = AppDeps(
        db=connect(str(settings.database_path)),
        # Replaced by the Gmail Mailbox once sign-in exists (#9, #10).
        mailbox=FakeMailbox(address="me@localhost", clock=now),
        llm=OllamaClient(settings=settings, http_client=http_client),
        clock=now,
    )
    uvicorn.run(create_app(deps), host=settings.host, port=settings.port)


if __name__ == "__main__":
    main()
