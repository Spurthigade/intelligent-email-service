import sqlite3
from datetime import datetime

from pydantic import BaseModel

from intelligent_email_service.models.digest import DigestEntry


class DigestSummary(BaseModel):
    id: int
    sync_job_id: int
    created_at: datetime
    entry_count: int


class StoredDigestEntry(DigestEntry):
    id: int


class Digest(BaseModel):
    id: int
    sync_job_id: int
    created_at: datetime
    entries: list[StoredDigestEntry]


def add_entries(
    db: sqlite3.Connection,
    sync_job_id: int,
    entries: list[DigestEntry],
    *,
    created_at: datetime,
) -> None:
    """Add entries to the Sync Job's Digest, creating it on first use."""
    row = db.execute(
        "SELECT id FROM trash_digests WHERE sync_job_id = ?", (sync_job_id,)
    ).fetchone()
    with db:
        if row is None:
            digest_id = db.execute(
                "INSERT INTO trash_digests (sync_job_id, created_at) VALUES (?, ?)",
                (sync_job_id, created_at.isoformat()),
            ).lastrowid
        else:
            digest_id = row["id"]
        db.executemany(
            "INSERT INTO trash_digest_entries"
            " (digest_id, sender, subject, received_at, summary)"
            " VALUES (?, ?, ?, ?, ?)",
            [
                (digest_id, e.sender, e.subject, e.received_at.isoformat(), e.summary)
                for e in entries
            ],
        )


def list_digests(db: sqlite3.Connection) -> list[DigestSummary]:
    rows = db.execute(
        """
        SELECT d.id, d.sync_job_id, d.created_at, COUNT(e.id) AS entry_count
        FROM trash_digests d LEFT JOIN trash_digest_entries e ON e.digest_id = d.id
        GROUP BY d.id ORDER BY d.created_at DESC, d.id DESC
        """
    ).fetchall()
    return [DigestSummary.model_validate(dict(row)) for row in rows]


def get_digest(db: sqlite3.Connection, digest_id: int) -> Digest | None:
    row = db.execute(
        "SELECT id, sync_job_id, created_at FROM trash_digests WHERE id = ?",
        (digest_id,),
    ).fetchone()
    if row is None:
        return None
    entries = db.execute(
        "SELECT id, sender, subject, received_at, summary FROM trash_digest_entries"
        " WHERE digest_id = ? ORDER BY received_at, id",
        (digest_id,),
    ).fetchall()
    return Digest(
        **dict(row),
        entries=[StoredDigestEntry.model_validate(dict(e)) for e in entries],
    )


def delete_digest(db: sqlite3.Connection, digest_id: int) -> bool:
    with db:
        cursor = db.execute("DELETE FROM trash_digests WHERE id = ?", (digest_id,))
    return cursor.rowcount > 0
