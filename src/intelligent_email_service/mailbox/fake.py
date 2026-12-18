from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime

from intelligent_email_service.mailbox.base import ConversationNotFoundError
from intelligent_email_service.models.email import (
    Conversation,
    Email,
    reply_recipients,
)


@dataclass
class SentReply:
    conversation_id: str
    to: list[str]
    cc: list[str]
    subject: str
    body: str


@dataclass
class _StoredEmail:
    email: Email
    spam: bool = False
    trashed: bool = False
    read: bool = False


@dataclass
class FakeMailbox:
    """In-memory Mailbox for tests and for running the app without Gmail."""

    address: str
    clock: Callable[[], datetime]
    sent: list[SentReply] = field(default_factory=list)
    _emails: list[_StoredEmail] = field(default_factory=list)

    def add_email(
        self,
        conversation_id: str,
        sender: str,
        subject: str,
        body: str,
        received_at: datetime,
        *,
        to: list[str] | None = None,
        cc: list[str] | None = None,
        spam: bool = False,
    ) -> Email:
        email = Email(
            id=f"{conversation_id}-{len(self._emails) + 1}",
            conversation_id=conversation_id,
            sender=sender,
            to=[self.address] if to is None else to,
            cc=cc or [],
            subject=subject,
            body=body,
            snippet=body[:100],
            received_at=received_at,
        )
        self._emails.append(_StoredEmail(email, spam=spam))
        return email

    def is_trashed(self, conversation_id: str) -> bool:
        return all(stored.trashed for stored in self._stored(conversation_id))

    def restore(self, conversation_id: str) -> None:
        for stored in self._stored(conversation_id):
            stored.trashed = False

    def is_read(self, conversation_id: str) -> bool:
        return all(stored.read for stored in self._stored(conversation_id))

    async def list_conversation_ids(self, *, since: datetime) -> list[str]:
        ids = {
            stored.email.conversation_id
            for stored in self._emails
            if not stored.trashed and stored.email.received_at >= since
        }
        return sorted(ids)

    async def get_conversation(self, conversation_id: str) -> Conversation:
        emails = [
            s.email.model_copy(update={"trashed": s.trashed, "unread": not s.read})
            for s in self._stored(conversation_id)
        ]
        return Conversation(
            id=conversation_id,
            emails=sorted(emails, key=lambda email: email.received_at),
        )

    async def trash_conversation(self, conversation_id: str) -> None:
        for stored in self._stored(conversation_id):
            stored.trashed = True

    async def mark_read(self, conversation_id: str) -> None:
        for stored in self._stored(conversation_id):
            stored.read = True

    async def send_reply(
        self, conversation_id: str, body: str, *, reply_all: bool
    ) -> None:
        latest = (await self.get_conversation(conversation_id)).latest_email
        recipients = reply_recipients(latest, self.address, reply_all=reply_all)
        to, cc = recipients.to, recipients.cc
        subject = latest.subject
        if not subject.lower().startswith("re:"):
            subject = f"Re: {subject}"
        self.sent.append(SentReply(conversation_id, to, cc, subject, body))
        self.add_email(
            conversation_id, self.address, subject, body, self.clock(), to=to, cc=cc
        )
        self._emails[-1].read = True

    async def own_address(self) -> str:
        return self.address

    def _stored(self, conversation_id: str) -> list[_StoredEmail]:
        stored = [s for s in self._emails if s.email.conversation_id == conversation_id]
        if not stored:
            raise ConversationNotFoundError(conversation_id)
        return stored
