from datetime import datetime
from email.utils import formataddr, getaddresses

from pydantic import BaseModel, Field


class Email(BaseModel):
    id: str
    conversation_id: str
    sender: str
    reply_to: str | None = None
    to: list[str] = Field(default_factory=list)
    cc: list[str] = Field(default_factory=list)
    subject: str
    body: str
    snippet: str
    received_at: datetime
    trashed: bool = False
    unread: bool = False


class Conversation(BaseModel):
    id: str
    emails: list[Email] = Field(min_length=1)

    @property
    def first_email(self) -> Email:
        return self.emails[0]

    @property
    def latest_email(self) -> Email:
        return self.emails[-1]


class Recipients(BaseModel):
    to: list[str]
    cc: list[str]


def reply_recipients(latest: Email, own_address: str, *, reply_all: bool) -> Recipients:
    """Who a reply to `latest` goes to; never the Mailbox owner, never twice.

    After the owner's own Email the reply goes to that Email's recipients.
    """
    seen = {own_address.lower()}

    def pick(*values: str) -> list[str]:
        picked = []
        for name, address in getaddresses(list(values)):
            if address and address.lower() not in seen:
                seen.add(address.lower())
                picked.append(formataddr((name, address)))
        return picked

    if own_address.lower() in {a.lower() for _, a in getaddresses([latest.sender])}:
        to = pick(*latest.to)
    else:
        to = pick(latest.reply_to or latest.sender)
        if reply_all:
            to += pick(*latest.to)
    cc = pick(*latest.cc) if reply_all else []
    return Recipients(to=to, cc=cc)
