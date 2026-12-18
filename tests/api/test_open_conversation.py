import json
from dataclasses import replace
from datetime import timedelta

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
from tests.support import NOW, LocalClient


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


def test_opening_returns_live_emails_without_asking_the_model(client, mailbox, llm):
    add_thread(mailbox)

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
    assert body["assistant"] is None
    assert llm.calls == []


def test_assistance_returns_the_summary_and_suggested_reply(client, mailbox, llm):
    add_thread(mailbox)
    assist_with(llm, "Ann proposes meeting Friday at 3pm.", "Friday at 3pm is great.")

    response = client.post("/conversations/c1/assistance")

    assert response.status_code == 200
    assert response.json() == {
        "summary": "Ann proposes meeting Friday at 3pm.",
        "suggested_reply": "Friday at 3pm is great.",
    }


def test_the_request_names_the_owner_after_three_worked_examples(client, mailbox, llm):
    add_thread(mailbox)
    assist_with(llm)

    client.post("/conversations/c1/assistance")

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


def test_summary_and_reply_are_generated_only_on_request(client, mailbox, llm):
    add_thread(mailbox)
    sync_into_receipts(client, llm)
    assert not any(
        CONVERSATION_ASSISTANT_PROMPT_KEY in call[0].content for call in llm.calls
    )
    assist_with(llm)

    client.post("/conversations/c1/assistance")

    assert CONVERSATION_ASSISTANT_PROMPT_KEY in llm.calls[-1][0].content


def test_opening_never_stores_email_bodies(client, deps, mailbox, llm):
    add_thread(mailbox)
    sync_into_receipts(client, llm)
    assist_with(llm, "Summary text.", "Reply text.")

    client.get("/conversations/c1")
    client.post("/conversations/c1/assistance")

    dump = "\n".join(deps.db.iterdump())
    for text in ("Can we meet Friday?", "Which time?", "Summary text.", "Reply text."):
        assert text not in dump


def test_model_unreachable_is_a_clear_error(client, mailbox, llm):
    add_thread(mailbox)
    llm.script(CONVERSATION_ASSISTANT_PROMPT_KEY, LLMConnectionError("Ollama is down"))

    response = client.post("/conversations/c1/assistance")

    assert response.status_code == 502
    assert "Ollama is down" in response.json()["detail"]


def test_rejected_api_key_points_to_settings(client, mailbox, llm):
    add_thread(mailbox)
    llm.script(CONVERSATION_ASSISTANT_PROMPT_KEY, LLMAuthenticationError("401"))

    body = client.post("/conversations/c1/assistance").json()

    assert "Settings" in body["detail"]


def test_invalid_model_output_is_reported_as_an_error(client, mailbox, llm):
    add_thread(mailbox)
    llm.script(CONVERSATION_ASSISTANT_PROMPT_KEY, "not json")

    response = client.post("/conversations/c1/assistance")

    assert response.status_code == 502
    assert response.json()["detail"]


class BrokenMailbox:
    def __init__(self, error: Exception) -> None:
        self.error = error

    async def get_conversation(self, conversation_id):
        raise self.error

    async def mark_read(self, conversation_id):
        raise self.error

    async def send_reply(self, conversation_id, body, recipients):
        raise self.error

    async def own_address(self):
        raise self.error


def open_with_broken_mailbox(deps, error: Exception):
    app = create_app(replace(deps, mailbox=BrokenMailbox(error)))
    with LocalClient(app) as broken:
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


def assistant_calls(llm) -> int:
    return sum(
        CONVERSATION_ASSISTANT_PROMPT_KEY in messages[0].content
        for messages in llm.calls
    )


def test_reopening_reuses_the_summary_and_reply_without_asking_the_model(
    client, mailbox, llm
):
    add_thread(mailbox)
    assist_with(llm, "Ann proposes Friday.", "Friday works.")

    client.post("/conversations/c1/assistance")
    body = client.get("/conversations/c1").json()

    assert assistant_calls(llm) == 1
    assert body["assistant"]["summary"] == "Ann proposes Friday."


