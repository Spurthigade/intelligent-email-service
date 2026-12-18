import json
from dataclasses import replace
from datetime import datetime, timedelta

from intelligent_email_service.app import create_app
from intelligent_email_service.mailbox.base import MailboxError
from intelligent_email_service.services.classification import (
    CLASSIFICATION_PROMPT_KEY,
)
from intelligent_email_service.services.trash_digest import TRASH_DIGEST_PROMPT_KEY
from tests.api.test_sync import classify_as, conversation_ids, wait_for_sync
from tests.support import NOW, LocalClient


def auto_trash(client, topic: str, on: bool = True) -> None:
    assert client.patch(f"/topics/{topic}", json={"auto_trash": on}).status_code == 200


def summarize_as(llm, *summaries: str) -> None:
    llm.script(
        TRASH_DIGEST_PROMPT_KEY, *(json.dumps({"summary": s}) for s in summaries)
    )


def test_conversation_in_auto_trash_topic_is_trashed_during_sync(client, mailbox, llm):
    auto_trash(client, "promotions")
    classify_as(llm, "promotions", "low")
    summarize_as(llm, "A sale.")
    mailbox.add_email("c1", "shop@example.com", "Sale", "50% off", NOW - timedelta(1))
    mailbox.add_email("c1", "shop@example.com", "Re: Sale", "Last day", NOW)

    client.post("/sync")
    job = wait_for_sync(client)

    assert job["status"] == "succeeded"
    assert (job["classified"], job["trashed"]) == (1, 2)
    assert mailbox.is_trashed("c1")
    assert conversation_ids(client, "promotions") == set()


def test_sync_job_that_trashed_creates_one_digest_with_an_entry_per_email(
    client, mailbox, llm
):
    auto_trash(client, "promotions")
    classify_as(llm, "promotions", "low")
    summarize_as(llm, "Code SAVE50 gives 50% off until Dec 31.")
    mailbox.add_email("c1", "shop@example.com", "Sale", "SAVE50", NOW - timedelta(2))
    mailbox.add_email("c1", "shop@example.com", "Re: Sale", "Last day", NOW)
    mailbox.add_email("c2", "deals@example.com", "Deals", "Deals", NOW - timedelta(1))

    client.post("/sync")
    job = wait_for_sync(client)

    assert job["trashed"] == 3
    [digest] = client.get("/digests").json()
    assert (digest["sync_job_id"], digest["entry_count"]) == (job["id"], 3)
    detail = client.get(f"/digests/{digest['id']}").json()
    assert [(e["sender"], e["subject"]) for e in detail["entries"]] == [
        ("shop@example.com", "Sale"),
        ("deals@example.com", "Deals"),
        ("shop@example.com", "Re: Sale"),
    ]
    first = detail["entries"][0]
    assert first["summary"] == "Code SAVE50 gives 50% off until Dec 31."
    assert datetime.fromisoformat(first["received_at"]) == NOW - timedelta(2)


def test_sync_job_that_trashed_nothing_creates_no_digest(client, mailbox, llm):
    classify_as(llm, "promotions", "low")
    mailbox.add_email("c1", "shop@example.com", "Sale", "50% off", NOW - timedelta(1))

    client.post("/sync")
    job = wait_for_sync(client)

    assert job["trashed"] == 0
    assert not mailbox.is_trashed("c1")
    assert client.get("/digests").json() == []


def test_high_priority_conversation_is_never_auto_trashed(client, mailbox, llm):
    auto_trash(client, "promotions")
    classify_as(llm, "promotions", "high")
    mailbox.add_email("c1", "shop@example.com", "Act now", "Pay", NOW - timedelta(1))

    client.post("/sync")
    job = wait_for_sync(client)

    assert job["trashed"] == 0
    assert not mailbox.is_trashed("c1")
    assert conversation_ids(client, "promotions") == {"c1"}
    assert client.get("/digests").json() == []


def test_reply_to_trashed_conversation_is_trashed_again_with_its_own_entry(
    client, mailbox, llm, clock
):
    auto_trash(client, "promotions")
    classify_as(llm, "promotions", "low")
    summarize_as(llm, "A sale.")
    mailbox.add_email("c1", "shop@example.com", "Sale", "50% off", NOW - timedelta(1))
    client.post("/sync")
    first_job = wait_for_sync(client)

    clock.now = NOW + timedelta(hours=2)
    mailbox.add_email("c1", "shop@example.com", "Re: Sale", "Extended", NOW)
    client.post("/sync")
    job = wait_for_sync(client)

    assert (job["fetched"], job["classified"], job["trashed"]) == (1, 0, 1)
    assert mailbox.is_trashed("c1")
    assert conversation_ids(client, "promotions") == set()
    newest, oldest = client.get("/digests").json()
    assert (newest["sync_job_id"], newest["entry_count"]) == (job["id"], 1)
    assert (oldest["sync_job_id"], oldest["entry_count"]) == (first_job["id"], 1)
    [entry] = client.get(f"/digests/{newest['id']}").json()["entries"]
    assert entry["subject"] == "Re: Sale"


