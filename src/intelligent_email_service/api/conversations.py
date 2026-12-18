from collections.abc import Iterator
from contextlib import contextmanager
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from intelligent_email_service.api.deps import Deps
from intelligent_email_service.mailbox.base import (
    ConversationNotFoundError,
    MailboxAuthError,
    MailboxError,
)
from intelligent_email_service.models.email import Recipients, parse_addresses
from intelligent_email_service.models.llm import ChatMessage
from intelligent_email_service.services.conversations import (
    Assistance,
    ModelError,
    OpenedConversation,
    Revision,
    SavedDraft,
    assist,
    open_conversation,
    revise_draft,
)

router = APIRouter()


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class RevisionRequest(BaseModel):
    history: list[ChatTurn] = Field(default_factory=list)
    draft: str
    instruction: str = Field(min_length=1)


class ReplyRequest(BaseModel):
    body: str = Field(min_length=1)
    to: str
    cc: str = ""


@contextmanager
def mailbox_errors(action: str) -> Iterator[None]:
    try:
        yield
    except ConversationNotFoundError:
        raise HTTPException(
            404, "This Conversation is no longer in the Mailbox."
        ) from None
    except MailboxAuthError as exc:
        raise HTTPException(401, str(exc)) from None
    except MailboxError as exc:
        raise HTTPException(502, f"Couldn't {action}: {exc}") from None


@router.get("/conversations/{conversation_id}")
async def get_conversation(conversation_id: str, deps: Deps) -> OpenedConversation:
    with mailbox_errors("open the Conversation"):
        return await open_conversation(
            deps.db,
            deps.mailbox,
            deps.memory,
            deps.active_model(),
            conversation_id,
        )


@router.post("/conversations/{conversation_id}/assistance")
async def post_assistance(conversation_id: str, deps: Deps) -> Assistance:
    with mailbox_errors("open the Conversation"):
        try:
            return await assist(
                deps.mailbox,
                deps.llm,
                deps.memory,
                deps.active_model(),
                conversation_id,
            )
        except ModelError as exc:
            raise HTTPException(502, str(exc)) from None


@router.put("/conversations/{conversation_id}/draft", status_code=204)
async def put_draft(conversation_id: str, draft: SavedDraft, deps: Deps) -> None:
    deps.memory.save_draft(conversation_id, draft)


@router.post("/conversations/{conversation_id}/drafts")
async def post_draft(
    conversation_id: str, revision: RevisionRequest, deps: Deps
) -> Revision:
    history = [ChatMessage.model_validate(t.model_dump()) for t in revision.history]
    with mailbox_errors("open the Conversation"):
        try:
            return await revise_draft(
                deps.mailbox,
                deps.llm,
                conversation_id,
                history,
                revision.draft,
                revision.instruction,
            )
        except ModelError as exc:
            raise HTTPException(502, str(exc)) from None


@router.post("/conversations/{conversation_id}/replies", status_code=204)
async def send_reply(conversation_id: str, reply: ReplyRequest, deps: Deps) -> None:
    try:
        recipients = Recipients(
            to=parse_addresses(reply.to), cc=parse_addresses(reply.cc)
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    if not recipients.to:
        raise HTTPException(422, "Add at least one recipient in To.")
    with mailbox_errors("send the reply"):
        await deps.mailbox.send_reply(conversation_id, reply.body, recipients)
    deps.memory.forget_draft(conversation_id)
