import sqlite3
from pathlib import Path

SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE topics (
    name TEXT PRIMARY KEY,
    description TEXT NOT NULL,
    auto_trash INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE conversations (
    id TEXT PRIMARY KEY,
    topic TEXT NOT NULL REFERENCES topics(name),
    priority TEXT NOT NULL CHECK (priority IN ('high', 'medium', 'low')),
    classification_failed INTEGER NOT NULL DEFAULT 0,
    first_sender TEXT NOT NULL,
    subject TEXT NOT NULL,
    snippet TEXT NOT NULL,
    first_received_at TEXT NOT NULL,
    latest_received_at TEXT NOT NULL,
    email_count INTEGER NOT NULL,
    is_read INTEGER NOT NULL DEFAULT 0,
    trashed INTEGER NOT NULL DEFAULT 0,
    classified_at TEXT NOT NULL
);

CREATE TABLE sync_jobs (
    id INTEGER PRIMARY KEY,
    status TEXT NOT NULL
        CHECK (status IN ('queued', 'running', 'succeeded', 'failed')),
    window_start TEXT,
    started_at TEXT,
    finished_at TEXT,
    fetched INTEGER NOT NULL DEFAULT 0,
    classified INTEGER NOT NULL DEFAULT 0,
    failed INTEGER NOT NULL DEFAULT 0,
    trashed INTEGER NOT NULL DEFAULT 0,
    error TEXT
);

CREATE TABLE trash_digests (
    id INTEGER PRIMARY KEY,
    sync_job_id INTEGER NOT NULL REFERENCES sync_jobs(id),
    created_at TEXT NOT NULL
);

CREATE TABLE trash_digest_entries (
    id INTEGER PRIMARY KEY,
    digest_id INTEGER NOT NULL REFERENCES trash_digests(id) ON DELETE CASCADE,
    sender TEXT NOT NULL,
    subject TEXT NOT NULL,
    received_at TEXT NOT NULL,
    summary TEXT NOT NULL
);

CREATE TABLE settings (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    provider TEXT NOT NULL,
    model TEXT NOT NULL
);
"""

SEED_TOPICS = [
    ("newsletters", "Newsletters, digests and subscribed mailing lists."),
    ("promotions", "Marketing, sales, offers and advertisements."),
    ("receipts", "Receipts, invoices, order and payment confirmations."),
    ("social", "Notifications from social networks and community sites."),
    ("other", "Anything that matches no other Topic."),
]


def connect(path: str) -> sqlite3.Connection:
    if path != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, check_same_thread=False)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    _migrate(connection)
    return connection


def _migrate(connection: sqlite3.Connection) -> None:
    (version,) = connection.execute("PRAGMA user_version").fetchone()
    if version >= SCHEMA_VERSION:
        return
    with connection:
        connection.executescript(SCHEMA)
        connection.executemany(
            "INSERT INTO topics (name, description, auto_trash, created_at)"
            " VALUES (?, ?, 0, datetime('now'))",
            SEED_TOPICS,
        )
        connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
