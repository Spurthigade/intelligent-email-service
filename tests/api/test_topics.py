import pytest


def test_seeded_topics_are_listed_with_auto_trash_off_and_no_conversations(client):
    response = client.get("/topics")

    assert response.status_code == 200
    topics = response.json()
    assert [topic["name"] for topic in topics] == [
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
    assert all(topic["auto_trash"] is False for topic in topics)
    assert all(topic["conversation_count"] == 0 for topic in topics)
    assert all(topic["description"] for topic in topics)


def test_created_topic_is_listed_before_other(client):
    response = client.post(
        "/topics",
        json={
            "name": "job_apps",
            "description": "Job applications.",
            "auto_trash": True,
        },
    )

    assert response.status_code == 201
    assert response.json() == {
        "name": "job_apps",
        "description": "Job applications.",
        "auto_trash": True,
        "conversation_count": 0,
    }
    names = [topic["name"] for topic in client.get("/topics").json()]
    assert names[-2:] == ["job_apps", "other"]


@pytest.mark.parametrize(
    "payload",
    [
        {"name": "Jobs", "description": "Uppercase."},
        {"name": "1jobs", "description": "Starts with a digit."},
        {"name": "_jobs", "description": "Starts with an underscore."},
        {"name": "job-apps", "description": "Hyphen."},
        {"name": "job apps", "description": "Space."},
        {"name": "", "description": "Empty name."},
        {"name": "a" * 51, "description": "Too long."},
        {"name": "jobs", "description": ""},
        {"name": "jobs", "description": "   "},
        {"name": "jobs", "description": "x" * 501},
        {"name": "jobs"},
    ],
)
def test_invalid_topic_is_rejected(client, payload):
    response = client.post("/topics", json=payload)

    assert response.status_code == 422
    names = [topic["name"] for topic in client.get("/topics").json()]
    assert payload["name"] not in names


def test_topic_at_the_length_limits_is_accepted(client):
    response = client.post("/topics", json={"name": "a" * 50, "description": "x" * 500})

    assert response.status_code == 201
    assert response.json()["auto_trash"] is False


@pytest.mark.parametrize("name", ["newsletters", "other"])
def test_creating_a_topic_with_an_existing_name_is_rejected(client, name):
    response = client.post("/topics", json={"name": name, "description": "Again."})

    assert response.status_code == 409
    assert response.json()["detail"] == f"A Topic named '{name}' already exists."
    topics = client.get("/topics").json()
    assert [topic["name"] for topic in topics].count(name) == 1
    assert next(t for t in topics if t["name"] == name)["description"] != "Again."


def _topic(client, name):
    return next(t for t in client.get("/topics").json() if t["name"] == name)


@pytest.mark.parametrize("name", ["promotions", "other"])
def test_auto_trash_can_be_toggled_on_and_off(client, name):
    on = client.patch(f"/topics/{name}", json={"auto_trash": True})

    assert on.status_code == 200
    assert on.json()["auto_trash"] is True
    assert _topic(client, name)["auto_trash"] is True

    off = client.patch(f"/topics/{name}", json={"auto_trash": False})

    assert off.json()["auto_trash"] is False
    assert _topic(client, name)["auto_trash"] is False


def test_toggling_an_unknown_topic_is_not_found(client):
    response = client.patch("/topics/nope", json={"auto_trash": True})

    assert response.status_code == 404


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"auto_trash": "yes"},
        {"auto_trash": True, "name": "renamed"},
        {"description": "New."},
    ],
)
def test_patch_only_accepts_auto_trash(client, payload):
    response = client.patch("/topics/receipts", json=payload)

    assert response.status_code == 422
    assert _topic(client, "receipts")["description"] != "New."
    assert "renamed" not in [t["name"] for t in client.get("/topics").json()]


@pytest.mark.parametrize("name", ["receipts", "other"])
def test_topics_cannot_be_deleted(client, name):
    response = client.delete(f"/topics/{name}")

    assert response.status_code == 405
    assert _topic(client, name)["name"] == name
