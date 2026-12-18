"""Worked examples shown before each request, written apart from eval test data."""

import json
from datetime import datetime
from functools import cache
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from intelligent_email_service.models.classification import Priority
from intelligent_email_service.models.email import Conversation, Email
from intelligent_email_service.models.llm import ChatMessage

EXAMPLE_COUNT = 3
EXAMPLE_OWNER = "me@example.com"


class ExampleEmail(BaseModel):
    id: str
    sender: str
    to: list[str] = Field(default_factory=list)
    cc: list[str] = Field(default_factory=list)
    subject: str
    body: str
    received_at: datetime

    def to_email(self, conversation_id: str) -> Email:
        return Email(
            conversation_id=conversation_id,
            snippet=self.body[:100],
            **self.model_dump(),
        )


class ClassificationExample(BaseModel):
    reference_time: datetime
    email: ExampleEmail
    topic: str
    priority: Priority


class DigestExample(BaseModel):
    email: ExampleEmail
    summary: str


class ConversationExample(BaseModel):
    emails: list[ExampleEmail] = Field(min_length=1)
    summary: str
    suggested_reply: str

    def conversation(self) -> Conversation:
        cid = self.emails[0].id
        return Conversation(id=cid, emails=[e.to_email(cid) for e in self.emails])


class Examples(BaseModel):
    classification: list[ClassificationExample]
    digest: list[DigestExample]
    conversation: list[ConversationExample]


@cache
def load_examples() -> Examples:
    path = Path(__file__).with_name("examples.json")
    return Examples.model_validate_json(path.read_text())


Shot = tuple[ChatMessage, dict[str, Any]]


def with_examples(messages: list[ChatMessage], shots: list[Shot]) -> list[ChatMessage]:
    """Puts each example's user turn and its JSON answer before the real request."""
    system, *request = messages
    turns = [
        turn
        for user, answer in shots
        for turn in (user, ChatMessage(role="assistant", content=json.dumps(answer)))
    ]
    return [system, *turns, *request]
