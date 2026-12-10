"""Sprint 18: a coding plan waits for the owner's yes before any code is written.

When the Orchestrator's plan has a ``spec`` and the gate is on (``CODING_SPEC_GATE``, the owner's
switch, and not "full access for all agents"), the task waits with the reason
``plan_approval`` and the Orchestrator is free for other work. The owner approves (the parts are
created) or rejects with feedback (the Orchestrator plans again with the feedback as an owner
note). Both continue through the same line as a finished plan (``app/agents/waiting.py``).
A waiting plan holds none of the Orchestrator's plan slots, and is cancelled when nobody answers
within ``PLAN_APPROVAL_TTL_HOURS``.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.engine import lock_run, lock_task, set_task_reason
from app.agents.state import TaskStatus
from app.core.config import Settings
from app.core.errors import AppError, NotFound
from app.events import bus
from app.models.system import SystemSetting
from app.models.task import Task

PLAN_APPROVAL = "plan_approval"
PLAN_DECIDED = "plan_decided"
SETTINGS_KEY = "coding"


class PlanNotWaiting(AppError):
    status_code = 409
    code = "plan_not_waiting"
    message = "This task's plan is not waiting for your approval."


async def gate_enabled(db: AsyncSession, user_id: uuid.UUID, settings: Settings) -> bool:
    if not settings.coding_spec_gate:
        return False
    from app.repositories.users import UserRepository

    if await UserRepository(db).full_access_for_all(user_id):
        return False  # the owner turned approvals off for every agent
    row = (
        await db.execute(
            select(SystemSetting).where(
                SystemSetting.user_id == user_id, SystemSetting.key == SETTINGS_KEY
            )
        )
    ).scalar_one_or_none()
    return bool((row.value or {}).get("spec_gate", True)) if row is not None else True


async def set_gate(db: AsyncSession, user_id: uuid.UUID, enabled: bool) -> None:
    row = (
        await db.execute(
            select(SystemSetting)
            .where(SystemSetting.user_id == user_id, SystemSetting.key == SETTINGS_KEY)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if row is None:
        db.add(SystemSetting(user_id=user_id, key=SETTINGS_KEY, value={"spec_gate": enabled}))
    else:
        row.value = {**(row.value or {}), "spec_gate": enabled}


async def decide(
    db: AsyncSession, user_id: uuid.UUID, task_id: uuid.UUID, *, approve: bool, feedback: str = ""
) -> None:
    """The owner's answer. The caller commits and then wakes the line (waiting.after_change)."""
    task = await lock_task(db, task_id)
    if task.user_id != user_id:
        raise NotFound("Task not found.")
    if task.status != TaskStatus.WAITING.value or task.status_reason != PLAN_APPROVAL:
        raise PlanNotWaiting()
    if task.run_id is None:
        raise PlanNotWaiting()
    run = await lock_run(db, task.run_id)
    if approve:
        run.phase = "approved"
    else:
        run.phase = "planning"
        note = "The owner did not approve the plan."
        if feedback.strip():
            note += f" Their feedback: {feedback.strip()[:4000]}"
        inbox = list((run.state or {}).get("owner_inbox") or [])
        inbox.append({"text": note})
        run.state = {**(run.state or {}), "owner_inbox": inbox}
    await bus.emit(
        db,
        user_id=user_id,
        type="plan.decided",
        task_id=task.id,
        run_id=run.id,
        agent_id=task.agent_id,
        payload={"approved": approve},
    )
    await set_task_reason(db, task, PLAN_DECIDED)


async def expire_plan_approvals(
    sessionmaker: async_sessionmaker[AsyncSession],
    settings: Settings,
    *,
    now: datetime | None = None,
) -> int:
    """Worker sweeper: a plan nobody answered within PLAN_APPROVAL_TTL_HOURS is cancelled
    (the owner can continue it or start over). Returns how many."""
    from app.services.audit import AuditService
    from app.services.tasks import TaskService  # tasks → orchestrator at import time

    now = now or datetime.now(UTC)
    ttl = timedelta(hours=settings.plan_approval_ttl_hours)
    async with sessionmaker() as db:
        rows = (
            await db.execute(
                select(Task.id, Task.extra, Task.updated_at).where(
                    Task.status == TaskStatus.WAITING.value, Task.status_reason == PLAN_APPROVAL
                )
            )
        ).all()
    due = [task_id for task_id, extra, updated_at in rows if _since(extra, updated_at) + ttl <= now]
    count = 0
    for task_id in due:
        async with sessionmaker() as db:
            task = await lock_task(db, task_id)
            if task.status != TaskStatus.WAITING.value or task.status_reason != PLAN_APPROVAL:
                continue
            await TaskService(db, None)._cancel_tree(task, "plan_approval_expired")
            await AuditService(db).record(
                "task.cancelled",
                "success",
                actor_type="system",
                user_id=task.user_id,
                resource_type="task",
                resource_id=str(task.id),
                details={"reason": "plan_approval_expired"},
            )
            await bus.commit(db)
            count += 1
    return count


def _since(extra: dict[str, object] | None, updated_at: datetime) -> datetime:
    value = (extra or {}).get("plan_approval_since")
    return datetime.fromisoformat(value) if isinstance(value, str) else updated_at
