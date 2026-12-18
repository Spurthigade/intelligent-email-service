import sqlite3
from datetime import datetime
from typing import Literal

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


class KnownConversation(BaseModel):
    topic: str
    trashed: bool
    trash_pending: bool
    latest_received_at: datetime


def get_known(db: sqlite3.Connection, conversation_id: str) -> KnownConversation | None:
    row = db.execute(
        "SELECT topic, trashed, trash_pending, latest_received_at FROM conversations"
        " WHERE id = ?",
        (conversation_id,),
    ).fetchone()
    return None if row is None else KnownConversation.model_validate(dict(row))


def insert_classified(
    db: sqlite3.Connection,
    conversation: Conversation,
    *,
    topic: str,
    priority: Priority,
    failed: bool,
    classified_at: datetime,
    trashed: bool = False,
) -> None:
    """Insert without committing; a trashed Conversation starts trash-pending."""
    first, latest = conversation.first_email, conversation.latest_email
    db.execute(
        """
        INSERT INTO conversations (id, topic, priority, classification_failed,
            first_sender, subject, snippet, first_received_at,
            latest_received_at, email_count, classified_at, trashed, trash_pending)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
            trashed,
            trashed,
        ),
    )


def mark_read(db: sqlite3.Connection, conversation_id: str) -> None:
    with db:
        db.execute(
            "UPDATE conversations SET is_read = 1 WHERE id = ?", (conversation_id,)
        )


def update_metadata(
    db: sqlite3.Connection,
    conversation: Conversation,
    *,
    new_unread: bool,
    trash_pending: bool = False,
) -> None:
    """Update without committing."""
    latest = conversation.latest_email
    db.execute(
        "UPDATE conversations SET latest_received_at = ?, email_count = ?,"
        " snippet = ?, is_read = is_read AND NOT ?,"
        " trash_pending = trash_pending OR ? WHERE id = ?",
        (
            latest.received_at.isoformat(),
            len(conversation.emails),
            latest.snippet,
            new_unread,
            trash_pending,
            conversation.id,
        ),
    )


def trash_pending_ids(db: sqlite3.Connection) -> list[str]:
    rows = db.execute("SELECT id FROM conversations WHERE trash_pending = 1").fetchall()
    return [row["id"] for row in rows]


def clear_trash_pending(db: sqlite3.Connection, conversation_id: str) -> None:
    """Update without committing."""
    db.execute(
        "UPDATE conversations SET trash_pending = 0 WHERE id = ?", (conversation_id,)
    )


def show_again(db: sqlite3.Connection, conversation_id: str) -> None:
    """Treat the Conversation as not trashed. Doesn't commit."""
    db.execute(
        "UPDATE conversations SET trashed = 0, trash_pending = 0 WHERE id = ?",
        (conversation_id,),
    )


ConversationSort = Literal["priority", "newest", "oldest"]

_ORDER_BY: dict[ConversationSort, str] = {
    "priority": "CASE priority WHEN 'high' THEN 0 WHEN 'medium' THEN 1 ELSE 2 END,"
    " latest_received_at DESC",
    "newest": "latest_received_at DESC",
    "oldest": "latest_received_at ASC",
}


def list_conversations(
    db: sqlite3.Connection, topic: str, sort: ConversationSort = "priority"
) -> list[ConversationRow]:
    rows = db.execute(
        f"""
        SELECT id, topic, priority, classification_failed, first_sender, subject,
               snippet, first_received_at, latest_received_at, email_count, is_read
        FROM conversations WHERE topic = ? AND trashed = 0
        ORDER BY {_ORDER_BY[sort]}, id
        """,
        (topic,),
    ).fetchall()
    return [ConversationRow.model_validate(dict(row)) for row in rows]
