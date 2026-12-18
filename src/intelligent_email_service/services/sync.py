import asyncio
from collections.abc import Callable
from datetime import datetime, timedelta
from sqlite3 import Connection

from intelligent_email_service.llm.base import LLMClient
from intelligent_email_service.llm.exceptions import (
    LLMAuthenticationError,
    LLMConnectionError,
    LLMError,
    LLMStructuredOutputError,
)
from intelligent_email_service.llm.structured import StructuredLLMClient
from intelligent_email_service.mailbox.base import (
    ConversationNotFoundError,
    Mailbox,
    MailboxAuthError,
)
from intelligent_email_service.models.classification import (
    OTHER_TOPIC,
    Classification,
    Priority,
    Topic,
)
from intelligent_email_service.models.digest import DigestEntry
from intelligent_email_service.models.email import Email
from intelligent_email_service.services.classification import ClassificationService
from intelligent_email_service.services.trash_digest import (
    TrashDigestWriter,
    fallback_entry,
)
from intelligent_email_service.store import (
    conversations,
    digests,
    sync_attempts,
    sync_jobs,
)
from intelligent_email_service.store.sync_jobs import SyncJob
from intelligent_email_service.store.topics import load_topics

FIRST_SYNC_WINDOW = timedelta(days=3)
MAX_CONCURRENT_CONVERSATIONS = 4
INTERRUPTED = "Interrupted: the app stopped during the Sync."
FAILED_CLASSIFICATION = Classification(topic=OTHER_TOPIC, priority=Priority.LOW)
# Errors that would hit every Conversation, so the Sync stops at once.
STOPS_THE_SYNC = (MailboxAuthError, LLMAuthenticationError, LLMConnectionError)


# On the last try, a model error is a Failed Classification instead of a retry.
MAX_SYNC_ATTEMPTS = 3


class ConversationErrors(Exception):
    def __init__(self, errors: list[Exception]) -> None:
        super().__init__(
            f"{len(errors)} Conversation(s) couldn't be synced and will be retried"
            f" on the next Sync. First error: {errors[0]}"
        )


def _given_up(errors: list[Exception]) -> str:
    return (
        f"Gave up on {len(errors)} Conversation(s) after {MAX_SYNC_ATTEMPTS} tries."
        f" First error: {errors[0]}"
    )


