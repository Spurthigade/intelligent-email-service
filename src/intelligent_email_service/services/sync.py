import asyncio
from collections.abc import Callable
from datetime import datetime, timedelta
from sqlite3 import Connection

from intelligent_email_service.llm.base import LLMClient
from intelligent_email_service.llm.exceptions import LLMStructuredOutputError
from intelligent_email_service.llm.structured import StructuredLLMClient
from intelligent_email_service.mailbox.base import Mailbox
from intelligent_email_service.models.classification import (
    OTHER_TOPIC,
    Classification,
    Priority,
    Topic,
)
from intelligent_email_service.services.classification import ClassificationService
from intelligent_email_service.store import conversations, sync_jobs
from intelligent_email_service.store.sync_jobs import SyncJob
from intelligent_email_service.store.topics import load_topics

FIRST_SYNC_WINDOW = timedelta(days=3)
MAX_CONCURRENT_CONVERSATIONS = 4
FAILED_CLASSIFICATION = Classification(topic=OTHER_TOPIC, priority=Priority.LOW)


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
        self._classifier = ClassificationService(StructuredLLMClient(llm))
        self._task: asyncio.Task[None] | None = None
        self._subscribers: set[asyncio.Queue[SyncJob]] = set()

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

        async def sync_one(conversation_id: str) -> None:
            async with limit:
                await self._sync_conversation(job, conversation_id, topics)
                self._publish(job)

        async with asyncio.TaskGroup() as group:
            for conversation_id in ids:
                group.create_task(sync_one(conversation_id))

    async def _sync_conversation(
        self, job: SyncJob, conversation_id: str, topics: list[Topic]
    ) -> None:
        assert job.window_start is not None
        conversation = await self._mailbox.get_conversation(conversation_id)
        job.fetched += sum(
            email.received_at >= job.window_start for email in conversation.emails
        )
        if conversations.is_known(self._db, conversation_id):
            conversations.update_metadata(self._db, conversation)
            return
        now = self._clock()
        try:
            result = await self._classifier.classify(
                conversation.first_email, topics, reference_time=now
            )
            failed = False
        except LLMStructuredOutputError:
            result, failed = FAILED_CLASSIFICATION, True
        conversations.insert_classified(
            self._db,
            conversation,
            topic=result.topic,
            priority=result.priority,
            failed=failed,
            classified_at=now,
        )
        if failed:
            job.failed += 1
        else:
            job.classified += 1


def _first_cause(error: BaseException) -> BaseException:
    while isinstance(error, BaseExceptionGroup):
        error = error.exceptions[0]
    return error
