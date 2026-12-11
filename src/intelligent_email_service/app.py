from fastapi import FastAPI

from intelligent_email_service.api import settings, topics
from intelligent_email_service.api.deps import AppDeps

__all__ = ["AppDeps", "create_app"]


def create_app(deps: AppDeps) -> FastAPI:
    app = FastAPI(title="Inbox Organizer")
    app.state.deps = deps
    app.include_router(topics.router)
    app.include_router(settings.router)
    return app
