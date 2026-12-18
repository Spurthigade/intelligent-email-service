import json
from dataclasses import replace
from datetime import timedelta

from fastapi.testclient import TestClient

from intelligent_email_service.app import create_app
from intelligent_email_service.llm.exceptions import (
    LLMAuthenticationError,
    LLMConnectionError,
)
from intelligent_email_service.mailbox.base import MailboxAuthError, MailboxError
from intelligent_email_service.services.conversations import (
    CONVERSATION_ASSISTANT_PROMPT_KEY,
)
from tests.api.test_sync import classify_as, wait_for_sync
from tests.support import NOW


def assist_with(
    llm, summary: str = "They want a meeting.", reply: str = "Sure."
) -> None:
    llm.script(
        CONVERSATION_ASSISTANT_PROMPT_KEY,
        json.dumps({"summary": summary, "suggested_reply": reply}),
    )


def add_thread(mailbox) -> None:
    mailbox.add_email(
        "c1", "ann@example.com", "Meeting", "Can we meet Friday?", NOW - timedelta(2)
    )
    mailbox.add_email(
        "c1",
        "me@example.com",
        "Re: Meeting",
        "Which time?",
        NOW - timedelta(1),
        to=["ann@example.com"],
    )
    mailbox.add_email(
        "c1", "ann@example.com", "Re: Meeting", "3pm works.", NOW - timedelta(hours=1)
    )


def test_opening_returns_live_emails_summary_and_suggested_reply(client, mailbox, llm):
    add_thread(mailbox)
    assist_with(llm, "Ann proposes meeting Friday at 3pm.", "Friday at 3pm is great.")

    response = client.get("/conversations/c1")

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == "c1"
    assert body["subject"] == "Meeting"
    assert [e["body"] for e in body["emails"]] == [
        "Can we meet Friday?",
        "Which time?",
        "3pm works.",
    ]
    assert body["emails"][0]["sender"] == "ann@example.com"
    assert body["recipients"] == {"to": ["ann@example.com"], "cc": []}
    assert body["assistant"] == {
        "summary": "Ann proposes meeting Friday at 3pm.",
        "suggested_reply": "Friday at 3pm is great.",
    }
    assert body["assistant_error"] is None


def test_the_request_names_the_owner_after_three_worked_examples(client, mailbox, llm):
    add_thread(mailbox)
    assist_with(llm)

    client.get("/conversations/c1")

    messages = llm.calls[-1]
    assert [m.role for m in messages] == ["system", *["user", "assistant"] * 3, "user"]
    assert messages[-1].content.startswith("Mailbox owner: me@example.com\n")
    assert "3pm works." in messages[-1].content
    replies = [json.loads(m.content)["suggested_reply"] for m in messages[2:-1:2]]
    assert not any("Alex" in r for r in replies)


def sync_into_receipts(client, llm) -> None:
    classify_as(llm, "receipts")
    client.post("/sync")
    wait_for_sync(client)


def test_opening_marks_the_conversation_read_in_mailbox_and_table(client, mailbox, llm):
    add_thread(mailbox)
    sync_into_receipts(client, llm)
    [row] = client.get("/topics/receipts/conversations").json()
    assert row["is_read"] is False
    assist_with(llm)

    client.get("/conversations/c1")

    assert mailbox.is_read("c1")
    [row] = client.get("/topics/receipts/conversations").json()
    assert row["is_read"] is True


def test_summary_and_reply_are_generated_only_on_open(client, mailbox, llm):
    add_thread(mailbox)
    sync_into_receipts(client, llm)
    assert not any(
        CONVERSATION_ASSISTANT_PROMPT_KEY in call[0].content for call in llm.calls
    )
    assist_with(llm)

    client.get("/conversations/c1")

    assert CONVERSATION_ASSISTANT_PROMPT_KEY in llm.calls[-1][0].content


def test_opening_never_stores_email_bodies(client, deps, mailbox, llm):
    add_thread(mailbox)
    sync_into_receipts(client, llm)
    assist_with(llm, "Summary text.", "Reply text.")

    client.get("/conversations/c1")

    dump = "\n".join(deps.db.iterdump())
    for text in ("Can we meet Friday?", "Which time?", "Summary text.", "Reply text."):
        assert text not in dump


def test_model_unreachable_still_shows_emails_with_a_clear_error(client, mailbox, llm):
    add_thread(mailbox)
    llm.script(CONVERSATION_ASSISTANT_PROMPT_KEY, LLMConnectionError("Ollama is down"))

    response = client.get("/conversations/c1")

    assert response.status_code == 200
    body = response.json()
    assert len(body["emails"]) == 3
    assert body["assistant"] is None
    assert "Ollama is down" in body["assistant_error"]
    assert mailbox.is_read("c1")


def test_rejected_api_key_points_to_settings(client, mailbox, llm):
    add_thread(mailbox)
    llm.script(CONVERSATION_ASSISTANT_PROMPT_KEY, LLMAuthenticationError("401"))

    body = client.get("/conversations/c1").json()

    assert "Settings" in body["assistant_error"]


def test_invalid_model_output_is_reported_as_an_error(client, mailbox, llm):
    add_thread(mailbox)
    llm.script(CONVERSATION_ASSISTANT_PROMPT_KEY, "not json")

    body = client.get("/conversations/c1").json()

    assert body["assistant"] is None
    assert body["assistant_error"]


class BrokenMailbox:
    def __init__(self, error: Exception) -> None:
        self.error = error

    async def get_conversation(self, conversation_id):
        raise self.error

    async def mark_read(self, conversation_id):
        raise self.error

    async def send_reply(self, conversation_id, body, *, reply_all):
        raise self.error

    async def own_address(self):
        raise self.error


def open_with_broken_mailbox(deps, error: Exception):
    app = create_app(replace(deps, mailbox=BrokenMailbox(error)))
    with TestClient(app) as broken:
        return broken.get("/conversations/c1")


def test_mailbox_unreachable_is_a_clear_error(deps):
    response = open_with_broken_mailbox(deps, MailboxError("Couldn't reach Gmail"))

    assert response.status_code == 502
    assert "Couldn't reach Gmail" in response.json()["detail"]


def test_rejected_login_asks_to_sign_in_again(deps):
    response = open_with_broken_mailbox(
        deps, MailboxAuthError("Google rejected the saved login; sign in again")
    )

    assert response.status_code == 401
    assert "sign in again" in response.json()["detail"]


def test_unknown_conversation_is_not_found(client):
    response = client.get("/conversations/missing")

    assert response.status_code == 404
