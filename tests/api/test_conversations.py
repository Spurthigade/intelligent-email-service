from datetime import timedelta

from intelligent_email_service.models.classification import Priority
from intelligent_email_service.models.email import Conversation, Email
from intelligent_email_service.store.conversations import insert_classified
from tests.support import NOW


def store_conversation(
    deps, conv_id: str, priority: str, days_ago: float, *, topic: str = "receipts"
) -> None:
    received_at = NOW - timedelta(days=days_ago)
    email = Email(
        id=f"{conv_id}-1",
        conversation_id=conv_id,
        sender="shop@example.com",
        subject=f"Subject {conv_id}",
        body="",
        snippet=f"Snippet {conv_id}",
        received_at=received_at,
    )
    insert_classified(
        deps.db,
        Conversation(id=conv_id, emails=[email]),
        topic=topic,
        priority=Priority(priority),
        failed=False,
        classified_at=NOW,
    )


def listed_ids(client, topic: str = "receipts", **params) -> list[str]:
    response = client.get(f"/topics/{topic}/conversations", params=params)
    assert response.status_code == 200
    return [row["id"] for row in response.json()]


def test_default_sort_is_priority_high_first_then_newest(client, deps):
    store_conversation(deps, "low-new", "low", 1)
    store_conversation(deps, "high-old", "high", 5)
    store_conversation(deps, "medium", "medium", 2)
    store_conversation(deps, "high-new", "high", 3)

    assert listed_ids(client) == ["high-new", "high-old", "medium", "low-new"]


def test_newest_and_oldest_sort_by_latest_email_ignoring_priority(client, deps):
    store_conversation(deps, "high-old", "high", 5)
    store_conversation(deps, "low-new", "low", 1)
    store_conversation(deps, "medium-mid", "medium", 3)

    assert listed_ids(client, sort="newest") == ["low-new", "medium-mid", "high-old"]
    assert listed_ids(client, sort="oldest") == ["high-old", "medium-mid", "low-new"]


def test_unknown_sort_is_rejected(client):
    response = client.get("/topics/receipts/conversations", params={"sort": "size"})

    assert response.status_code == 422


def test_trashed_conversations_are_not_listed(client, deps):
    store_conversation(deps, "kept", "low", 1)
    store_conversation(deps, "trashed", "low", 2)
    with deps.db:
        deps.db.execute("UPDATE conversations SET trashed = 1 WHERE id = 'trashed'")

    assert listed_ids(client) == ["kept"]


def test_unknown_topic_is_not_found(client):
    response = client.get("/topics/nope/conversations")

    assert response.status_code == 404
