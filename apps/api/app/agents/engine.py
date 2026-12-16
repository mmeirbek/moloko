"""The only place that changes agent / task / run status.

Every change is validated against the state machines (app/agents/state.py) and writes
an event into the same transaction (spec invariant 4). Callers commit with
``app.events.bus.commit`` so events are published after the commit.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.state import (
    ACTIVE_AGENT,
    TERMINAL_TASK,
    AgentStatus,
    AgentType,
    TaskStatus,
    check_agent_transition,
    check_task_transition,
)
from app.core.errors import NotFound
from app.events.bus import emit
from app.models.agent import Agent, AgentRun
from app.models.task import Task
from app.schemas.agents import AgentOut
from app.schemas.tasks import RunOut, TaskOut


def utcnow() -> datetime:
    return datetime.now(UTC)


def agent_payload(agent: Agent) -> dict[str, Any]:
    return AgentOut.model_validate(agent).model_dump(mode="json")


def task_payload(task: Task) -> dict[str, Any]:
    return TaskOut.model_validate(task).model_dump(mode="json")


# A run raises its progress at almost every step, and each tick is stored for good, so it
# leaves out the unbounded texts (up to 50k characters each). They change only with events
# that carry the whole task; clients merge a tick into the task they already have.
def progress_task_payload(task: Task) -> dict[str, Any]:
    return TaskOut.model_validate(task).model_dump(mode="json", exclude={"description", "result"})


def run_payload(run: AgentRun) -> dict[str, Any]:
    return RunOut.model_validate(run).model_dump(mode="json")


# --- loading with row locks ---------------------------------------------------------
# Lock order: a transaction that locks several of these rows takes them task → agent → run,
# and a plan's task (and run) before its parts. Two transactions that take the same rows in
# opposite orders deadlock; PostgreSQL then aborts one, which ends a healthy run as failed.
# Code that starts from an agent looks its task up first (services/agents.py).


async def _lock[T](db: AsyncSession, model: type[T], row_id: uuid.UUID) -> T | None:
    # populate_existing: a session keeps the objects it loaded (also across commits), and a
    # plain select hands back the remembered values — a decision taken under the lock would
    # then rest on a status another transaction has already changed.
    query = select(model).where(model.id == row_id).with_for_update()  # type: ignore[attr-defined]
    row = await db.execute(query.execution_options(populate_existing=True))
    return row.scalar_one_or_none()


async def lock_task(db: AsyncSession, task_id: uuid.UUID) -> Task:
    task = await _lock(db, Task, task_id)
    if task is None:
        raise NotFound("Task not found.")
    return task


async def lock_agent(db: AsyncSession, agent_id: uuid.UUID) -> Agent:
    agent = await _lock(db, Agent, agent_id)
    if agent is None:
        raise NotFound("Agent not found.")
    return agent


async def lock_run(db: AsyncSession, run_id: uuid.UUID) -> AgentRun:
    run = await _lock(db, AgentRun, run_id)
    if run is None:
        raise NotFound("Run not found.")
    return run


# --- transitions ----------------------------------------------------------------------


async def set_agent_status(
    db: AsyncSession, agent: Agent, new: AgentStatus, *, reason: str | None = None
) -> None:
    old = AgentStatus(agent.status)
    paused_from = AgentStatus(agent.paused_from) if agent.paused_from else None
    check_agent_transition(
        old, new, agent_type=AgentType(agent.agent_type), paused_from=paused_from
    )
    if new == AgentStatus.PAUSED:
        agent.paused_from = old.value
    elif old == AgentStatus.PAUSED:
        agent.paused_from = None
    agent.status = new.value
    agent.updated_at = utcnow()
    await emit(
        db,
        user_id=agent.user_id,
        type="agent.status_changed",
        agent_id=agent.id,
        task_id=agent.current_task_id,
        run_id=agent.run_id,
        payload={
            "old_status": old.value,
            "new_status": new.value,
            "reason": reason,
            "agent": agent_payload(agent),
        },
    )


async def reserve_agent(
    db: AsyncSession, agent: Agent, task: Task, *, run_id: uuid.UUID | None = None
) -> None:
    """The agent (row locked) takes ``task``: the clients see it busy from now on, also while
    the run still waits for a worker — or a second "Start" in that window is refused as busy.
    ``run_id``: an Orchestrator's root run of everything it delegates."""
    changed = []
    if agent.current_task_id != task.id:
        agent.current_task_id = task.id
        changed.append("current_task_id")
    if run_id is not None and agent.run_id != run_id:
        agent.run_id = run_id
        changed.append("run_id")
    if not changed:
        return
    agent.updated_at = utcnow()
    await emit(
        db,
        user_id=agent.user_id,
        type="agent.updated",
        agent_id=agent.id,
        task_id=task.id,
        run_id=task.run_id,
        payload={"changed": changed, "agent": agent_payload(agent)},
    )


async def release_agent(
    db: AsyncSession, agent: Agent, *, to: AgentStatus, reason: str | None = None
) -> None:
    """End the agent's current task and move it to ``to`` (idle / completed / failed)."""
    if AgentStatus(agent.status) != to:
        await set_agent_status(db, agent, to, reason=reason)
    if agent.agent_type != AgentType.SUBAGENT.value and to == AgentStatus.COMPLETED:
        # Persistent agents return to idle after a task (spec 8.5).
        agent.current_task_id = None
        await set_agent_status(db, agent, AgentStatus.IDLE, reason="task_finished")
    if agent.current_task_id is not None:
        # The status event above still carried the task: tell the clients the agent is free,
        # or they keep showing it busy (and "Start" disabled) until the next snapshot.
        task_id = agent.current_task_id
        agent.current_task_id = None
        await emit(
            db,
            user_id=agent.user_id,
            type="agent.updated",
            agent_id=agent.id,
            task_id=task_id,
            run_id=agent.run_id,
            payload={"changed": ["current_task_id"], "agent": agent_payload(agent)},
        )


