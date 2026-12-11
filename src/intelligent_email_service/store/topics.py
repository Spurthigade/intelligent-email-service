import sqlite3

from pydantic import BaseModel

from intelligent_email_service.models.classification import Topic


class TopicSummary(BaseModel):
    name: str
    description: str
    auto_trash: bool
    conversation_count: int


def load_topics(db: sqlite3.Connection) -> list[Topic]:
    rows = db.execute(
        "SELECT name, description, auto_trash FROM topics ORDER BY rowid"
    ).fetchall()
    return [Topic.model_validate(dict(row)) for row in rows]


def list_topics(db: sqlite3.Connection) -> list[TopicSummary]:
    rows = db.execute(
        """
        SELECT t.name, t.description, t.auto_trash,
               COUNT(c.id) AS conversation_count
        FROM topics t
        LEFT JOIN conversations c ON c.topic = t.name AND c.trashed = 0
        GROUP BY t.name
        ORDER BY t.name = 'other', t.rowid
        """
    ).fetchall()
    return [TopicSummary.model_validate(dict(row)) for row in rows]
