import asyncio
import json
import threading
import time
from dataclasses import replace
from datetime import datetime, timedelta

from intelligent_email_service.app import create_app
from intelligent_email_service.db import connect
from intelligent_email_service.llm.exceptions import (
    LLMConnectionError,
    LLMModelNotFoundError,
    LLMTimeoutError,
)
from intelligent_email_service.mailbox.base import (
    ConversationNotFoundError,
    MailboxAuthError,
    MailboxError,
)
from intelligent_email_service.services.classification import (
    CLASSIFICATION_PROMPT_KEY,
)
from intelligent_email_service.services.sync import INTERRUPTED, STOPPED, SYNC_OVERLAP
from intelligent_email_service.store import sync_jobs
from tests.support import NOW, LocalClient

TERMINAL = {"succeeded", "failed"}


def wait_for_sync(client) -> dict:
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        job = client.get("/sync/current").json()
        if job and job["status"] in TERMINAL:
            return job
        time.sleep(0.01)
    raise AssertionError("Sync Job did not finish")


def classify_as(llm, topic: str, priority: str = "low") -> None:
    llm.script(
        CLASSIFICATION_PROMPT_KEY,
        json.dumps({"topic": topic, "priority": priority}),
    )


def test_no_sync_job_before_the_first_sync(client):
    response = client.get("/sync/current")

    assert response.status_code == 200
    assert response.json() is None


def test_sync_classifies_new_conversations_and_reports_counts(client, mailbox, llm):
    mailbox.add_email("c1", "shop@example.com", "Order", "Paid", NOW - timedelta(1))
    mailbox.add_email("c2", "news@example.com", "Weekly", "News", NOW - timedelta(2))
    classify_as(llm, "receipts")

    response = client.post("/sync")

    assert response.status_code == 202
    assert response.json()["status"] == "queued"
    job = wait_for_sync(client)
    assert job["status"] == "succeeded"
    assert (job["fetched"], job["classified"], job["failed"], job["trashed"]) == (
        2,
        2,
        0,
        0,
    )
    counts = {t["name"]: t["conversation_count"] for t in client.get("/topics").json()}
    assert counts["receipts"] == 2


def conversation_ids(client, topic: str) -> set[str]:
    return {c["id"] for c in client.get(f"/topics/{topic}/conversations").json()}


def test_first_sync_covers_the_last_three_days(client, mailbox, llm):
    mailbox.add_email("old", "a@example.com", "Old", "Old", NOW - timedelta(days=4))
    mailbox.add_email("new", "b@example.com", "New", "New", NOW - timedelta(days=2))
    classify_as(llm, "other")

    client.post("/sync")
    job = wait_for_sync(client)

    assert job["fetched"] == 1
    assert datetime.fromisoformat(job["window_start"]) == NOW - timedelta(days=3)
    assert conversation_ids(client, "other") == {"new"}


def test_later_sync_covers_everything_since_the_last_succeeded_sync_without_cap(
    client, mailbox, llm, clock
):
    classify_as(llm, "other")
    mailbox.add_email("c1", "a@example.com", "First", "Hi", NOW - timedelta(days=1))
    client.post("/sync")
    wait_for_sync(client)

    clock.now = NOW + timedelta(days=30)
    mailbox.add_email("c2", "b@example.com", "Mid", "Hi", NOW + timedelta(days=10))
    client.post("/sync")
    job = wait_for_sync(client)

    assert datetime.fromisoformat(job["window_start"]) == NOW - SYNC_OVERLAP
    assert (job["fetched"], job["classified"]) == (1, 1)
    assert conversation_ids(client, "other") == {"c1", "c2"}


def test_sync_includes_spam_and_excludes_trash(client, mailbox, llm):
    classify_as(llm, "other")
    mailbox.add_email("spam", "x@spam.test", "Win", "$", NOW - timedelta(1), spam=True)
    mailbox.add_email("bin", "y@example.com", "Gone", "Gone", NOW - timedelta(1))
    mailbox.add_email("inbox", "z@example.com", "Hi", "Hi", NOW - timedelta(1))
    client.portal.call(mailbox.trash_conversation, "bin")

    client.post("/sync")
    job = wait_for_sync(client)

    assert job["fetched"] == 2
    assert conversation_ids(client, "other") == {"spam", "inbox"}


