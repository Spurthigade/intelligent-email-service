def test_seeded_topics_are_listed_with_auto_trash_off_and_no_conversations(client):
    response = client.get("/topics")

    assert response.status_code == 200
    topics = response.json()
    assert [topic["name"] for topic in topics] == [
        "newsletters",
        "promotions",
        "receipts",
        "social",
        "other",
    ]
    assert all(topic["auto_trash"] is False for topic in topics)
    assert all(topic["conversation_count"] == 0 for topic in topics)
    assert all(topic["description"] for topic in topics)