_TASK_EVENT = {
    TaskStatus.COMPLETED: "task.completed",
    TaskStatus.FAILED: "task.failed",
    TaskStatus.CANCELLED: "task.cancelled",
}


async def set_task_status(
    db: AsyncSession,
    task: Task,
    new: TaskStatus,
    *,
    reason: str | None = None,
    result: str | None = None,
    error: tuple[str, str, str] | None = None,
    run: AgentRun | None = None,
) -> None:
    old = TaskStatus(task.status)
    check_task_transition(old, new)
    now = utcnow()
    task.status = new.value
    task.status_reason = reason
    task.updated_at = now
    if new == TaskStatus.RUNNING and task.started_at is None:
        task.started_at = now
    if new in TERMINAL_TASK:
        task.completed_at = now
        if new == TaskStatus.COMPLETED:
            task.progress = 100
    if result is not None:
        task.result = result
    if error is not None:
        task.error_code, task.error_message, task.error_id = error[0], error[1][:500], error[2]
    if run is not None:
        run.status = new.value
        if new == TaskStatus.RUNNING and run.started_at is None:
            run.started_at = now
        if new in TERMINAL_TASK:
            run.finished_at = now
            if result is not None:
                run.result = result
            if error is not None:
                run.error_code, run.error_message, run.error_id = error[0], error[1][:500], error[2]
    await emit(
        db,
        user_id=task.user_id,
        type=_TASK_EVENT.get(new, "task.updated"),
        agent_id=task.agent_id,
        task_id=task.id,
        run_id=task.run_id,
        payload={
            "old_status": old.value,
            "new_status": new.value,
            "reason": reason,
            "task": task_payload(task),
        },
    )


def step_progress(steps: int, half_steps: int) -> int:
    """An honest estimate of how far a run got from its steps: half way after ``half_steps``,
    fast at first, never 100 before the task is done (owner: the milk bottle fills as it works).
    Pure: tested."""
    if steps <= 0 or half_steps <= 0:
        return 0
    return min(95, int(95 * (1 - 0.5 ** (steps / half_steps))))


async def raise_task_progress(db: AsyncSession, task: Task, value: int) -> None:
    """Progress only goes up (an estimate never takes back what the owner already saw)."""
    if value <= task.progress or TaskStatus(task.status) in TERMINAL_TASK:
        return
    task.progress = value
    task.updated_at = utcnow()
    await emit(
        db,
        user_id=task.user_id,
        type="task.updated",
        agent_id=task.agent_id,
        task_id=task.id,
        run_id=task.run_id,
        payload={"progress": value, "task": progress_task_payload(task)},
    )


async def set_task_reason(db: AsyncSession, task: Task, reason: str) -> None:
    """Same status, a new reason the clients must show (e.g. ``waiting_for_agent`` — in line
    for a busy agent, ``parts_done`` — a plan waiting for its Orchestrator to merge it)."""
    task.status_reason = reason
    task.updated_at = utcnow()
    await emit(
        db,
        user_id=task.user_id,
        type="task.updated",
        agent_id=task.agent_id,
        task_id=task.id,
        run_id=task.run_id,
        payload={"reason": reason, "task": task_payload(task)},
    )


def agent_is_busy(agent: Agent) -> bool:
    return agent.current_task_id is not None or AgentStatus(agent.status) in ACTIVE_AGENT | {
        AgentStatus.PAUSED
    }


async def requeue_interrupted(db: AsyncSession, task: Task, run: AgentRun, reason: str) -> bool:
    """A run cut off by a worker restart or shutdown (task and run locked): back to ``queued``
    to resume from its checkpoint — unless an operation with side effects was in flight, which
    is never repeated by itself (``hold_unknown_outcome``). An agent CLI's turn with a session
    to go on in counts as resumable. Returns True when the task is held for the owner."""
    in_flight = (run.state or {}).get("in_flight")
    if in_flight and in_flight.get("side_effects") and not in_flight.get("resumable"):
        await hold_unknown_outcome(db, task, run, in_flight)
        return True
    await set_task_status(db, task, TaskStatus.QUEUED, reason=reason, run=run)
    return False


async def hold_unknown_outcome(
    db: AsyncSession, task: Task, run: AgentRun, operation: dict[str, Any]
) -> None:
    """The run stopped while ``operation`` (one with side effects) was in flight: its outcome is
    unknown, so it is never repeated by itself — the task waits for the owner, who checks the
    result and resumes or cancels. The marker is cleared: resuming is the owner's decision."""
    run.state = {k: v for k, v in (run.state or {}).items() if k != "in_flight"}
    await set_task_status(db, task, TaskStatus.WAITING, reason="unknown_outcome", run=run)
    await emit(
        db,
        user_id=task.user_id,
        type="task.updated",
        task_id=task.id,
        agent_id=task.agent_id,
        run_id=run.id,
        payload={"reason": "unknown_outcome", "operation": operation, "needs_user_decision": True},
    )
    if task.agent_id:
        agent = await lock_agent(db, task.agent_id)
        if AgentStatus(agent.status) in (AgentStatus.WORKING, AgentStatus.PLANNING):
            await set_agent_status(db, agent, AgentStatus.WAITING, reason="unknown_outcome")