class SyncJobs:
    def __init__(
        self,
        db: Connection,
        mailbox: Mailbox,
        llm: LLMClient,
        clock: Callable[[], datetime],
    ) -> None:
        self._db = db
        self._mailbox = mailbox
        self._clock = clock
        structured = StructuredLLMClient(llm)
        self._classifier = ClassificationService(structured)
        self._digest_writer = TrashDigestWriter(structured)
        self._task: asyncio.Task[None] | None = None
        self._subscribers: set[asyncio.Queue[SyncJob]] = set()

    def fail_interrupted(self) -> None:
        """Mark Sync Jobs left unfinished by an earlier app stop as failed."""
        sync_jobs.fail_unfinished(self._db, INTERRUPTED, finished_at=self._clock())

    def current(self) -> SyncJob | None:
        return sync_jobs.latest_job(self._db)

    def start(self) -> tuple[SyncJob, bool]:
        """Start a Sync Job, or return the running one. True if it was started."""
        if self._task is not None and not self._task.done():
            return sync_jobs.latest_job(self._db), False
        job = sync_jobs.create_job(self._db)
        self._publish(job)
        self._task = asyncio.create_task(self._run(job))
        return job.model_copy(), True

    def subscribe(self) -> asyncio.Queue[SyncJob]:
        queue: asyncio.Queue[SyncJob] = asyncio.Queue()
        self._subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[SyncJob]) -> None:
        self._subscribers.discard(queue)

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)

    def _publish(self, job: SyncJob) -> None:
        sync_jobs.save_job(self._db, job)
        for queue in self._subscribers:
            queue.put_nowait(job.model_copy())

    async def _run(self, job: SyncJob) -> None:
        now = self._clock()
        last_start = sync_jobs.last_succeeded_start(self._db)
        job.window_start = last_start or now - FIRST_SYNC_WINDOW
        job.started_at = now
        job.status = "running"
        self._publish(job)
        try:
            await self._sync(job)
            job.status = "succeeded"
        except asyncio.CancelledError:
            job.status, job.error = "failed", INTERRUPTED
            job.finished_at = self._clock()
            self._publish(job)
            raise
        except Exception as error:
            job.status = "failed"
            job.error = str(_first_cause(error))
        job.finished_at = self._clock()
        self._publish(job)

    async def _sync(self, job: SyncJob) -> None:
        assert job.window_start is not None
        topics = load_topics(self._db)
        ids = await self._mailbox.list_conversation_ids(since=job.window_start)
        limit = asyncio.Semaphore(MAX_CONCURRENT_CONVERSATIONS)

        errors: list[Exception] = []
        given_up: list[Exception] = []

        async def sync_one(conversation_id: str) -> None:
            async with limit:
                tries = sync_attempts.failures(self._db, conversation_id) + 1
                try:
                    await self._sync_conversation(
                        job,
                        conversation_id,
                        topics,
                        last_try=tries >= MAX_SYNC_ATTEMPTS,
                    )
                    sync_attempts.clear(self._db, conversation_id)
                except STOPS_THE_SYNC:
                    raise
                except Exception as error:
                    if sync_attempts.record_failure(self._db, conversation_id) < (
                        MAX_SYNC_ATTEMPTS
                    ):
                        errors.append(error)
                    else:
                        sync_attempts.clear(self._db, conversation_id)
                        given_up.append(error)
                self._publish(job)

        async with asyncio.TaskGroup() as group:
            for conversation_id in ids:
                group.create_task(sync_one(conversation_id))
        if errors:
            raise ConversationErrors(errors)
        if given_up:
            job.error = _given_up(given_up)

    async def _sync_conversation(
        self,
        job: SyncJob,
        conversation_id: str,
        topics: list[Topic],
        *,
        last_try: bool = False,
    ) -> None:
        assert job.window_start is not None
        try:
            conversation = await self._mailbox.get_conversation(conversation_id)
        except ConversationNotFoundError:
            return
        job.fetched += sum(
            email.received_at >= job.window_start for email in conversation.emails
        )
        known = conversations.get_known(self._db, conversation_id)
        if known is not None:
            entries = []
            if known.trashed:
                new_emails = [
                    email
                    for email in conversation.emails
                    if email.received_at > known.latest_received_at
                ]
                entries = [
                    await self._entry_for(email, last_try) for email in new_emails
                ]
            with self._db:
                conversations.update_metadata(
                    self._db, conversation, trash_pending=bool(entries)
                )
                self._add_digest_entries(job, entries)
            if known.trash_pending or entries:
                await self._trash(conversation_id)
            return
        now = self._clock()
        try:
            result = await self._classifier.classify(
                conversation.first_email, topics, reference_time=now
            )
            failed = False
        except STOPS_THE_SYNC:
            raise
        except LLMError if last_try else LLMStructuredOutputError:
            result, failed = FAILED_CLASSIFICATION, True
        auto_trash = {topic.name: topic.auto_trash for topic in topics}
        trashed = (
            not failed
            and auto_trash.get(result.topic, False)
            and result.priority != Priority.HIGH
        )
        entries = (
            [await self._entry_for(email, last_try) for email in conversation.emails]
            if trashed
            else []
        )
        with self._db:
            conversations.insert_classified(
                self._db,
                conversation,
                topic=result.topic,
                priority=result.priority,
                failed=failed,
                classified_at=now,
                trashed=trashed,
            )
            self._add_digest_entries(job, entries)
        if failed:
            job.failed += 1
        else:
            job.classified += 1
        if trashed:
            await self._trash(conversation_id)

    def _add_digest_entries(self, job: SyncJob, entries: list[DigestEntry]) -> None:
        """Saves one Digest entry per trashed email, in the caller's transaction."""
        if entries:
            digests.add_entries(self._db, job.id, entries, created_at=self._clock())
            job.trashed += len(entries)

    async def _trash(self, conversation_id: str) -> None:
        """Called after the record is saved, so a crash here is retried next Sync."""
        await self._mailbox.trash_conversation(conversation_id)
        conversations.clear_trash_pending(self._db, conversation_id)

    async def _entry_for(self, email: Email, last_try: bool) -> DigestEntry:
        try:
            return await self._digest_writer.entry_for(email)
        except STOPS_THE_SYNC:
            raise
        except LLMError if last_try else LLMStructuredOutputError:
            return fallback_entry(email)


def _first_cause(error: BaseException) -> BaseException:
    while isinstance(error, BaseExceptionGroup):
        error = error.exceptions[0]
    return error
