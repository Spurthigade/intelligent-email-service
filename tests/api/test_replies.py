from dataclasses import replace
from datetime import timedelta

import pytest

from intelligent_email_service.app import create_app
from intelligent_email_service.mailbox.base import MailboxError
from intelligent_email_service.mailbox.fake import SentReply
from tests.api.test_open_conversation import (
    BrokenMailbox,
    add_thread,
    assist_with,
    sync_into_receipts,
)
from tests.api.test_sync import classify_as, wait_for_sync
from tests.support import NOW, LocalClient


def send(client, conversation_id: str = "c1", body: str = "See you then.", **extra):
    return client.post(
        f"/conversations/{conversation_id}/replies",
        json={"body": body, "to": "ann@example.com", **extra},
    )


def test_reply_goes_to_the_sender_in_the_same_conversation(client, mailbox):
    add_thread(mailbox)

    response = send(client)

    assert response.status_code == 204
    assert mailbox.sent == [
        SentReply("c1", ["ann@example.com"], [], "Re: Meeting", "See you then.")
    ]


def test_reply_goes_to_exactly_the_addresses_given(client, mailbox):
    add_thread(mailbox)

    send(
        client, to='"Doe, Bob" <bob@example.com>, dan@example.com,', cc="José <j@x.com>"
    )

    [sent] = mailbox.sent
    assert sent.to == ['"Doe, Bob" <bob@example.com>', "dan@example.com"]
    assert sent.cc == ["José <j@x.com>"]


def test_an_email_arriving_before_sending_does_not_change_the_recipients(
    client, mailbox, clock
):
    add_thread(mailbox)
    mailbox.add_email("c1", "bob@example.com", "Re: Meeting", "Me too", clock())

    send(client)

    [sent] = mailbox.sent
    assert sent.to == ["ann@example.com"]


@pytest.mark.parametrize(
    "recipients",
    [
        {"to": ""},
        {"to": " , "},
        {"to": "ann"},
        {"to": "ann@example.com bob@example.com"},
        {"to": "ann@example.com; bob@example.com"},
        {"to": "ann@example.com, bob"},
        {"to": "ann@example.com\nBcc: eve@example.com"},
        {"cc": "bob"},
    ],
)
def test_invalid_recipients_are_rejected_with_a_message(client, mailbox, recipients):
    add_thread(mailbox)

    response = send(client, **recipients)

    assert response.status_code == 422
    assert isinstance(response.json()["detail"], str)
    assert mailbox.sent == []


def test_a_blank_reply_is_rejected(client, mailbox):
    add_thread(mailbox)

    response = send(client, body="")

    assert response.status_code == 422
    assert mailbox.sent == []


def test_replying_keeps_the_conversation_in_its_topic(client, mailbox, llm, clock):
    add_thread(mailbox)
    sync_into_receipts(client, llm)
    clock.now += timedelta(minutes=5)

    send(client)
    classify_as(llm, "newsletters", "high")
    clock.now += timedelta(minutes=5)
    client.post("/sync")
    wait_for_sync(client)

    [row] = client.get("/topics/receipts/conversations").json()
    assert row["id"] == "c1"
    assert row["email_count"] == 4
    assert row["priority"] == "low"
    assert client.get("/topics/newsletters/conversations").json() == []


def test_unknown_conversation_is_not_found(client):
    response = send(client, "missing")

    assert response.status_code == 404


def test_mailbox_unreachable_is_a_clear_error(deps):
    broken = replace(deps, mailbox=BrokenMailbox(MailboxError("Couldn't reach Gmail")))
    with LocalClient(create_app(broken)) as client:
        response = send(client)

    assert response.status_code == 502
    assert response.json()["detail"] == "Couldn't send the reply: Couldn't reach Gmail"


def add_thread_ending_with_my_email(mailbox) -> None:
    mailbox.add_email(
        "c3",
        "Ann <ann@example.com>",
        "Plans",
        "Lunch?",
        NOW - timedelta(2),
        to=["me@example.com", "bob@example.com"],
        cc=["cat@example.com"],
    )
    mailbox.add_email(
        "c3",
        "Me <me@example.com>",
        "Re: Plans",
        "Following up.",
        NOW - timedelta(1),
        to=["ann@example.com", "bob@example.com"],
        cc=["cat@example.com"],
    )


def test_after_my_own_email_the_drawer_shows_its_recipients(client, mailbox, llm):
    add_thread_ending_with_my_email(mailbox)
    assist_with(llm)

    opened = client.get("/conversations/c3").json()

    assert opened["recipients"] == {
        "to": ["ann@example.com", "bob@example.com"],
        "cc": [],
    }
    assert opened["reply_all_recipients"] == {
        "to": ["ann@example.com", "bob@example.com"],
        "cc": ["cat@example.com"],
    }


def test_names_are_readable_in_the_suggested_recipients(client, mailbox):
    mailbox.add_email("c4", "José Díaz <jose@example.com>", "Hola", "Hi", NOW)

    opened = client.get("/conversations/c4").json()

    assert opened["recipients"]["to"] == ["José Díaz <jose@example.com>"]