def test_new_conversation_is_classified_on_its_first_email_even_outside_the_window(
    client, mailbox, llm
):
    classify_as(llm, "receipts", "medium")
    mailbox.add_email(
        "c1",
        "me@example.com",
        "Invoice?",
        "Old self-sent question",
        NOW - timedelta(days=10),
        to=["shop@example.com"],
    )
    mailbox.add_email("c1", "shop@example.com", "Re: Invoice?", "Reply", NOW)

    client.post("/sync")
    job = wait_for_sync(client)

    assert (job["fetched"], job["classified"]) == (1, 1)
    [messages] = llm.calls
    assert "Old self-sent question" in messages[-1].content
    assert "Reply" not in messages[-1].content
    [row] = client.get("/topics/receipts/conversations").json()
    assert (row["priority"], row["first_sender"], row["subject"]) == (
        "medium",
        "me@example.com",
        "Invoice?",
    )
    assert row["email_count"] == 2
    assert row["classification_failed"] is False


def test_known_conversation_only_has_its_metadata_updated(client, mailbox, llm, clock):
    classify_as(llm, "receipts", "low")
    mailbox.add_email("c1", "shop@example.com", "Order", "Paid", NOW - timedelta(1))
    client.post("/sync")
    wait_for_sync(client)

    classify_as(llm, "social", "high")
    clock.now = NOW + timedelta(hours=2)
    reply_at = NOW + timedelta(hours=1)
    mailbox.add_email("c1", "friend@example.com", "Re: Order", "Shipped", reply_at)
    client.post("/sync")
    job = wait_for_sync(client)

    assert (job["fetched"], job["classified"], job["failed"]) == (1, 0, 0)
    assert len(llm.calls) == 1
    [row] = client.get("/topics/receipts/conversations").json()
    assert (row["priority"], row["first_sender"]) == ("low", "shop@example.com")
    assert row["email_count"] == 2
    assert row["snippet"] == "Shipped"
    assert datetime.fromisoformat(row["latest_received_at"]) == reply_at


def test_email_bodies_are_never_written_to_the_database(client, deps, mailbox, llm):
    classify_as(llm, "other")
    body = "x" * 100 + " SECRET-BODY-MARKER"
    mailbox.add_email("c1", "a@example.com", "Hi", body, NOW - timedelta(1))

    client.post("/sync")
    wait_for_sync(client)

    assert conversation_ids(client, "other") == {"c1"}
    assert "SECRET-BODY-MARKER" not in "\n".join(deps.db.iterdump())


def test_failed_classification_goes_to_other_and_is_never_retried(
    client, mailbox, llm, clock
):
    llm.script(CLASSIFICATION_PROMPT_KEY, "not json")
    mailbox.add_email("c1", "a@example.com", "Hmm", "Hmm", NOW - timedelta(1))

    client.post("/sync")
    job = wait_for_sync(client)

    assert job["status"] == "succeeded"
    assert (job["fetched"], job["classified"], job["failed"]) == (1, 0, 1)
    [failed] = client.get("/topics/other/conversations").json()
    assert (failed["id"], failed["classification_failed"]) == ("c1", True)
    assert failed["priority"] == "low"

    calls = len(llm.calls)
    clock.now = NOW + timedelta(hours=1)
    mailbox.add_email("c1", "a@example.com", "Re: Hmm", "More", NOW)
    client.post("/sync")
    wait_for_sync(client)

    assert len(llm.calls) == calls
    assert conversation_ids(client, "other") == {"c1"}


class GatedMailbox:
    def __init__(self, mailbox) -> None:
        self.mailbox = mailbox
        self.gate = threading.Event()

    async def list_conversation_ids(self, *, since):
        while not self.gate.is_set():
            await asyncio.sleep(0.005)
        return await self.mailbox.list_conversation_ids(since=since)

    async def get_conversation(self, conversation_id):
        return await self.mailbox.get_conversation(conversation_id)


def test_only_one_sync_job_runs_at_a_time(deps, mailbox, llm):
    classify_as(llm, "other")
    mailbox.add_email("c1", "a@example.com", "Hi", "Hi", NOW - timedelta(1))
    gated = GatedMailbox(mailbox)

    with LocalClient(create_app(replace(deps, mailbox=gated))) as client:
        first = client.post("/sync")
        second = client.post("/sync")

        assert second.status_code == 409
        assert second.json()["id"] == first.json()["id"]
        assert second.json()["status"] in ("queued", "running")

        gated.gate.set()
        job = wait_for_sync(client)
        assert (job["id"], job["status"]) == (first.json()["id"], "succeeded")
        assert client.post("/sync").status_code == 202
        wait_for_sync(client)


