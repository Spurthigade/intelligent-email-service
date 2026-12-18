from collections.abc import AsyncIterable
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from fastapi.sse import EventSourceResponse, ServerSentEvent

from intelligent_email_service.services.sync import STOPPED, SyncJobs
from intelligent_email_service.store.sync_jobs import SyncJob

router = APIRouter()


def _get_sync_jobs(request: Request) -> SyncJobs:
    return request.app.state.sync_jobs


Jobs = Annotated[SyncJobs, Depends(_get_sync_jobs)]


@router.post(
    "/sync",
    status_code=202,
    response_model=SyncJob,
    responses={409: {"model": SyncJob}},
)
async def start_sync(jobs: Jobs) -> SyncJob | JSONResponse:
    job, started = jobs.start()
    if not started:
        return JSONResponse(job.model_dump(mode="json"), status_code=409)
    return job


@router.post("/sync/stop")
async def stop_sync(jobs: Jobs) -> SyncJob | None:
    await jobs.stop(STOPPED)
    return jobs.current()


@router.get("/sync/current")
async def current_sync(jobs: Jobs) -> SyncJob | None:
    return jobs.current()


@router.get("/sync/events", response_class=EventSourceResponse)
async def sync_events(jobs: Jobs) -> AsyncIterable[ServerSentEvent]:
    queue = jobs.subscribe()
    try:
        yield ServerSentEvent(comment="connected")
        while True:
            yield ServerSentEvent(data=await queue.get())
    finally:
        jobs.unsubscribe(queue)
