import sqlite3

from intelligent_email_service.db import SCHEMA, connect


def version_1_database(path: str) -> None:
    db = sqlite3.connect(path)
    db.executescript(SCHEMA)
    db.executemany(
        "INSERT INTO topics (name, description, auto_trash, created_at)"
        " VALUES (?, ?, ?, datetime('now'))",
        [
            ("newsletters", "Newsletters, digests and subscribed mailing lists.", 0),
            ("promotions", "Marketing, sales, offers and advertisements.", 1),
            ("other", "Anything that matches no other Topic.", 0),
            ("work", "My own work topic.", 1),
        ],
    )
    db.execute("PRAGMA user_version = 1")
    db.commit()
    db.close()


def test_upgrade_adds_new_seeded_topics_and_keeps_the_owners_own(tmp_path):
    path = str(tmp_path / "app.sqlite3")
    version_1_database(path)

    db = connect(path)

    topics = {
        row["name"]: (row["description"], row["auto_trash"])
        for row in db.execute("SELECT name, description, auto_trash FROM topics")
    }
    assert {"bills", "security", "travel", "personal"} <= set(topics)
    assert topics["work"] == ("My own work topic.", 1)
    assert "Priority for this topic - low: Always." in topics["promotions"][0]
    assert topics["promotions"][1] == 1
    assert db.execute("PRAGMA user_version").fetchone()[0] == 2
