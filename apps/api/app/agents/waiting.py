"""Tasks wait in line for their agent (owner's decision 2026-11-03).

An agent does one task at a time. A task started for a busy agent is not refused: it stays
``created`` with the reason ``waiting_for_agent`` and starts by itself when the agent is free —
higher priority first, then the oldest, one per agent per pass. A task waiting for an agent
that is no longer in moloko is cancelled (``agent_unavailable``).

Passes run after every run step (executor hook), every 30 s (worker sweep) and after a
cancel / stop (API).
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.engine import agent_is_busy, lock_agent, lock_task, set_task_reason
from app.agents.state import TaskStatus
from app.events import bus
from app.models.agent import Agent
from app.models.chat import Message
from app.models.task import Task
from app.tasks.queue import TaskEnqueuer

logger = logging.getLogger("moloko.waiting")

WAITING_FOR_AGENT = "waiting_for_agent"


async def has_room(db: AsyncSession, agent: Agent, task: Task | None = None) -> bool:
    """The agent can take a new task now."""
    return not agent_is_busy(agent)


async def put_in_line(db: AsyncSession, task: Task) -> None:
    """A ``created`` task (row locked) waits for its agent; the clients show «в очереди»."""
    task.extra = {**(task.extra or {}), "in_line_since": datetime.now(UTC).isoformat()}
    await set_task_reason(db, task, WAITING_FOR_AGENT)


def _in_line(user_id: uuid.UUID | None) -> Any:
    query = (
        select(Task.id, Task.agent_id, Task.user_id)
        .where(
            Task.agent_id.is_not(None),
            Task.status == TaskStatus.CREATED.value,
            Task.status_reason == WAITING_FOR_AGENT,
        )
        .order_by(Task.priority.desc(), Task.created_at, Task.id)
    )
    return query if user_id is None else query.where(Task.user_id == user_id)


async def dispatch(
    sessionmaker: async_sessionmaker[AsyncSession],
    user_id: uuid.UUID | None = None,
) -> list[uuid.UUID]:
    """Start what waits for agents that are free now (one per agent). Returns the tasks to
    enqueue."""
    from app.services.system import engine_stopped
    from app.services.tasks import TaskService, prepare_start

    async with sessionmaker() as db:
        rows = (await db.execute(_in_line(user_id))).all()
    started: list[uuid.UUID] = []
    tried: set[uuid.UUID] = set()
    for task_id, agent_id, owner_id in rows:
        if agent_id in tried:
            continue
        tried.add(agent_id)
        async with sessionmaker() as db:
            if await engine_stopped(db, owner_id):
                continue  # the kill switch: nothing new starts
            task = await lock_task(db, task_id)
            agent = await lock_agent(db, agent_id)
            if task.status != TaskStatus.CREATED.value or task.status_reason != WAITING_FOR_AGENT:
                continue
            if agent.archived_at is not None:
                await TaskService(db, None)._cancel_tree(task, "agent_unavailable")
                await bus.commit(db)
                tried.discard(agent_id)
                continue
            if not await has_room(db, agent, task):
                continue
            conversation = (task.extra or {}).get("conversation_id")
            run = await prepare_start(
                db, task, conversation_id=uuid.UUID(conversation) if conversation else None
            )
            # A hand-off from the chat: the owner's message links to the agents' run now.
            message_id = (task.extra or {}).get("chat_message_id")
            if message_id:
                await db.execute(
                    update(Message)
                    .where(Message.id == uuid.UUID(str(message_id)))
                    .values(agent_run_id=run.id)
                )
            await bus.commit(db)
            started.append(task.id)
    if started:
        logger.info("started_from_line", extra={"count": len(started)})
    return started


async def advance(
    sessionmaker: async_sessionmaker[AsyncSession],
    queue: TaskEnqueuer | None,
    user_id: uuid.UUID | None = None,
) -> int:
    started = await dispatch(sessionmaker, user_id)
    if queue is not None:
        for task_id in started:
            await queue.enqueue_task(task_id)
    return len(started)


async def after_task(
    sessionmaker: async_sessionmaker[AsyncSession],
    task_id: uuid.UUID,
    queue: TaskEnqueuer | None,
) -> None:
    """Executor hook: a run step ended — its agent may be free for the next task in line."""
    async with sessionmaker() as db:
        user_id = (
            await db.execute(select(Task.user_id).where(Task.id == task_id))
        ).scalar_one_or_none()
    if user_id is not None:
        await advance(sessionmaker, queue, user_id)


async def after_change(db: AsyncSession, queue: TaskEnqueuer | None, user_id: uuid.UUID) -> None:
    """API hook after a cancel / stop (already committed): the next task starts now, not at
    the next sweep. Uses fresh sessions."""
    sessionmaker = async_sessionmaker(db.bind, expire_on_commit=False, info=db.info)
    try:
        await advance(sessionmaker, queue, user_id)
    except Exception:  # noqa: BLE001 — the worker's sweeper retries within seconds
        logger.warning("waiting_dispatch_failed", extra={"user_id": str(user_id)})
