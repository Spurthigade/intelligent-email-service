from datetime import datetime

from pydantic import BaseModel, Field


class Email(BaseModel):
    id: str
    conversation_id: str
    sender: str
    to: list[str] = Field(default_factory=list)
    cc: list[str] = Field(default_factory=list)
    subject: str
    body: str
    snippet: str
    received_at: datetime


class Conversation(BaseModel):
    id: str
    emails: list[Email] = Field(min_length=1)

    @property
    def first_email(self) -> Email:
        return self.emails[0]

    @property
    def latest_email(self) -> Email:
        return self.emails[-1]
