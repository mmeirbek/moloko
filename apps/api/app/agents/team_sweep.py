"""The questions' sweeper (agent_ask, app/agents/team.py): withdraws questions past their
deadline, delivers finished answers, starts waiting questions whose receivers are free.

It runs after every run step (executor hook), from the worker's sweep and after a cancel /
stop (API).
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.engine import (
    agent_is_busy,
    lock_agent,
    lock_task,
    utcnow,
)
from app.agents.state import (
    ACTIVE_TASK,
    TERMINAL_TASK,
    TaskStatus,
    TaskType,
)
from app.agents.team import AGENT_UNAVAILABLE, ASK_TIMEOUT, settle
from app.events import bus
from app.models.agent import Agent
from app.models.task import Task
from app.services.audit import AuditService
from app.services.system import engine_stopped
from app.services.tasks import TaskService, prepare_start
from app.tasks.queue import TaskEnqueuer

logger = logging.getLogger("moloko.team")


def _deadline(task: Task) -> datetime | None:
    raw = ((task.extra or {}).get("ask") or {}).get("deadline")
    try:
        return datetime.fromisoformat(raw) if raw else None
    except ValueError:
        return None


async def _ids(
    sessionmaker: async_sessionmaker[AsyncSession], user_id: uuid.UUID | None, statuses: Any
) -> list[Task]:
    async with sessionmaker() as db:
        query = select(Task).where(
            Task.task_type == TaskType.CONSULT.value, Task.status.in_(list(statuses))
        )
        if user_id is not None:
            query = query.where(Task.user_id == user_id)
        return list((await db.execute(query.order_by(Task.created_at, Task.id))).scalars())


async def expire(
    sessionmaker: async_sessionmaker[AsyncSession], user_id: uuid.UUID | None = None
) -> int:
    """Questions past their deadline are withdrawn (the consult is cancelled)."""
    now = utcnow()
    count = 0
    for consult in await _ids(sessionmaker, user_id, [s.value for s in ACTIVE_TASK]):
        deadline = _deadline(consult)
        if deadline is None or deadline > now:
            continue
        async with sessionmaker() as db:
            locked = await lock_task(db, consult.id)
            if TaskStatus(locked.status) not in ACTIVE_TASK:
                continue
            await TaskService(db, None)._cancel_tree(locked, ASK_TIMEOUT)
            await AuditService(db).record(
                "agent.ask_timeout",
                "failure",
                actor_type="system",
                user_id=locked.user_id,
                resource_type="task",
                resource_id=str(locked.id),
                details={"asker_task_id": str(locked.parent_task_id)},
            )
            await bus.commit(db)
            count += 1
    return count


async def settle_all(
    sessionmaker: async_sessionmaker[AsyncSession], user_id: uuid.UUID | None = None
) -> list[uuid.UUID]:
    """Answer every finished question that was not answered yet. Returns tasks to enqueue."""
    queued: list[uuid.UUID] = []
    for consult in await _ids(sessionmaker, user_id, [s.value for s in TERMINAL_TASK]):
        if ((consult.extra or {}).get("ask") or {}).get("settled"):
            continue
        async with sessionmaker() as db:
            asker = await settle(db, consult.id)
            await bus.commit(db)
        if asker is not None:
            queued.append(asker)
    return queued


async def dispatch(
    sessionmaker: async_sessionmaker[AsyncSession], user_id: uuid.UUID | None = None
) -> list[uuid.UUID]:
    """Start waiting questions whose receivers are free (oldest first, one per receiver).
    Returns the consult tasks to enqueue."""
    started: list[uuid.UUID] = []
    tried: set[uuid.UUID] = set()
    for consult in await _ids(sessionmaker, user_id, [TaskStatus.CREATED.value]):
        if consult.agent_id is None or consult.agent_id in tried:
            continue
        tried.add(consult.agent_id)
        async with sessionmaker() as db:
            if await engine_stopped(db, consult.user_id):
                continue  # the kill switch: nothing new starts
            receiver = await db.get(Agent, consult.agent_id)
            if receiver is None:
                continue
            locked = await lock_task(db, consult.id)
            agent = await lock_agent(db, consult.agent_id)
            if locked.status != TaskStatus.CREATED.value:
                continue
            if agent.archived_at is not None:
                await TaskService(db, None)._cancel_tree(locked, AGENT_UNAVAILABLE)
                await bus.commit(db)
                tried.discard(consult.agent_id)
                continue
            if agent_is_busy(agent):
                continue
            asker = await db.get(Task, locked.parent_task_id) if locked.parent_task_id else None
            await prepare_start(db, locked, parent_run_id=asker.run_id if asker else None)
            await bus.commit(db)
            started.append(locked.id)
    return started


async def sweep(
    sessionmaker: async_sessionmaker[AsyncSession],
    queue: TaskEnqueuer | None,
    user_id: uuid.UUID | None = None,
) -> int:
    """Withdraw late questions, deliver finished answers, start waiting questions."""
    await expire(sessionmaker, user_id)
    to_enqueue = await settle_all(sessionmaker, user_id)
    to_enqueue += await dispatch(sessionmaker, user_id)
    if queue is not None:
        for task_id in to_enqueue:
            await queue.enqueue_task(task_id)
    return len(to_enqueue)


async def after_task(
    sessionmaker: async_sessionmaker[AsyncSession], task_id: uuid.UUID, queue: TaskEnqueuer | None
) -> None:
    """Executor hook: a run step ended (finished, waiting, failed …): move questions on."""
    async with sessionmaker() as db:
        user_id = (
            await db.execute(select(Task.user_id).where(Task.id == task_id))
        ).scalar_one_or_none()
    if user_id is not None:
        await sweep(sessionmaker, queue, user_id)


async def after_change(db: AsyncSession, queue: TaskEnqueuer | None, user_id: uuid.UUID) -> None:
    """API hook after a cancel / stop / delete (already committed): answers and next
    questions go out now instead of at the next sweep. Uses fresh sessions."""
    sessionmaker = async_sessionmaker(db.bind, expire_on_commit=False, info=db.info)
    try:
        await sweep(sessionmaker, queue, user_id)
    except Exception:  # noqa: BLE001 — the worker's sweeper retries within seconds
        logger.warning("team_sweep_failed", extra={"user_id": str(user_id)})
