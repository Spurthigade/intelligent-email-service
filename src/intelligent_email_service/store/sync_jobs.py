import sqlite3
from datetime import datetime
from typing import Literal

from pydantic import BaseModel

SyncStatus = Literal["queued", "running", "succeeded", "failed"]


class SyncJob(BaseModel):
    id: int
    status: SyncStatus
    window_start: datetime | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    fetched: int = 0
    classified: int = 0
    failed: int = 0
    trashed: int = 0
    error: str | None = None

    @property
    def active(self) -> bool:
        return self.status in ("queued", "running")


def create_job(db: sqlite3.Connection) -> SyncJob:
    with db:
        cursor = db.execute("INSERT INTO sync_jobs (status) VALUES ('queued')")
    return SyncJob(id=cursor.lastrowid, status="queued")


def save_job(db: sqlite3.Connection, job: SyncJob) -> None:
    with db:
        db.execute(
            """
            UPDATE sync_jobs SET status = :status, window_start = :window_start,
                started_at = :started_at, finished_at = :finished_at,
                fetched = :fetched, classified = :classified, failed = :failed,
                trashed = :trashed, error = :error
            WHERE id = :id
            """,
            job.model_dump(mode="json"),
        )


def fail_unfinished(
    db: sqlite3.Connection, error: str, *, finished_at: datetime
) -> None:
    with db:
        db.execute(
            "UPDATE sync_jobs SET status = 'failed', error = ?, finished_at = ?"
            " WHERE status IN ('queued', 'running')",
            (error, finished_at.isoformat()),
        )


def latest_job(db: sqlite3.Connection) -> SyncJob | None:
    row = db.execute("SELECT * FROM sync_jobs ORDER BY id DESC LIMIT 1").fetchone()
    return None if row is None else SyncJob.model_validate(dict(row))


def last_succeeded_start(db: sqlite3.Connection) -> datetime | None:
    row = db.execute(
        "SELECT started_at FROM sync_jobs WHERE status = 'succeeded'"
        " ORDER BY id DESC LIMIT 1"
    ).fetchone()
    return None if row is None else datetime.fromisoformat(row["started_at"])
