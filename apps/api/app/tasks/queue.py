"""ARQ job queue. Redis holds only the *signal* that work exists; the task itself is
in PostgreSQL. A task has one job id, so a task already waiting in the queue is not queued
twice (the sweeper re-enqueues every queued task); lost enqueues are harmless: the job
atomically claims a ``queued`` task and the sweeper re-enqueues queued tasks that were missed."""

from __future__ import annotations

import logging
import uuid
from typing import Protocol

from arq import create_pool
from arq.connections import ArqRedis, RedisSettings

logger = logging.getLogger("moloko.queue")

RUN_TASK_JOB = "run_task"
RENDER_VIDEO_JOB = "render_video"


class TaskEnqueuer(Protocol):
    async def enqueue_task(self, task_id: uuid.UUID) -> bool: ...


def task_job_id(task_id: uuid.UUID | str) -> str:
    return f"task:{task_id}"


def redis_settings(url: str) -> RedisSettings:
    return RedisSettings.from_dsn(url)


class TaskQueue:
    def __init__(self, redis_url: str) -> None:
        self._settings = redis_settings(redis_url)
        self._settings.conn_retries = 0
        self._pool: ArqRedis | None = None

    async def _pool_or_none(self) -> ArqRedis | None:
        if self._pool is None:
            try:
                self._pool = await create_pool(self._settings)
            except Exception as exc:  # noqa: BLE001 — the sweeper will enqueue it later
                logger.warning("queue_unavailable", extra={"error": type(exc).__name__})
                return None
        return self._pool

    async def enqueue_task(self, task_id: uuid.UUID) -> bool:
        """False also when the task's job is already waiting or running: that job claims it
        (a re-queue while it runs is picked up when it ends, see workers/jobs.after_job)."""
        pool = await self._pool_or_none()
        if pool is None:
            return False
        try:
            return (
                await pool.enqueue_job(RUN_TASK_JOB, str(task_id), _job_id=task_job_id(task_id))
                is not None
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "enqueue_failed", extra={"task_id": str(task_id), "error": type(exc).__name__}
            )
            self._pool = None
            return False

    async def enqueue_render(self, render_id: uuid.UUID) -> bool:
        """A video render (#68); like tasks, the row in PostgreSQL is the truth and the
        worker's sweep re-enqueues a queued render that was missed."""
        pool = await self._pool_or_none()
        if pool is None:
            return False
        try:
            await pool.enqueue_job(
                RENDER_VIDEO_JOB,
                str(render_id),
                _job_id=f"video:{render_id}:{uuid.uuid4().hex[:12]}",
            )
            return True
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "enqueue_failed", extra={"render_id": str(render_id), "error": type(exc).__name__}
            )
            self._pool = None
            return False

    async def close(self) -> None:
        if self._pool is not None:
            await self._pool.aclose()
            self._pool = None
