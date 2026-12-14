"""End-to-end through a real ARQ worker and Redis: API enqueues, worker runs the agent."""

from __future__ import annotations

import asyncio
import uuid
from typing import Any

from arq import func
from arq.worker import Worker
from fastapi import FastAPI

from app.models import Task, User
from app.tasks.queue import RUN_TASK_JOB, TaskQueue, redis_settings
from app.workers.jobs import after_job, run_task
from tests.conftest import (
    TEST_REDIS_URL,
    RecordingQueue,
    add_mock_model,
    create_agent,
    executor_for,
    logged_in_client,
    run_agent,
)


async def test_arq_worker_executes_enqueued_task(app: FastAPI, owner: User) -> None:
    queue = TaskQueue(TEST_REDIS_URL)
    app.state.queue = queue
    redis = await queue._pool_or_none()
    assert redis is not None
    await redis.flushdb()
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        agent = await create_agent(client)
        task_id = (await run_agent(client, agent["id"], "Via ARQ")).json()["task"]["id"]

    worker = Worker(
        functions=[func(run_task, name=RUN_TASK_JOB)],
        redis_settings=redis_settings(TEST_REDIS_URL),
        burst=True,
        ctx={"executor": executor_for(app), "run_slots": asyncio.Semaphore(1)},
        handle_signals=False,
        poll_delay=0.05,
    )
    await worker.main()
    await worker.close()
    await queue.close()

    async with app.state.db.sessionmaker() as db:
        task = await db.get(Task, uuid.UUID(task_id))
    assert task is not None and task.status == "completed"
    assert worker.jobs_complete == 1


def _worker(app: FastAPI, queue: TaskQueue, run_slots: int) -> Worker:
    return Worker(
        functions=[func(run_task, name=RUN_TASK_JOB, keep_result=0)],
        redis_settings=redis_settings(TEST_REDIS_URL),
        burst=True,
        ctx={
            "executor": executor_for(app),
            "run_slots": asyncio.Semaphore(run_slots),
            "db": app.state.db,
            "queue": queue,
        },
        after_job_end=after_job,
        handle_signals=False,
        poll_delay=0.05,
        max_jobs=5,
    )


async def _queue(app: FastAPI) -> TaskQueue:
    queue = TaskQueue(TEST_REDIS_URL)
    app.state.queue = queue
    redis = await queue._pool_or_none()
    assert redis is not None
    await redis.flushdb()
    return queue


async def _statuses(app: FastAPI, *task_ids: str) -> list[str]:
    async with app.state.db.sessionmaker() as db:
        rows = [await db.get(Task, uuid.UUID(t)) for t in task_ids]
    return [row.status for row in rows if row is not None]


async def test_a_task_waits_in_the_queue_once(app: FastAPI, owner: User) -> None:
    """The sweeper re-enqueues every queued task every half minute: behind a long run that
    used to pile up copies of the same job. A task has one job; once it ended, the task can
    be queued again (a resume, a retry)."""
    queue = await _queue(app)
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        agent = await create_agent(client)
        task_id = (await run_agent(client, agent["id"], "Once")).json()["task"]["id"]
    assert await queue.enqueue_task(uuid.UUID(task_id)) is False  # already waiting
    worker = _worker(app, queue, run_slots=1)
    await worker.main()
    await worker.close()
    assert worker.jobs_complete == 1
    assert await _statuses(app, task_id) == ["completed"]
    assert await queue.enqueue_task(uuid.UUID(task_id)) is True  # its job id is free again
    await queue.close()


class GatedGateway:
    """Wraps the real gateway; complete() waits until ``release`` is set."""

    def __init__(self, inner: Any) -> None:
        self.inner = inner
        self.called = asyncio.Event()
        self.release = asyncio.Event()

    async def resolve(self, *a: Any, **k: Any) -> Any:
        return await self.inner.resolve(*a, **k)

    async def complete(self, target: Any, req: Any) -> Any:
        self.called.set()
        await self.release.wait()
        return await self.inner.complete(target, req)


async def test_runs_over_the_limit_wait_for_a_free_slot(
    app: FastAPI, owner: User, queue: RecordingQueue
) -> None:
    """Long runs never take every worker slot: over WORKER_MAX_RUNS a task stays queued and
    is enqueued again when a run's job has ended."""
    async with logged_in_client(app) as client:
        await add_mock_model(client)
        ids = []
        for name in ("One", "Two"):
            agent = await create_agent(client, name=name)
            ids.append((await run_agent(client, agent["id"], name)).json()["task"]["id"])
    executor = executor_for(app)
    gateway = GatedGateway(executor.gateway)
    executor.gateway = gateway
    ctx: dict[str, Any] = {
        "executor": executor,
        "run_slots": asyncio.Semaphore(1),
        "db": app.state.db,
    }
    first = asyncio.create_task(run_task(ctx, ids[0]))
    await gateway.called.wait()
    await run_task(ctx, ids[1])  # no free slot: returns at once
    assert await _statuses(app, *ids) == ["running", "queued"]
    # the job that found no slot ends while every slot is still taken: it is not enqueued
    # again at once (that would bounce in a loop until a run ends)
    queue.enqueued.clear()
    await after_job({**ctx, "queue": queue, "job_id": f"task:{ids[1]}"})
    assert queue.enqueued == []
    gateway.release.set()
    await first
    queue.enqueued.clear()
    await after_job({**ctx, "queue": queue, "job_id": f"task:{ids[0]}"})
    assert queue.enqueued == [uuid.UUID(ids[1])]