def test_turning_auto_trash_on_does_not_trash_already_classified_conversations(
    client, mailbox, llm, clock
):
    classify_as(llm, "promotions", "low")
    mailbox.add_email("c1", "shop@example.com", "Sale", "50% off", NOW - timedelta(1))
    client.post("/sync")
    wait_for_sync(client)

    auto_trash(client, "promotions")
    clock.now = NOW + timedelta(hours=2)
    mailbox.add_email("c1", "shop@example.com", "Re: Sale", "Extended", NOW)
    client.post("/sync")
    job = wait_for_sync(client)

    assert job["trashed"] == 0
    assert not mailbox.is_trashed("c1")
    assert conversation_ids(client, "promotions") == {"c1"}


def test_failed_classification_is_not_auto_trashed_even_if_other_is_auto_trash(
    client, mailbox, llm
):
    auto_trash(client, "other")
    llm.script(CLASSIFICATION_PROMPT_KEY, "not json")
    mailbox.add_email("c1", "a@example.com", "Hmm", "Hmm", NOW - timedelta(1))

    client.post("/sync")
    job = wait_for_sync(client)

    assert (job["failed"], job["trashed"]) == (1, 0)
    assert not mailbox.is_trashed("c1")
    assert conversation_ids(client, "other") == {"c1"}


def test_conversation_is_trashed_with_a_fallback_entry_when_summary_fails(
    client, mailbox, llm
):
    auto_trash(client, "promotions")
    classify_as(llm, "promotions", "low")
    llm.script(TRASH_DIGEST_PROMPT_KEY, "not json")
    mailbox.add_email("c1", "shop@example.com", "Sale", "50% off", NOW - timedelta(1))

    client.post("/sync")
    job = wait_for_sync(client)

    assert (job["status"], job["classified"], job["trashed"]) == ("succeeded", 1, 1)
    assert mailbox.is_trashed("c1")
    assert conversation_ids(client, "promotions") == set()
    [digest] = client.get("/digests").json()
    [entry] = client.get(f"/digests/{digest['id']}").json()["entries"]
    assert (entry["sender"], entry["subject"]) == ("shop@example.com", "Sale")
    assert datetime.fromisoformat(entry["received_at"]) == NOW - timedelta(1)
    assert entry["summary"] == "Summary unavailable."


def test_reply_to_trashed_conversation_is_trashed_even_when_summary_fails(
    client, mailbox, llm, clock
):
    auto_trash(client, "promotions")
    classify_as(llm, "promotions", "low")
    summarize_as(llm, "A sale.")
    mailbox.add_email("c1", "shop@example.com", "Sale", "50% off", NOW - timedelta(1))
    client.post("/sync")
    wait_for_sync(client)

    llm.script(TRASH_DIGEST_PROMPT_KEY, "not json")
    clock.now = NOW + timedelta(hours=2)
    mailbox.add_email("c1", "shop@example.com", "Re: Sale", "Extended", NOW)
    client.post("/sync")
    job = wait_for_sync(client)

    assert (job["status"], job["trashed"]) == ("succeeded", 1)
    assert mailbox.is_trashed("c1")
    newest, _ = client.get("/digests").json()
    [entry] = client.get(f"/digests/{newest['id']}").json()["entries"]
    assert (entry["subject"], entry["summary"]) == ("Re: Sale", "Summary unavailable.")


def test_digest_summaries_come_from_the_body_but_bodies_are_not_stored(
    client, deps, mailbox, llm
):
    auto_trash(client, "receipts")
    classify_as(llm, "receipts", "low")
    summarize_as(llm, "Paid $12.")
    body = "x" * 100 + " SECRET-BODY-MARKER $12"
    mailbox.add_email("c1", "shop@example.com", "Receipt", body, NOW - timedelta(1))

    client.post("/sync")
    wait_for_sync(client)

    digest_call = next(m for m in llm.calls if TRASH_DIGEST_PROMPT_KEY in m[0].content)
    assert "SECRET-BODY-MARKER" in digest_call[-1].content
    assert "SECRET-BODY-MARKER" not in "\n".join(deps.db.iterdump())


def test_digest_request_has_three_worked_examples_before_the_email(
    client, mailbox, llm
):
    auto_trash(client, "receipts")
    classify_as(llm, "receipts", "low")
    summarize_as(llm, "Paid $12.")
    mailbox.add_email("c1", "shop@example.com", "Receipt", "Paid $12", NOW)

    client.post("/sync")
    wait_for_sync(client)

    call = next(m for m in llm.calls if TRASH_DIGEST_PROMPT_KEY in m[0].content)
    assert [m.role for m in call] == ["system", *["user", "assistant"] * 3, "user"]
    assert "Paid $12" in call[-1].content


def test_deleting_a_digest_removes_only_the_apps_record(client, mailbox, llm):
    auto_trash(client, "promotions")
    classify_as(llm, "promotions", "low")
    summarize_as(llm, "A sale.")
    mailbox.add_email("c1", "shop@example.com", "Sale", "50% off", NOW - timedelta(1))
    client.post("/sync")
    wait_for_sync(client)
    [digest] = client.get("/digests").json()

    response = client.delete(f"/digests/{digest['id']}")

    assert response.status_code == 204
    assert client.get("/digests").json() == []
    assert client.get(f"/digests/{digest['id']}").status_code == 404
    assert client.delete(f"/digests/{digest['id']}").status_code == 404
    assert mailbox.is_trashed("c1")
    assert mailbox.sent == []