def test_job_updates_are_pushed_over_sse(client, mailbox, llm):
    classify_as(llm, "other")
    mailbox.add_email("c1", "a@example.com", "Hi", "Hi", NOW - timedelta(1))
    mailbox.add_email("c2", "b@example.com", "Yo", "Yo", NOW - timedelta(1))

    with client.stream("GET", "/sync/events") as stream:
        assert stream.headers["content-type"].startswith("text/event-stream")
        lines = stream.iter_lines()
        assert next(lines) == ": connected"
        job_id = client.post("/sync").json()["id"]
        updates = []
        for line in lines:
            if line.startswith("data: "):
                updates.append(json.loads(line.removeprefix("data: ")))
                if updates[-1]["status"] in TERMINAL:
                    break

    assert {update["id"] for update in updates} == {job_id}
    statuses = [update["status"] for update in updates]
    assert statuses[:2] == ["queued", "running"]
    assert statuses[-1] == "succeeded"
    assert [u["fetched"] for u in updates if u["status"] == "running"][-1] == 2
    assert (updates[-1]["fetched"], updates[-1]["classified"]) == (2, 2)


class BrokenMailbox:
    def __init__(self, mailbox) -> None:
        self.mailbox = mailbox
        self.broken = True

    async def list_conversation_ids(self, *, since):
        if self.broken:
            raise MailboxError("Gmail is unreachable")
        return await self.mailbox.list_conversation_ids(since=since)

    async def get_conversation(self, conversation_id):
        return await self.mailbox.get_conversation(conversation_id)


def test_mailbox_error_fails_the_job_and_does_not_advance_the_window(
    deps, mailbox, llm, clock
):
    classify_as(llm, "other")
    mailbox.add_email("c1", "a@example.com", "Hi", "Hi", NOW - timedelta(days=2))
    broken = BrokenMailbox(mailbox)

    with LocalClient(create_app(replace(deps, mailbox=broken))) as client:
        client.post("/sync")
        job = wait_for_sync(client)

        assert job["status"] == "failed"
        assert job["error"] == "Gmail is unreachable"
        assert job["finished_at"] is not None

        broken.broken = False
        clock.now = NOW + timedelta(hours=1)
        client.post("/sync")
        job = wait_for_sync(client)

    assert job["status"] == "succeeded"
    assert datetime.fromisoformat(job["window_start"]) == clock.now - timedelta(3)
    assert job["fetched"] == 1


def test_unreachable_model_fails_the_job_instead_of_failing_classifications(
    client, mailbox, llm
):
    llm.script(CLASSIFICATION_PROMPT_KEY, LLMConnectionError("Ollama is down"))
    mailbox.add_email("c1", "a@example.com", "Hi", "Hi", NOW - timedelta(1))

    client.post("/sync")
    job = wait_for_sync(client)

    assert job["status"] == "failed"
    assert job["error"] == "Ollama is down"
    assert conversation_ids(client, "other") == set()


class VanishingMailbox:
    """Lists `vanished` but reports it gone when it is fetched."""

    def __init__(self, mailbox, vanished: str) -> None:
        self.mailbox = mailbox
        self.vanished = vanished

    async def list_conversation_ids(self, *, since):
        ids = await self.mailbox.list_conversation_ids(since=since)
        return sorted([*ids, self.vanished])

    async def get_conversation(self, conversation_id):
        if conversation_id == self.vanished:
            raise ConversationNotFoundError(conversation_id)
        return await self.mailbox.get_conversation(conversation_id)


def test_conversation_deleted_during_sync_is_skipped(deps, mailbox, llm):
    classify_as(llm, "other")
    mailbox.add_email("c1", "a@example.com", "Hi", "Hi", NOW - timedelta(days=1))
    vanishing = VanishingMailbox(mailbox, "gone")

    with LocalClient(create_app(replace(deps, mailbox=vanishing))) as client:
        client.post("/sync")
        job = wait_for_sync(client)

        assert (job["status"], job["fetched"], job["classified"]) == (
            "succeeded",
            1,
            1,
        )
        assert conversation_ids(client, "other") == {"c1"}


