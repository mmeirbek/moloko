"""Restart recovery (spec 9.1). Runs when the worker starts, before it takes jobs.

0. Unfinished tasks of an agent that is no longer in moloko (the Orchestrator and the
   owner's own agents, archived on 2026-12-20) are cancelled (``agent_removed``): nothing
   would ever run them.
1. ``running`` tasks were interrupted: their open turn is closed as ``interrupted``. If
   the checkpoint shows no side-effecting operation in flight → back to ``queued``
   (resume from the checkpoint); an agent CLI's turn with a session to go on in counts as
   resumable. Otherwise → ``waiting`` with reason ``unknown_outcome``: the user decides — we
   never auto-repeat an operation whose outcome is unknown.
2. ``queued`` tasks are (re-)enqueued.
3. ``waiting`` / ``waiting_approval`` tasks stay as they are.
4. Agents that look active without an active task are reset.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.engine import (
    lock_agent,
    lock_run,
    lock_task,
    release_agent,
    requeue_interrupted,
)
from app.agents.state import (
    ACTIVE_AGENT,
    ACTIVE_TASK,
    AgentStatus,
    AgentType,
    TaskStatus,
    agent_transition_allowed,
)
from app.events import bus
from app.models.agent import Agent
from app.models.task import Task
from app.runtimes import turns
from app.tasks.queue import TaskEnqueuer

logger = logging.getLogger("moloko.recovery")


async def recover(
    sessionmaker: async_sessionmaker[AsyncSession], queue: TaskEnqueuer | None
) -> dict[str, int]:
    stats = {"resumed": 0, "needs_decision": 0, "enqueued": 0, "agents_reset": 0}
    stats["removed_agent_tasks"] = await cancel_removed_agents_tasks(sessionmaker)
    async with sessionmaker() as db:
        running = list(
            (
                await db.execute(select(Task.id).where(Task.status == TaskStatus.RUNNING.value))
            ).scalars()
        )
    for task_id in running:
        async with sessionmaker() as db:
            task = await lock_task(db, task_id)
            if TaskStatus(task.status) != TaskStatus.RUNNING or task.run_id is None:
                continue
            run = await lock_run(db, task.run_id)
            # The turn the worker was in when it died never finished (sprint 22).
            await turns.close_open(
                db, run.id, "interrupted", agent_id=task.agent_id, error_code="restarted"
            )
            # A CLI turn (Codex, Claude Code) goes on in its own session after a restart
            # (``resumable``): the driver sends a short note instead of the task.
            if await requeue_interrupted(db, task, run, "recovered_after_restart"):
                stats["needs_decision"] += 1
            else:
                stats["resumed"] += 1
            await bus.commit(db)

    async with sessionmaker() as db:
        queued = list(
            (
                await db.execute(select(Task.id).where(Task.status == TaskStatus.QUEUED.value))
            ).scalars()
        )
    if queue is not None:
        for task_id in queued:
            if await queue.enqueue_task(task_id):
                stats["enqueued"] += 1

    async with sessionmaker() as db:
        agents = list(
            (
                await db.execute(
                    select(Agent.id).where(
                        Agent.status.in_([s.value for s in ACTIVE_AGENT | {AgentStatus.PAUSED}])
                    )
                )
            ).scalars()
        )
    for agent_id in agents:
        async with sessionmaker() as db:
            agent = await lock_agent(db, agent_id)
            current = await db.get(Task, agent.current_task_id) if agent.current_task_id else None
            if current is not None and TaskStatus(current.status) in ACTIVE_TASK:
                continue
            target = (
                AgentStatus.IDLE
                if agent.agent_type != AgentType.SUBAGENT.value
                else AgentStatus.FAILED
            )
            paused_from = AgentStatus(agent.paused_from) if agent.paused_from else None
            if agent_transition_allowed(
                AgentStatus(agent.status),
                target,
                agent_type=AgentType(agent.agent_type),
                paused_from=paused_from,
            ):
                await release_agent(db, agent, to=target, reason="recovered_after_restart")
                await bus.commit(db)
                stats["agents_reset"] += 1
    logger.info("recovery_done", extra=stats)
    return stats


async def cancel_removed_agents_tasks(sessionmaker: async_sessionmaker[AsyncSession]) -> int:
    from app.services.tasks import TaskService  # services → workers at import time

    async with sessionmaker() as db:
        orphans = list(
            (
                await db.execute(
                    select(Task.id)
                    .join(Agent, Agent.id == Task.agent_id)
                    .where(
                        Agent.archived_at.is_not(None),
                        Task.status.in_([s.value for s in ACTIVE_TASK]),
                    )
                    .order_by(Task.parent_task_id.is_not(None), Task.created_at)
                )
            ).scalars()
        )
    count = 0
    for task_id in orphans:
        async with sessionmaker() as db:
            task = await lock_task(db, task_id)
            if TaskStatus(task.status) not in ACTIVE_TASK:
                continue  # its plan's cancel took it along
            await TaskService(db, None)._cancel_tree(task, "agent_removed")
            await bus.commit(db)
            count += 1
    return count


async def sweep_queued(
    sessionmaker: async_sessionmaker[AsyncSession], queue: TaskEnqueuer, older_than_seconds: int
) -> int:
    """Re-enqueue tasks that sit in ``queued`` too long (lost enqueue, Redis outage)."""
    cutoff = datetime.now(UTC) - timedelta(seconds=older_than_seconds)
    async with sessionmaker() as db:
        stale = list(
            (
                await db.execute(
                    select(Task.id).where(
                        Task.status == TaskStatus.QUEUED.value, Task.updated_at < cutoff
                    )
                )
            ).scalars()
        )
    count = 0
    for task_id in stale:
        if await queue.enqueue_task(task_id):
            count += 1
    return count