class TrashFailsMailbox:
    def __init__(self, mailbox) -> None:
        self.mailbox = mailbox
        self.broken = True

    def __getattr__(self, name):
        return getattr(self.mailbox, name)

    async def trash_conversation(self, conversation_id):
        if self.broken:
            raise MailboxError("Gmail is unreachable")
        await self.mailbox.trash_conversation(conversation_id)


def test_trashed_conversation_is_recorded_before_gmail_and_retried_next_sync(
    deps, mailbox, llm, clock
):
    flaky = TrashFailsMailbox(mailbox)
    with LocalClient(create_app(replace(deps, mailbox=flaky))) as client:
        auto_trash(client, "promotions")
        classify_as(llm, "promotions", "low")
        summarize_as(llm, "A sale.")
        mailbox.add_email("c1", "shop@example.com", "Sale", "50%", NOW - timedelta(1))

        client.post("/sync")
        failed = wait_for_sync(client)

        assert (failed["status"], failed["trashed"]) == ("failed", 0)
        assert not mailbox.is_trashed("c1")
        assert conversation_ids(client, "promotions") == set()
        [digest] = client.get("/digests").json()
        assert digest["entry_count"] == 1
        assert pending_entries(client) == ["Sale"]

        flaky.broken = False
        clock.now = NOW + timedelta(hours=1)
        client.post("/sync")
        job = wait_for_sync(client)

        assert (job["status"], job["classified"], job["trashed"]) == ("succeeded", 0, 1)
        assert mailbox.is_trashed("c1")
        assert len(client.get("/digests").json()) == 1
        assert pending_entries(client) == []


def pending_entries(client) -> list[str]:
    return [
        entry["subject"]
        for digest in client.get("/digests").json()
        for entry in client.get(f"/digests/{digest['id']}").json()["entries"]
        if entry["trash_pending"]
    ]


def sync_after(client, clock, hours: int) -> dict:
    clock.now = NOW + timedelta(hours=hours)
    client.post("/sync")
    return wait_for_sync(client)


def trash_a_sale(client, mailbox, llm, clock) -> None:
    auto_trash(client, "promotions")
    classify_as(llm, "promotions", "low")
    summarize_as(llm, "A sale.")
    mailbox.add_email("c1", "shop@example.com", "Sale", "50% off", NOW - timedelta(1))
    sync_after(client, clock, 0)


def test_conversation_restored_in_gmail_is_shown_again_and_not_retrashed(
    client, mailbox, llm, clock
):
    trash_a_sale(client, mailbox, llm, clock)
    mailbox.restore("c1")
    clock.now = NOW + timedelta(hours=1)
    client.post(
        "/conversations/c1/replies",
        json={"body": "I want this.", "to": "ann@example.com"},
    )

    job = sync_after(client, clock, 2)

    assert job["trashed"] == 0
    assert not mailbox.is_trashed("c1")
    assert conversation_ids(client, "promotions") == {"c1"}


def test_new_email_is_kept_once_auto_trash_is_off(client, mailbox, llm, clock):
    trash_a_sale(client, mailbox, llm, clock)
    auto_trash(client, "promotions", on=False)
    mailbox.add_email("c1", "shop@example.com", "Re: Sale", "Extended", NOW)

    job = sync_after(client, clock, 2)

    assert job["trashed"] == 0
    assert not mailbox.is_trashed("c1")
    assert conversation_ids(client, "promotions") == {"c1"}
    assert len(client.get("/digests").json()) == 1


def test_trashing_is_still_retried_after_the_sync_gave_up(deps, mailbox, llm, clock):
    flaky = TrashFailsMailbox(mailbox)
    with LocalClient(create_app(replace(deps, mailbox=flaky))) as client:
        trash_a_sale(client, mailbox, llm, clock)
        sync_after(client, clock, 1)
        assert sync_after(client, clock, 2)["status"] == "succeeded"
        assert sync_after(client, clock, 3)["status"] == "succeeded"
        assert pending_entries(client) == ["Sale"]

        flaky.broken = False
        job = sync_after(client, clock, 4)

        assert (job["trashed"], job["error"]) == (1, None)
        assert mailbox.is_trashed("c1")
        assert pending_entries(client) == []


def test_auto_trash_turned_off_before_trashing_finished_keeps_the_conversation(
    deps, mailbox, llm, clock
):
    flaky = TrashFailsMailbox(mailbox)
    with LocalClient(create_app(replace(deps, mailbox=flaky))) as client:
        trash_a_sale(client, mailbox, llm, clock)
        auto_trash(client, "promotions", on=False)
        flaky.broken = False

        sync_after(client, clock, 1)

        assert not mailbox.is_trashed("c1")
        assert conversation_ids(client, "promotions") == {"c1"}
        assert client.get("/digests").json() == []
