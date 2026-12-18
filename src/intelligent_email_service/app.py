from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from intelligent_email_service.api import (
    auth,
    conversations,
    digests,
    settings,
    sync,
    topics,
)
from intelligent_email_service.api.deps import AppDeps
from intelligent_email_service.api.local_only import LocalOnlyMiddleware
from intelligent_email_service.services.sync import SyncJobs

__all__ = ["AppDeps", "create_app"]


def create_app(deps: AppDeps) -> FastAPI:
    sync_jobs = SyncJobs(deps.db, deps.mailbox, deps.llm, deps.clock)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        sync_jobs.fail_interrupted()
        yield
        await sync_jobs.stop()

    app = FastAPI(title="Inbox Organizer", lifespan=lifespan)
    app.add_middleware(LocalOnlyMiddleware, frontend_url=deps.frontend_url)
    app.state.deps = deps
    app.state.sync_jobs = sync_jobs
    app.include_router(auth.router)
    app.include_router(topics.router)
    app.include_router(sync.router)
    app.include_router(settings.router)
    app.include_router(conversations.router)
    app.include_router(digests.router)
    return app
