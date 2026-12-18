import sqlite3
from datetime import datetime

from pydantic import BaseModel, Field

from intelligent_email_service.llm.base import LLMClient
from intelligent_email_service.llm.exceptions import (
    LLMAuthenticationError,
    LLMError,
)
from intelligent_email_service.llm.structured import StructuredLLMClient
from intelligent_email_service.mailbox.base import Mailbox
from intelligent_email_service.models.email import (
    Conversation,
    Recipients,
    reply_recipients,
)
from intelligent_email_service.models.llm import ChatMessage
from intelligent_email_service.models.settings import ModelSettings
from intelligent_email_service.prompts.conversation import (
    CONVERSATION_ASSISTANT_PROMPT_KEY,
    DRAFT_REVISION_PROMPT_KEY,
    build_conversation_messages,
    build_draft_revision_messages,
    conversation_shots,
)
from intelligent_email_service.prompts.examples import with_examples
from intelligent_email_service.store.conversations import mark_read

__all__ = [
    "CONVERSATION_ASSISTANT_PROMPT_KEY",
    "DRAFT_REVISION_PROMPT_KEY",
    "ConversationMemory",
    "OpenedConversation",
    "SavedDraft",
    "assist",
    "open_conversation",
    "revise_draft",
]

API_KEY_REJECTED = "The model rejected the API key. Check Settings."


class ModelError(Exception):
    """The model couldn't produce a result; the message is for the user."""


class Assistance(BaseModel):
    summary: str = Field(min_length=1)
    suggested_reply: str = Field(min_length=1)


class Revision(BaseModel):
    draft: str = Field(min_length=1)


class SavedDraft(BaseModel):
    draft: str
    history: list[ChatMessage]
    latest_email_id: str


class ConversationMemory:
    """What was made for opened Conversations, kept in memory only (ADR 0001).

    Assistance is reused while the latest email and the model are unchanged.
    """

    def __init__(self) -> None:
        self._assistance: dict[str, tuple[tuple[str, ...], Assistance]] = {}
        self._drafts: dict[str, SavedDraft] = {}

    def assistance(
        self, conversation_id: str, key: tuple[str, ...]
    ) -> Assistance | None:
        stored = self._assistance.get(conversation_id)
        return stored[1] if stored is not None and stored[0] == key else None

    def remember_assistance(
        self, conversation_id: str, key: tuple[str, ...], assistance: Assistance
    ) -> None:
        self._assistance[conversation_id] = (key, assistance)

    def draft(self, conversation_id: str) -> SavedDraft | None:
        return self._drafts.get(conversation_id)

    def save_draft(self, conversation_id: str, draft: SavedDraft) -> None:
        self._drafts[conversation_id] = draft

    def forget_draft(self, conversation_id: str) -> None:
        self._drafts.pop(conversation_id, None)


class EmailView(BaseModel):
    id: str
    sender: str
    to: list[str]
    cc: list[str]
    subject: str
    body: str
    received_at: datetime


class OpenedConversation(BaseModel):
    id: str
    subject: str
    recipients: Recipients
    reply_all_recipients: Recipients
    emails: list[EmailView]
    assistant: Assistance | None
    saved_draft: SavedDraft | None
    draft_outdated: bool


async def open_conversation(
    db: sqlite3.Connection,
    mailbox: Mailbox,
    memory: ConversationMemory,
    model: ModelSettings,
    conversation_id: str,
) -> OpenedConversation:
    """Fetches the Conversation live and marks it read, without asking the model.

    `assistant` is set only if `memory` still has it; otherwise call `assist`.
    Mailbox errors propagate.
    """
    conversation = await mailbox.get_conversation(conversation_id)
    await mailbox.mark_read(conversation_id)
    mark_read(db, conversation_id)
    own_address = await mailbox.own_address()
    latest = conversation.latest_email
    saved = memory.draft(conversation.id)
    return OpenedConversation(
        id=conversation.id,
        subject=conversation.first_email.subject,
        recipients=reply_recipients(latest, own_address, reply_all=False),
        reply_all_recipients=reply_recipients(latest, own_address, reply_all=True),
        emails=[EmailView.model_validate(e.model_dump()) for e in conversation.emails],
        assistant=memory.assistance(conversation.id, _memory_key(conversation, model)),
        saved_draft=saved,
        draft_outdated=saved is not None and saved.latest_email_id != latest.id,
    )


def _memory_key(conversation: Conversation, model: ModelSettings) -> tuple[str, ...]:
    return (conversation.latest_email.id, model.provider, model.model)


async def assist(
    mailbox: Mailbox,
    llm: LLMClient,
    memory: ConversationMemory,
    model: ModelSettings,
    conversation_id: str,
) -> Assistance:
    """The summary and suggested reply, reused while the latest email and the model
    are unchanged.

    Mailbox errors propagate; model errors raise `ModelError`.
    """
    conversation = await mailbox.get_conversation(conversation_id)
    key = _memory_key(conversation, model)
    remembered = memory.assistance(conversation_id, key)
    if remembered is not None:
        return remembered
    messages = with_examples(
        build_conversation_messages(conversation, await mailbox.own_address()),
        conversation_shots(),
    )
    try:
        result = await StructuredLLMClient(llm).generate(messages, Assistance)
    except LLMAuthenticationError:
        raise ModelError(API_KEY_REJECTED) from None
    except LLMError as exc:
        raise ModelError(
            f"Couldn't get a summary and reply from the model: {exc}"
        ) from None
    memory.remember_assistance(conversation_id, key, result.data)
    return result.data


async def revise_draft(
    mailbox: Mailbox,
    llm: LLMClient,
    conversation_id: str,
    history: list[ChatMessage],
    draft: str,
    instruction: str,
) -> Revision:
    """Rewrites the draft per the instruction; nothing about the chat is kept.

    Mailbox errors propagate; model errors raise `ModelError`.
    """
    conversation = await mailbox.get_conversation(conversation_id)
    messages = build_draft_revision_messages(conversation, history, draft, instruction)
    try:
        result = await StructuredLLMClient(llm).generate(messages, Revision)
    except LLMAuthenticationError:
        raise ModelError(API_KEY_REJECTED) from None
    except LLMError as exc:
        raise ModelError(f"Couldn't revise the reply: {exc}") from None
    return result.data
