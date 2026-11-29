"""Sprint 18: a coding plan waits for the owner's yes before any code is written.

When the Orchestrator's plan has a ``spec`` and the gate is on (``CODING_SPEC_GATE``, the owner's
switch, and not "full access for all agents"), the task waits with the reason
``plan_approval`` and the Orchestrator is free for other work. The owner approves (the parts are
created) or rejects with feedback (the Orchestrator plans again with the feedback as an owner
note). Both continue through the same line as a finished plan (``app/agents/waiting.py``).
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.engine import lock_run, lock_task, set_task_reason
from app.agents.state import TaskStatus
from app.core.config import Settings
from app.core.errors import AppError, NotFound
from app.events import bus
from app.models.system import SystemSetting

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
