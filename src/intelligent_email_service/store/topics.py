import sqlite3
from datetime import datetime

from pydantic import BaseModel

from intelligent_email_service.models.classification import Topic


class TopicSummary(BaseModel):
    name: str
    description: str
    auto_trash: bool
    conversation_count: int


class TopicExistsError(Exception):
    pass


_SUMMARY_QUERY = """
    SELECT t.name, t.description, t.auto_trash,
           COUNT(c.id) AS conversation_count
    FROM topics t
    LEFT JOIN conversations c ON c.topic = t.name AND c.trashed = 0
"""


def load_topics(db: sqlite3.Connection) -> list[Topic]:
    rows = db.execute(
        "SELECT name, description, auto_trash FROM topics ORDER BY rowid"
    ).fetchall()
    return [Topic.model_validate(dict(row)) for row in rows]


def list_topics(db: sqlite3.Connection) -> list[TopicSummary]:
    rows = db.execute(
        _SUMMARY_QUERY + " GROUP BY t.name ORDER BY t.name = 'other', t.rowid"
    ).fetchall()
    return [TopicSummary.model_validate(dict(row)) for row in rows]


def get_topic(db: sqlite3.Connection, name: str) -> TopicSummary | None:
    row = db.execute(
        _SUMMARY_QUERY + " WHERE t.name = ? GROUP BY t.name", (name,)
    ).fetchone()
    return None if row is None else TopicSummary.model_validate(dict(row))


def create_topic(db: sqlite3.Connection, topic: Topic, created_at: datetime) -> None:
    try:
        with db:
            db.execute(
                "INSERT INTO topics (name, description, auto_trash, created_at)"
                " VALUES (?, ?, ?, ?)",
                (
                    topic.name,
                    topic.description,
                    topic.auto_trash,
                    created_at.isoformat(),
                ),
            )
    except sqlite3.IntegrityError as error:
        raise TopicExistsError(topic.name) from error


def set_auto_trash(db: sqlite3.Connection, name: str, auto_trash: bool) -> None:
    with db:
        db.execute(
            "UPDATE topics SET auto_trash = ? WHERE name = ?", (auto_trash, name)
        )
