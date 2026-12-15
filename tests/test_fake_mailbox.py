from datetime import timedelta

import pytest

from intelligent_email_service.mailbox.base import ConversationNotFoundError
from tests.support import NOW

SINCE = NOW - timedelta(days=3)


async def test_lists_conversations_with_emails_received_since_including_spam(
    mailbox,
):
    mailbox.add_email("recent", "a@example.com", "Hi", "Body", NOW)
    mailbox.add_email("spam", "x@spam.com", "Win", "Body", NOW, spam=True)
    mailbox.add_email("old", "b@example.com", "Old", "Body", SINCE - timedelta(1))

    assert sorted(await mailbox.list_conversation_ids(since=SINCE)) == [
        "recent",
        "spam",
    ]


async def test_a_trashed_conversation_is_listed_again_only_after_a_new_reply(
    mailbox,
):
    mailbox.add_email("c1", "a@example.com", "Hi", "Body", NOW - timedelta(1))
    await mailbox.trash_conversation("c1")

    assert mailbox.is_trashed("c1")
    assert await mailbox.list_conversation_ids(since=SINCE) == []

    mailbox.add_email("c1", "a@example.com", "Re: Hi", "Again", NOW)

    assert await mailbox.list_conversation_ids(since=SINCE) == ["c1"]
    assert not mailbox.is_trashed("c1")


async def test_get_conversation_returns_all_emails_ordered_by_received_time(
    mailbox,
):
    mailbox.add_email("c1", "b@example.com", "Re: Hi", "Second", NOW)
    mailbox.add_email("c1", "a@example.com", "Hi", "First", NOW - timedelta(days=30))

    conversation = await mailbox.get_conversation("c1")

    assert conversation.id == "c1"
    assert [email.body for email in conversation.emails] == ["First", "Second"]
    assert conversation.emails[0].sender == "a@example.com"
    assert conversation.emails[0].snippet == "First"


async def test_get_unknown_conversation_raises(mailbox):
    with pytest.raises(ConversationNotFoundError):
        await mailbox.get_conversation("missing")


async def test_mark_read(mailbox):
    mailbox.add_email("c1", "a@example.com", "Hi", "Body", NOW)
    assert not mailbox.is_read("c1")

    await mailbox.mark_read("c1")

    assert mailbox.is_read("c1")


async def test_reply_goes_to_latest_sender_in_the_same_conversation(mailbox):
    mailbox.add_email(
        "c1",
        "a@example.com",
        "Plans",
        "Lunch?",
        NOW,
        to=["me@example.com"],
        cc=["c@example.com"],
    )

    await mailbox.send_reply("c1", "Sure", reply_all=False)

    [sent] = mailbox.sent
    assert sent.conversation_id == "c1"
    assert sent.to == ["a@example.com"]
    assert sent.cc == []
    assert sent.subject == "Re: Plans"
    assert sent.body == "Sure"
    latest = (await mailbox.get_conversation("c1")).emails[-1]
    assert latest.sender == "me@example.com"
    assert latest.body == "Sure"


async def test_reply_all_includes_every_participant_except_me(mailbox):
    mailbox.add_email(
        "c1",
        "a@example.com",
        "Plans",
        "Lunch?",
        NOW,
        to=["me@example.com", "b@example.com"],
        cc=["c@example.com"],
    )

    await mailbox.send_reply("c1", "Sure", reply_all=True)

    [sent] = mailbox.sent
    assert sent.to == ["a@example.com", "b@example.com"]
    assert sent.cc == ["c@example.com"]
