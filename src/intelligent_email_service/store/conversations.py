import sqlite3
from datetime import datetime

from pydantic import BaseModel

from intelligent_email_service.models.classification import Priority
from intelligent_email_service.models.email import Conversation


class ConversationRow(BaseModel):
    id: str
    topic: str
    priority: Priority
    classification_failed: bool
    first_sender: str
    subject: str
    snippet: str
    first_received_at: datetime
    latest_received_at: datetime
    email_count: int
    is_read: bool


def is_known(db: sqlite3.Connection, conversation_id: str) -> bool:
    row = db.execute(
        "SELECT 1 FROM conversations WHERE id = ?", (conversation_id,)
    ).fetchone()
    return row is not None


def insert_classified(
    db: sqlite3.Connection,
    conversation: Conversation,
    *,
    topic: str,
    priority: Priority,
    failed: bool,
    classified_at: datetime,
) -> None:
    first, latest = conversation.first_email, conversation.latest_email
    with db:
        db.execute(
            """
            INSERT INTO conversations (id, topic, priority, classification_failed,
                first_sender, subject, snippet, first_received_at,
                latest_received_at, email_count, classified_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                conversation.id,
                topic,
                priority.value,
                failed,
                first.sender,
                first.subject,
                latest.snippet,
                first.received_at.isoformat(),
                latest.received_at.isoformat(),
                len(conversation.emails),
                classified_at.isoformat(),
            ),
        )


def update_metadata(db: sqlite3.Connection, conversation: Conversation) -> None:
    latest = conversation.latest_email
    with db:
        db.execute(
            "UPDATE conversations SET latest_received_at = ?, email_count = ?,"
            " snippet = ? WHERE id = ?",
            (
                latest.received_at.isoformat(),
                len(conversation.emails),
                latest.snippet,
                conversation.id,
            ),
        )


def list_conversations(
    db: sqlite3.Connection, topic: str
) -> list[ConversationRow]:
    rows = db.execute(
        """
        SELECT id, topic, priority, classification_failed, first_sender, subject,
               snippet, first_received_at, latest_received_at, email_count, is_read
        FROM conversations WHERE topic = ? AND trashed = 0
        ORDER BY latest_received_at DESC
        """,
        (topic,),
    ).fetchall()
    return [ConversationRow.model_validate(dict(row)) for row in rows]
