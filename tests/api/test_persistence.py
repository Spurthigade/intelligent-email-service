from dataclasses import replace

from fastapi.testclient import TestClient

from intelligent_email_service.app import AppDeps, create_app
from intelligent_email_service.db import connect
from tests.support import LocalClient

SEEDED = [
    "newsletters",
    "promotions",
    "receipts",
    "social",
    "work",
    "bills",
    "security",
    "travel",
    "personal",
    "other",
]


def start(path: str, deps: AppDeps) -> TestClient:
    return LocalClient(create_app(replace(deps, db=connect(path))))


def test_database_is_created_on_start_and_kept_across_restarts(tmp_path, deps):
    path = str(tmp_path / "nested" / "app.sqlite3")

    with start(path, deps) as first:
        db = first.app.state.deps.db
        with db:
            db.execute(
                "INSERT INTO conversations (id, topic, priority, first_sender,"
                " subject, snippet, first_received_at, latest_received_at,"
                " email_count, classified_at) VALUES ('c1', 'receipts', 'low',"
                " 'shop@example.com', 'Your order', 'Thanks',"
                " '2026-12-08T10:00:00+00:00', '2026-12-08T10:00:00+00:00', 1,"
                " '2026-12-09T12:00:00+00:00')"
            )
        db.close()

    with start(path, deps) as second:
        topics = second.get("/topics").json()

    assert [t["name"] for t in topics] == SEEDED
    assert {t["name"]: t["conversation_count"] for t in topics}["receipts"] == 1


def test_created_and_toggled_topics_survive_a_restart(tmp_path, deps):
    path = str(tmp_path / "app.sqlite3")

    with start(path, deps) as first:
        first.post("/topics", json={"name": "jobs", "description": "Job mail."})
        first.patch("/topics/other", json={"auto_trash": True})
        first.app.state.deps.db.close()

    with start(path, deps) as second:
        topics = {t["name"]: t for t in second.get("/topics").json()}

    assert topics["jobs"]["description"] == "Job mail."
    assert topics["other"]["auto_trash"] is True