class OneBrokenConversationMailbox:
    def __init__(self, mailbox, broken: str, error: Exception) -> None:
        self.mailbox = mailbox
        self.broken = broken
        self.error = error

    async def list_conversation_ids(self, *, since):
        return await self.mailbox.list_conversation_ids(since=since)

    async def get_conversation(self, conversation_id):
        if conversation_id == self.broken:
            raise self.error
        return await self.mailbox.get_conversation(conversation_id)


def test_one_conversation_error_does_not_stop_the_others_and_is_retried(
    deps, mailbox, llm, clock
):
    classify_as(llm, "other")
    for cid in ("c1", "bad", "c2"):
        mailbox.add_email(cid, "a@example.com", "Hi", "Hi", NOW - timedelta(1))
    flaky = OneBrokenConversationMailbox(mailbox, "bad", MailboxError("Gmail 503"))

    with LocalClient(create_app(replace(deps, mailbox=flaky))) as client:
        client.post("/sync")
        job = wait_for_sync(client)

        assert (job["status"], job["classified"]) == ("failed", 2)
        assert job["error"].startswith("1 Conversation(s) couldn't be synced")
        assert job["error"].endswith("First error: Gmail 503")
        assert conversation_ids(client, "other") == {"c1", "c2"}

        flaky.broken = None
        clock.now = NOW + timedelta(hours=1)
        client.post("/sync")
        job = wait_for_sync(client)

    assert (job["status"], job["classified"]) == ("succeeded", 1)
    assert conversation_ids(client, "other") == {"c1", "bad", "c2"}


def test_rejected_gmail_login_stops_the_sync_at_once(deps, mailbox, llm):
    classify_as(llm, "other")
    mailbox.add_email("bad", "a@example.com", "Hi", "Hi", NOW - timedelta(1))
    broken = OneBrokenConversationMailbox(
        mailbox, "bad", MailboxAuthError("Sign in again")
    )

    with LocalClient(create_app(replace(deps, mailbox=broken))) as client:
        client.post("/sync")
        job = wait_for_sync(client)

    assert (job["status"], job["error"]) == ("failed", "Sign in again")


def sync_at(client, clock, hours: int) -> dict:
    clock.now = NOW + timedelta(hours=hours)
    client.post("/sync")
    return wait_for_sync(client)


def test_model_error_on_the_third_sync_is_a_failed_classification(
    client, mailbox, llm, clock
):
    llm.script(CLASSIFICATION_PROMPT_KEY, LLMTimeoutError("Ollama timed out"))
    mailbox.add_email("c1", "a@example.com", "Huge", "Long", NOW - timedelta(1))

    assert sync_at(client, clock, 0)["status"] == "failed"
    assert sync_at(client, clock, 1)["status"] == "failed"
    job = sync_at(client, clock, 2)

    assert (job["status"], job["classified"], job["failed"]) == ("succeeded", 0, 1)
    [row] = client.get("/topics/other/conversations").json()
    assert (row["id"], row["classification_failed"]) == ("c1", True)
    calls = len(llm.calls)
    assert sync_at(client, clock, 3)["status"] == "succeeded"
    assert len(llm.calls) == calls


def test_sync_gives_up_on_a_conversation_gmail_fails_three_times(
    deps, mailbox, llm, clock
):
    classify_as(llm, "other")
    mailbox.add_email("c1", "a@example.com", "Hi", "Hi", NOW - timedelta(1))
    mailbox.add_email("bad", "b@example.com", "Hi", "Hi", NOW - timedelta(1))
    flaky = OneBrokenConversationMailbox(mailbox, "bad", MailboxError("Gmail 500"))

    with LocalClient(create_app(replace(deps, mailbox=flaky))) as client:
        assert sync_at(client, clock, 0)["status"] == "failed"
        assert sync_at(client, clock, 1)["status"] == "failed"
        third = sync_at(client, clock, 2)
        fourth = sync_at(client, clock, 3)

        assert third["status"] == "succeeded"
        assert third["error"] == (
            "Gave up on 1 Conversation(s) after 3 tries. First error: Gmail 500"
        )
        assert datetime.fromisoformat(fourth["window_start"]) == (
            clock.now - timedelta(hours=1) - SYNC_OVERLAP
        )
        assert conversation_ids(client, "other") == {"c1"}


