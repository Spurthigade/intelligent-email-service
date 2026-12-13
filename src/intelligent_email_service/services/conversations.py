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
from intelligent_email_service.prompts.conversation import (
    CONVERSATION_ASSISTANT_PROMPT_KEY,
    build_conversation_messages,
)
from intelligent_email_service.store.conversations import mark_read

__all__ = [
    "CONVERSATION_ASSISTANT_PROMPT_KEY",
    "OpenedConversation",
    "open_conversation",
]


class Assistance(BaseModel):
    summary: str = Field(min_length=1)
    suggested_reply: str = Field(min_length=1)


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
    reply_to: str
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

    assistant, error = None, None
    try:
        result = await StructuredLLMClient(llm).generate(
            build_conversation_messages(conversation), Assistance
        )
        assistant = result.data
    except LLMAuthenticationError:
        error = "The model rejected the API key. Check Settings."
    except LLMError as exc:
        error = f"Couldn't get a summary and reply from the model: {exc}"

    return OpenedConversation(
        id=conversation.id,
        subject=conversation.first_email.subject,
        reply_to=conversation.latest_email.sender,
        emails=[EmailView.model_validate(e.model_dump()) for e in conversation.emails],
        assistant=assistant,
        assistant_error=error,
    )
