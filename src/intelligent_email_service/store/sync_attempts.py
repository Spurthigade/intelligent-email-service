import sqlite3


def failures(db: sqlite3.Connection, conversation_id: str) -> int:
    row = db.execute(
        "SELECT failures FROM sync_attempts WHERE conversation_id = ?",
        (conversation_id,),
    ).fetchone()
    return 0 if row is None else row["failures"]


def record_failure(db: sqlite3.Connection, conversation_id: str) -> int:
    """Count one more Sync that failed on this Conversation; returns the total."""
    with db:
        db.execute(
            "INSERT INTO sync_attempts (conversation_id, failures) VALUES (?, 1)"
            " ON CONFLICT (conversation_id) DO UPDATE SET failures = failures + 1",
            (conversation_id,),
        )
    return failures(db, conversation_id)


def clear(db: sqlite3.Connection, conversation_id: str) -> None:
    with db:
        db.execute(
            "DELETE FROM sync_attempts WHERE conversation_id = ?", (conversation_id,)
        )