def test_stopping_the_app_mid_sync_marks_the_job_failed(deps, mailbox, llm):
    classify_as(llm, "other")
    mailbox.add_email("c1", "a@example.com", "Hi", "Hi", NOW - timedelta(1))
    gated = GatedMailbox(mailbox)

    with LocalClient(create_app(replace(deps, mailbox=gated))) as client:
        client.post("/sync")

    job = sync_jobs.latest_job(deps.db)
    assert (job.status, job.error) == ("failed", INTERRUPTED)
    assert job.finished_at is not None


def test_job_left_running_by_a_killed_app_is_failed_on_start(
    tmp_path, deps, mailbox, llm, clock
):
    path = str(tmp_path / "app.sqlite3")
    killed = connect(path)
    sync_jobs.save_job(
        killed,
        sync_jobs.create_job(killed).model_copy(
            update={"status": "running", "window_start": NOW - timedelta(3)}
        ),
    )
    killed.close()
    classify_as(llm, "other")
    mailbox.add_email("c1", "a@example.com", "Hi", "Hi", NOW - timedelta(days=2))

    with LocalClient(create_app(replace(deps, db=connect(path)))) as client:
        job = client.get("/sync/current").json()
        assert (job["status"], job["error"]) == ("failed", INTERRUPTED)

        clock.now = NOW + timedelta(hours=1)
        client.post("/sync")
        job = wait_for_sync(client)

    assert job["status"] == "succeeded"
    assert datetime.fromisoformat(job["window_start"]) == clock.now - timedelta(3)
    assert job["fetched"] == 1


def test_missing_model_stops_every_sync_without_failing_classifications(
    client, mailbox, llm, clock
):
    llm.script(CLASSIFICATION_PROMPT_KEY, LLMModelNotFoundError("No such model"))
    mailbox.add_email("c1", "a@example.com", "Hi", "Hi", NOW - timedelta(1))

    for hours in range(4):
        job = sync_at(client, clock, hours)
        assert (job["status"], job["error"]) == ("failed", "No such model")

    assert conversation_ids(client, "other") == set()


class SlowConversationMailbox(GatedMailbox):
    """Hangs on `c2` until the gate opens."""

    async def list_conversation_ids(self, *, since):
        return await self.mailbox.list_conversation_ids(since=since)

    async def get_conversation(self, conversation_id):
        while conversation_id == "c2" and not self.gate.is_set():
            await asyncio.sleep(0.005)
        return await self.mailbox.get_conversation(conversation_id)


def test_stopping_a_sync_keeps_what_is_done_and_the_next_sync_does_the_rest(
    deps, mailbox, llm, clock
):
    classify_as(llm, "other")
    for cid in ("c1", "c2"):
        mailbox.add_email(cid, "a@example.com", "Hi", "Hi", NOW - timedelta(1))
    slow = SlowConversationMailbox(mailbox)

    with LocalClient(create_app(replace(deps, mailbox=slow))) as client:
        client.post("/sync")
        deadline = time.monotonic() + 5
        while not conversation_ids(client, "other") and time.monotonic() < deadline:
            time.sleep(0.01)

        stopped = client.post("/sync/stop").json()

        assert (stopped["status"], stopped["error"]) == ("failed", STOPPED)
        assert client.get("/sync/current").json() == stopped
        assert conversation_ids(client, "other") == {"c1"}
        slow.gate.set()
        job = sync_at(client, clock, 1)
        assert (job["status"], job["classified"]) == ("succeeded", 1)
        assert conversation_ids(client, "other") == {"c1", "c2"}


def test_stopping_when_nothing_runs_changes_nothing(client):
    assert client.post("/sync/stop").json() is None
    client.post("/sync")
    job = wait_for_sync(client)

    assert client.post("/sync/stop").json() == job


def test_email_gmail_listed_late_is_picked_up_by_the_next_sync(
    client, mailbox, llm, clock
):
    classify_as(llm, "other")
    mailbox.add_email("c1", "a@example.com", "Hi", "Hi", NOW - timedelta(minutes=2))
    assert sync_at(client, clock, 0)["fetched"] == 1

    mailbox.add_email("late", "b@example.com", "Yo", "Yo", NOW - timedelta(minutes=1))
    job = sync_at(client, clock, 1)

    assert (job["fetched"], job["classified"]) == (1, 1)
    assert conversation_ids(client, "other") == {"c1", "late"}