def test_a_new_email_or_another_model_asks_the_model_again(client, mailbox, llm):
    add_thread(mailbox)
    assist_with(llm, "First.", "First reply.")
    client.post("/conversations/c1/assistance")

    mailbox.add_email("c1", "ann@example.com", "Re: Meeting", "Or 4pm?", NOW)
    assist_with(llm, "Second.", "Second reply.")
    assert client.post("/conversations/c1/assistance").json()["summary"] == "Second."

    client.put("/settings/model", json={"provider": "ollama", "model": "other:1b"})
    assist_with(llm, "Third.", "Third reply.")
    assert client.post("/conversations/c1/assistance").json()["summary"] == "Third."
    assert assistant_calls(llm) == 3


def test_a_failed_summary_is_not_remembered(client, mailbox, llm):
    add_thread(mailbox)
    llm.script(CONVERSATION_ASSISTANT_PROMPT_KEY, LLMConnectionError("down"))
    client.post("/conversations/c1/assistance")

    assist_with(llm, "Back up.", "Reply.")

    assert client.post("/conversations/c1/assistance").json()["summary"] == "Back up."


def latest_email_id(client) -> str:
    return client.get("/conversations/c1").json()["emails"][-1]["id"]


def test_saved_draft_comes_back_on_reopen_until_the_reply_is_sent(
    client, deps, mailbox, llm
):
    add_thread(mailbox)
    assist_with(llm)
    assert client.get("/conversations/c1").json()["saved_draft"] is None
    saved = {
        "draft": "Friday at 3, MY-EDITED-DRAFT",
        "history": [
            {"role": "user", "content": "Shorter"},
            {"role": "assistant", "content": "Friday at 3."},
        ],
        "latest_email_id": latest_email_id(client),
    }

    assert client.put("/conversations/c1/draft", json=saved).status_code == 204

    reopened = client.get("/conversations/c1").json()
    assert (reopened["saved_draft"], reopened["draft_outdated"]) == (saved, False)
    assert "MY-EDITED-DRAFT" not in "\n".join(deps.db.iterdump())
    client.post(
        "/conversations/c1/replies",
        json={"body": "Friday at 3", "to": "ann@example.com"},
    )
    assert client.get("/conversations/c1").json()["saved_draft"] is None


def test_saved_draft_is_outdated_once_a_new_email_arrives(client, mailbox, llm):
    add_thread(mailbox)
    assist_with(llm)
    saved = {
        "draft": "Fine.",
        "history": [],
        "latest_email_id": latest_email_id(client),
    }
    client.put("/conversations/c1/draft", json=saved)

    mailbox.add_email("c1", "ann@example.com", "Re: Meeting", "Or 4pm?", NOW)
    reopened = client.get("/conversations/c1").json()

    assert (reopened["saved_draft"], reopened["draft_outdated"]) == (saved, True)


def test_a_new_unread_email_makes_the_conversation_unread_again(
    client, mailbox, llm, clock
):
    add_thread(mailbox)
    sync_into_receipts(client, llm)
    client.get("/conversations/c1")
    clock.now = NOW + timedelta(hours=1)
    client.post(
        "/conversations/c1/replies",
        json={"body": "Friday works.", "to": "ann@example.com"},
    )
    clock.now = NOW + timedelta(hours=2)
    sync_into_receipts(client, llm)
    [row] = client.get("/topics/receipts/conversations").json()
    assert row["is_read"] is True

    mailbox.add_email("c1", "ann@example.com", "Re: Meeting", "Or 4pm?", clock.now)
    clock.now = NOW + timedelta(hours=3)
    sync_into_receipts(client, llm)

    [row] = client.get("/topics/receipts/conversations").json()
    assert row["is_read"] is False
