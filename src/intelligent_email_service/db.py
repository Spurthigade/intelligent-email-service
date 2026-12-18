import sqlite3
from pathlib import Path

SCHEMA_VERSION = 5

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

PRIORITY = " Priority for this topic -"

SEED_TOPICS = [
    (
        "newsletters",
        "Newsletters, digests and subscribed mailing lists."
        f"{PRIORITY} medium: Asks the owner to take an action, including a deadline"
        " addressed to them personally; low: Default.",
    ),
    (
        "promotions",
        f"Marketing, sales, offers and advertisements.{PRIORITY} low: Always.",
    ),
    (
        "receipts",
        "Receipts, invoices, order and payment confirmations for things already"
        f" paid.{PRIORITY} high: A charge the owner doesn't recognize or a payment"
        " problem; medium: A refund or return with a deadline; low: An ordinary"
        " receipt.",
    ),
    (
        "social",
        "Notifications from social networks and community sites."
        f"{PRIORITY} high: An account or safety issue; medium: A direct message"
        " from a person; low: Default notifications.",
    ),
    ("other", "Anything that matches no other Topic."),
    (
        "work",
        "The owner's job: colleagues, managers, customers, projects and meetings."
        f"{PRIORITY} high: A deadline within 48 hours, a blocker, or a request from"
        " the manager or a customer; medium: Action needed this week; low: FYI,"
        " CC'd, or automated.",
    ),
    (
        "bills",
        "Bills and amounts due that are not yet paid: utilities, rent, cards,"
        f" subscriptions.{PRIORITY} high: Due within 3 days, overdue, or a final"
        " notice; medium: Due within the month; low: A statement or a scheduled"
        " autopay.",
    ),
    (
        "security",
        "Sign-in alerts, password resets, 2FA codes and account security notices."
        f"{PRIORITY} high: A sign-in or change the owner didn't make, or a locked"
        " account; medium: A new device the owner recognizes, or 2FA setup;"
        " low: A routine policy update.",
    ),
    (
        "travel",
        "Flights, trains, hotels, car rentals and itineraries."
        f"{PRIORITY} high: A change, cancellation or check-in within 48 hours;"
        " medium: An upcoming itinerary needing action; low: A confirmation or"
        " travel marketing.",
    ),
    (
        "personal",
        "Messages from friends and family."
        f"{PRIORITY} high: From a person and urgent: health, family, time-bound"
        " plans; medium: From a person and needs a reply; low: FYI or group"
        " chatter.",
    ),
]

# Version 1 seeds; upgraded in place only while still unchanged.
V1_SEED_DESCRIPTIONS = {
    "newsletters": "Newsletters, digests and subscribed mailing lists.",
    "promotions": "Marketing, sales, offers and advertisements.",
    "receipts": "Receipts, invoices, order and payment confirmations.",
    "social": "Notifications from social networks and community sites.",
}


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
        if version < 1:
            connection.executescript(SCHEMA)
        if version < 2:
            connection.executemany(
                "UPDATE topics SET description = ? WHERE name = ? AND description = ?",
                [
                    (description, name, V1_SEED_DESCRIPTIONS[name])
                    for name, description in SEED_TOPICS
                    if name in V1_SEED_DESCRIPTIONS
                ],
            )
            connection.executemany(
                "INSERT OR IGNORE INTO topics"
                " (name, description, auto_trash, created_at)"
                " VALUES (?, ?, 0, datetime('now'))",
                SEED_TOPICS,
            )
        if version < 3:
            connection.execute(
                "ALTER TABLE conversations"
                " ADD COLUMN trash_pending INTEGER NOT NULL DEFAULT 0"
            )
        if version < 4:
            connection.execute(
                "CREATE TABLE sync_attempts ("
                " conversation_id TEXT PRIMARY KEY,"
                " failures INTEGER NOT NULL)"
            )
        if version < 5:
            connection.execute(
                "ALTER TABLE trash_digest_entries ADD COLUMN conversation_id TEXT"
            )
            connection.execute(
                "ALTER TABLE trash_digest_entries"
                " ADD COLUMN trash_pending INTEGER NOT NULL DEFAULT 0"
            )
        connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
