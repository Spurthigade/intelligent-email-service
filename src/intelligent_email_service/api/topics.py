from fastapi import APIRouter

from intelligent_email_service.api.deps import Deps
from intelligent_email_service.store.topics import TopicSummary, list_topics

router = APIRouter()


@router.get("/topics")
async def get_topics(deps: Deps) -> list[TopicSummary]:
    return list_topics(deps.db)
