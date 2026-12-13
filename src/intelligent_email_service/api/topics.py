from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, StrictBool

from intelligent_email_service.api.deps import Deps
from intelligent_email_service.models.classification import Topic
from intelligent_email_service.store import topics as store
from intelligent_email_service.store.conversations import (
    ConversationRow,
    ConversationSort,
    list_conversations,
)
from intelligent_email_service.store.topics import TopicExistsError, TopicSummary

router = APIRouter()


class TopicUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    auto_trash: StrictBool


@router.get("/topics")
async def get_topics(deps: Deps) -> list[TopicSummary]:
    return store.list_topics(deps.db)


@router.get("/topics/{name}/conversations")
async def get_conversations(
    name: str, deps: Deps, sort: ConversationSort = "priority"
) -> list[ConversationRow]:
    _require(deps, name)
    return list_conversations(deps.db, name, sort)


@router.post("/topics", status_code=201)
async def create_topic(topic: Topic, deps: Deps) -> TopicSummary:
    try:
        store.create_topic(deps.db, topic, created_at=deps.clock())
    except TopicExistsError:
        raise HTTPException(
            409, f"A Topic named '{topic.name}' already exists."
        ) from None
    return _require(deps, topic.name)


@router.patch("/topics/{name}")
async def update_topic(name: str, update: TopicUpdate, deps: Deps) -> TopicSummary:
    store.set_auto_trash(deps.db, name, update.auto_trash)
    return _require(deps, name)


def _require(deps: Deps, name: str) -> TopicSummary:
    topic = store.get_topic(deps.db, name)
    if topic is None:
        raise HTTPException(404, f"Topic '{name}' not found.")
    return topic
