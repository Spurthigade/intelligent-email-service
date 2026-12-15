import json
from datetime import datetime
from pathlib import Path

from pydantic import BaseModel, Field, model_validator

from intelligent_email_service.models.classification import Priority, Topic
from intelligent_email_service.models.email import Conversation, Email
from intelligent_email_service.models.llm import ChatMessage


class EvalTopic(Topic):
    priority_rules: dict[Priority, str] = Field(default_factory=dict)


class CaseEmail(BaseModel):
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


class ClassificationCase(BaseModel):
    id: str
    reference_time: datetime
    email: CaseEmail
    topic: str
    priority: Priority
    tags: list[str] = Field(default_factory=list)


class DigestEmail(CaseEmail):
    """`key_facts` entries may list spellings separated by `|`; any one counts."""

    key_facts: list[str] = Field(default_factory=list)
    deadline_facts: list[str] = Field(default_factory=list)


class DigestCase(BaseModel):
    id: str
    emails: list[DigestEmail] = Field(min_length=1)
    tags: list[str] = Field(default_factory=list)


class RevisionCase(BaseModel):
    history: list[ChatMessage] = Field(default_factory=list)
    draft: str
    instruction: str


class AssistantCase(BaseModel):
    id: str
    emails: list[CaseEmail] = Field(min_length=1)
    open_items: list[str] = Field(default_factory=list)
    revision: RevisionCase | None = None
    tags: list[str] = Field(default_factory=list)

    def conversation(self) -> Conversation:
        return Conversation(
            id=self.id, emails=[e.to_email(self.id) for e in self.emails]
        )


class Dataset(BaseModel):
    topics: list[EvalTopic]
    classification: list[ClassificationCase] = Field(default_factory=list)
    digest: list[DigestCase] = Field(default_factory=list)
    assistant: list[AssistantCase] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check(self) -> "Dataset":
        names = {t.name for t in self.topics}
        if "other" not in names:
            raise ValueError("topics must include 'other'")
        for case in self.classification:
            if case.topic not in names:
                raise ValueError(f"{case.id}: unknown topic {case.topic!r}")
        ids = [e.id for case in self.digest for e in case.emails]
        if len(ids) != len(set(ids)):
            raise ValueError("digest email ids must be unique")
        return self

    def topic(self, name: str) -> EvalTopic:
        return next(t for t in self.topics if t.name == name)


def _jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def load_dataset(directory: Path) -> Dataset:
    return Dataset.model_validate(
        {
            "topics": json.loads((directory / "topics.json").read_text()),
            "classification": _jsonl(directory / "classification.jsonl"),
            "digest": _jsonl(directory / "digest.jsonl"),
            "assistant": _jsonl(directory / "assistant.jsonl"),
        }
    )
