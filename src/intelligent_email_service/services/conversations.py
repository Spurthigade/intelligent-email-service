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
from intelligent_email_service.models.email import Recipients, reply_recipients
from intelligent_email_service.models.llm import ChatMessage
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
    "OpenedConversation",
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
    assistant_error: str | None


async def open_conversation(
    db: sqlite3.Connection, mailbox: Mailbox, llm: LLMClient, conversation_id: str
) -> OpenedConversation:
    """Fetches the Conversation live, marks it read and drafts a reply.

    Mailbox errors propagate; model errors are reported in `assistant_error`.
    """
    conversation = await mailbox.get_conversation(conversation_id)
    await mailbox.mark_read(conversation_id)
    mark_read(db, conversation_id)
    own_address = await mailbox.own_address()
    latest = conversation.latest_email

    assistant, error = None, None
    try:
        messages = with_examples(
            build_conversation_messages(conversation, own_address),
            conversation_shots(),
        )
        result = await StructuredLLMClient(llm).generate(messages, Assistance)
        assistant = result.data
    except LLMAuthenticationError:
        error = API_KEY_REJECTED
    except LLMError as exc:
        error = f"Couldn't get a summary and reply from the model: {exc}"

    return OpenedConversation(
        id=conversation.id,
        subject=conversation.first_email.subject,
        recipients=reply_recipients(latest, own_address, reply_all=False),
        reply_all_recipients=reply_recipients(latest, own_address, reply_all=True),
        emails=[EmailView.model_validate(e.model_dump()) for e in conversation.emails],
        assistant=assistant,
        assistant_error=error,
    )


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
