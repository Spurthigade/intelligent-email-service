import re
from datetime import datetime
from email.utils import getaddresses, quote

from pydantic import BaseModel, Field

_ADDRESS = re.compile(r"[^@\s<>,;:\"]+@[^@\s<>,;:\"]+")
_NEEDS_QUOTES = re.compile(r'[][\\()<>@,:;".]')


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


def _format(name: str, address: str) -> str:
    """Like `formataddr`, but keeps non-ASCII names readable."""
    if not name:
        return address
    shown = f'"{quote(name)}"' if _NEEDS_QUOTES.search(name) else name
    return f"{shown} <{address}>"


def parse_addresses(text: str) -> list[str]:
    """Comma-separated addresses as typed; raises ValueError if any is invalid."""
    text = text.strip().strip(",")
    if not text:
        return []
    parsed = getaddresses([text])
    if not text.isprintable() or not all(_ADDRESS.fullmatch(a) for _, a in parsed):
        raise ValueError(f"Not a valid list of email addresses: {text}")
    return [_format(name, address) for name, address in parsed]


def reply_recipients(latest: Email, own_address: str, *, reply_all: bool) -> Recipients:
    """Suggested recipients of a reply to `latest`; never the owner, never twice.

    After the owner's own Email the reply goes to that Email's recipients.
    """
    seen = {own_address.lower()}

    def pick(*values: str) -> list[str]:
        picked = []
        for name, address in getaddresses(list(values)):
            if address and address.lower() not in seen:
                seen.add(address.lower())
                picked.append(_format(name, address))
        return picked

    if own_address.lower() in {a.lower() for _, a in getaddresses([latest.sender])}:
        to = pick(*latest.to)
    else:
        to = pick(latest.reply_to or latest.sender)
        if reply_all:
            to += pick(*latest.to)
    cc = pick(*latest.cc) if reply_all else []
    return Recipients(to=to, cc=cc)
