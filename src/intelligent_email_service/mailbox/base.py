from datetime import datetime
from typing import Protocol

from intelligent_email_service.models.email import Conversation


class MailboxError(Exception):
    """The Mailbox could not complete the operation."""


class MailboxAuthError(MailboxError):
    """The Mailbox rejected the saved login; the user must sign in again."""


class ConversationNotFoundError(MailboxError):
    """No Conversation with the given id exists in the Mailbox."""


class Mailbox(Protocol):
    async def list_conversation_ids(self, *, since: datetime) -> list[str]:
        """Conversations with an Email received at or after `since`.

        Covers the whole Mailbox including Spam; Emails in Trash are ignored.
        """
        ...

    async def get_conversation(self, conversation_id: str) -> Conversation:
        """All Emails of the Conversation, with bodies, oldest first."""
        ...

    async def trash_conversation(self, conversation_id: str) -> None:
        """Move every Email of the Conversation to Trash (never deletes)."""
        ...

    async def send_reply(
        self, conversation_id: str, body: str, *, reply_all: bool
    ) -> None:
        """Reply to the latest Email in the same Conversation.

        Recipients follow `reply_recipients`.
        """
        ...

    async def mark_read(self, conversation_id: str) -> None: ...

    async def own_address(self) -> str:
        """The Mailbox owner's email address."""
        ...
